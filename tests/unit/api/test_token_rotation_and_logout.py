"""Session token rotation near expiry and the logout route."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Optional
from unittest.mock import patch

import httpx
import jwt
import pytest
from fastapi import FastAPI, Request

from orb.api.middleware.auth_middleware import AuthMiddleware
from orb.api.routers.auth import router as auth_router
from orb.infrastructure.auth.strategy import bearer_token_strategy_enhanced as enhanced_module
from orb.infrastructure.auth.strategy.bearer_token_strategy_enhanced import (
    EnhancedBearerTokenStrategy,
)
from orb.infrastructure.auth.token_denylist import InMemoryTokenDenylist

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]

SECRET = "r" * 40
EXPIRY = 3600


def _strategy(**overrides: Any) -> EnhancedBearerTokenStrategy:
    kwargs: dict[str, Any] = {
        "secret_key": SECRET,
        "denylist": InMemoryTokenDenylist(),
        "token_expiry": EXPIRY,
        "rate_limit_enabled": False,
        "rotation_window_fraction": 0.2,
    }
    kwargs.update(overrides)
    return EnhancedBearerTokenStrategy(**kwargs)


def _token(
    *,
    age: int = 0,
    kind: str = "access",
    auth_time: Optional[int] = None,
    roles: Optional[list[str]] = None,
) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {
        "sub": "alice",
        "roles": roles or ["operator"],
        "permissions": ["extra"],
        "type": kind,
        "iat": now - age,
        "exp": now - age + EXPIRY,
    }
    if auth_time is not None:
        payload["auth_time"] = auth_time
    return jwt.encode(payload, SECRET, algorithm="HS256")


def _app(strategy: Any) -> FastAPI:
    app = FastAPI()
    app.add_middleware(AuthMiddleware, auth_port=strategy, require_auth=True)
    app.state.auth_port = strategy
    app.include_router(auth_router, prefix="/api/v1")

    @app.get("/whoami")
    def whoami(request: Request):
        leaked = getattr(request.state.auth_result, "replacement_token", None)
        return {"user": request.state.user_id, "leaked": leaked}

    return app


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class TestRotation:
    async def test_token_inside_the_window_gets_a_replacement_header(self):
        async with _client(_app(_strategy())) as client:
            response = await client.get("/whoami", headers=_bearer(_token(age=3000)))

        assert response.status_code == 200
        replacement = response.headers["x-orb-replacement-token"]
        assert response.headers["cache-control"] == "no-store"
        claims = jwt.decode(replacement, SECRET, algorithms=["HS256"])
        assert claims["sub"] == "alice" and claims["roles"] == ["operator"]
        assert response.json()["leaked"] is None

    async def test_token_outside_the_window_is_left_alone(self):
        async with _client(_app(_strategy())) as client:
            response = await client.get("/whoami", headers=_bearer(_token(age=10)))

        assert response.status_code == 200
        assert "x-orb-replacement-token" not in response.headers

    async def test_fraction_zero_never_rotates(self):
        async with _client(_app(_strategy(rotation_window_fraction=0.0))) as client:
            response = await client.get("/whoami", headers=_bearer(_token(age=3500)))

        assert response.status_code == 200
        assert "x-orb-replacement-token" not in response.headers

    async def test_refresh_tokens_are_never_rotated(self):
        async with _client(_app(_strategy())) as client:
            response = await client.get(
                "/whoami", headers=_bearer(_token(age=3500, kind="refresh"))
            )

        assert "x-orb-replacement-token" not in response.headers

    async def test_old_token_stays_valid_during_the_grace_period_and_gets_the_same_replacement(
        self,
    ):
        old = _token(age=3000)
        async with _client(_app(_strategy())) as client:
            first = await client.get("/whoami", headers=_bearer(old))
            second = await client.get("/whoami", headers=_bearer(old))

        assert second.status_code == 200
        assert second.headers["x-orb-replacement-token"] == first.headers["x-orb-replacement-token"]

    async def test_old_token_is_rejected_after_the_grace_period(self):
        old = _token(age=3000)
        async with _client(_app(_strategy(rotation_grace=0))) as client:
            assert (await client.get("/whoami", headers=_bearer(old))).status_code == 200
            await asyncio.sleep(0.01)
            assert (await client.get("/whoami", headers=_bearer(old))).status_code == 401

    async def test_parallel_requests_in_the_window_mint_one_replacement(self):
        old = _token(age=3000)
        async with _client(_app(_strategy())) as client:
            with patch.object(enhanced_module.jwt, "encode", wraps=jwt.encode) as encode:
                responses = await asyncio.gather(
                    *(client.get("/whoami", headers=_bearer(old)) for _ in range(20))
                )

        assert encode.call_count == 1
        assert {r.status_code for r in responses} == {200}
        assert len({r.headers["x-orb-replacement-token"] for r in responses}) == 1

    async def test_auth_time_is_carried_into_replacements(self):
        login = int(time.time()) - 5000
        async with _client(_app(_strategy(max_session_seconds=10_000))) as client:
            response = await client.get(
                "/whoami", headers=_bearer(_token(age=3000, auth_time=login))
            )

        claims = jwt.decode(
            response.headers["x-orb-replacement-token"], SECRET, algorithms=["HS256"]
        )
        assert claims["auth_time"] == login

    async def test_auth_time_defaults_to_the_issue_time(self):
        async with _client(_app(_strategy())) as client:
            token = _token(age=3000)
            issued = jwt.decode(token, SECRET, algorithms=["HS256"])["iat"]
            response = await client.get("/whoami", headers=_bearer(token))

        claims = jwt.decode(
            response.headers["x-orb-replacement-token"], SECRET, algorithms=["HS256"]
        )
        assert claims["auth_time"] == issued

    async def test_chain_stops_once_the_session_cap_passes(self):
        strategy = _strategy(max_session_seconds=6000)
        started = int(time.time()) - 6500
        async with _client(_app(strategy)) as client:
            response = await client.get(
                "/whoami", headers=_bearer(_token(age=3000, auth_time=started))
            )

        # The token itself still works until its own expiry, but it is not renewed.
        assert response.status_code == 200
        assert "x-orb-replacement-token" not in response.headers

    async def test_default_session_cap_is_eight_token_lifetimes(self):
        assert _strategy().max_session_seconds == 8 * EXPIRY


class TestLogout:
    async def test_logout_revokes_the_token(self):
        app = _app(_strategy(rotation_window_fraction=0.0))
        token = _token()
        async with _client(app) as client:
            assert (await client.get("/whoami", headers=_bearer(token))).status_code == 200
            logout = await client.post("/api/v1/auth/logout", headers=_bearer(token))
            reuse = await client.get("/whoami", headers=_bearer(token))

        assert logout.status_code == 204
        assert reuse.status_code == 401

    async def test_logout_without_credentials_is_rejected(self):
        async with _client(_app(_strategy())) as client:
            response = await client.post("/api/v1/auth/logout")

        assert response.status_code == 401

    async def test_logout_with_a_strategy_that_cannot_revoke_still_returns_204(self):
        from orb.infrastructure.auth.strategy.bearer_token_strategy import BearerTokenStrategy

        strategy = BearerTokenStrategy(secret_key=SECRET)
        async with _client(_app(strategy)) as client:
            response = await client.post("/api/v1/auth/logout", headers=_bearer(_token()))

        assert response.status_code == 204

    async def test_api_key_logout_returns_204_without_a_revocation_audit(self):
        import hashlib

        from orb.config.schemas.server_schema import ApiKeySubConfig
        from orb.infrastructure.auth.strategy.api_key_strategy import ApiKeyAuthStrategy

        digest = hashlib.sha256(b"the-key").hexdigest()
        cfg = ApiKeySubConfig.model_validate({"keys": [{"id": "ci", "sha256": digest}]})
        strategy = ApiKeyAuthStrategy(cfg.keys)
        with patch.object(enhanced_module.AuthAuditLogger, "log_token_revoked") as revoked:
            async with _client(_app(strategy)) as client:
                response = await client.post(
                    "/api/v1/auth/logout", headers={"X-API-Key": "the-key"}
                )

        assert response.status_code == 204
        revoked.assert_not_called()


class TestMiddlewareStackIntegration:
    def test_read_only_mode_still_allows_logout(self):
        from orb.api.middleware.read_only_middleware import ReadOnlyMiddleware

        app = FastAPI()
        app.add_middleware(ReadOnlyMiddleware, enabled=True)
        app.state.auth_port = None
        app.include_router(auth_router, prefix="/api/v1")

        from fastapi.testclient import TestClient

        client = TestClient(app)

        assert client.post("/api/v1/auth/logout").status_code == 204

    def test_logout_route_is_registered_only_when_auth_is_enabled(self):
        from orb.api.server import create_fastapi_app
        from orb.config.schemas.server_schema import ServerConfig

        def paths(auth: dict) -> set[str]:
            app = create_fastapi_app(ServerConfig.model_validate({"enabled": True, "auth": auth}))
            return set(app.openapi()["paths"])

        off = paths({"enabled": False, "strategy": "none"})
        on = paths(
            {
                "enabled": True,
                "strategy": "bearer_token",
                "bearer_token": {"secret_key": SECRET},
            }
        )

        assert "/api/v1/auth/logout" not in off
        assert "/api/v1/auth/logout" in on

    def test_cors_exposes_the_replacement_header_only_when_rotation_is_on(self):
        from orb.api.middleware_stack import cors_expose_headers

        def cfg(fraction: float):
            from orb.config.schemas.server_schema import AuthConfig

            return AuthConfig.model_validate(
                {
                    "enabled": True,
                    "strategy": "bearer_token_enhanced",
                    "bearer_token": {"secret_key": SECRET, "rotation_window_fraction": fraction},
                }
            )

        assert cors_expose_headers(cfg(0.0)) == ["X-ORB-Scheduler"]
        assert cors_expose_headers(cfg(0.2)) == ["X-ORB-Scheduler", "X-ORB-Replacement-Token"]


def test_multi_worker_rotation_warning(caplog):
    import logging

    from orb.api.server import create_fastapi_app
    from orb.config.schemas.server_schema import ServerConfig

    def build(workers: int, fraction: float) -> list[str]:
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="orb.api.server"):
            create_fastapi_app(
                ServerConfig.model_validate(
                    {
                        "enabled": True,
                        "workers": workers,
                        "auth": {
                            "enabled": True,
                            "strategy": "bearer_token_enhanced",
                            "bearer_token": {
                                "secret_key": SECRET,
                                "rotation_window_fraction": fraction,
                            },
                        },
                    }
                )
            )
        return [
            r.getMessage()
            for r in caplog.records
            if "MULTI_WORKER_TOKEN_ROTATION" in r.getMessage()
        ]

    assert build(workers=2, fraction=0.2)
    assert not build(workers=1, fraction=0.2)
    assert not build(workers=2, fraction=0.0)
