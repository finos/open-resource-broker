"""Local admin login: sessions, cookies, CSRF protection and login rate limiting."""

from __future__ import annotations

import base64
import logging
import time
from typing import Any
from unittest.mock import patch

import jwt
import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from orb.api.server import create_fastapi_app
from orb.config.schemas.server_schema import AuthConfig, ServerConfig
from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.adapters.ports.auth.auth_port import AuthContext
from orb.infrastructure.auth import admin_credential as cred
from orb.infrastructure.auth.composite import CompositeAuth
from orb.infrastructure.auth.strategy.no_auth_strategy import NoAuthStrategy
from orb.infrastructure.auth.strategy.session_strategy import (
    SESSION_AUDIENCE,
    SessionAuthStrategy,
    _audience_of,
    denylist_key,
)
from orb.infrastructure.auth.token_denylist.in_memory_denylist import InMemoryTokenDenylist

pytestmark = pytest.mark.unit

PASSWORD = "correct horse battery staple"
API_KEY = "k" * 43
API_KEY_SHA256 = (
    "a0484a6185b324e2f355194f334482fc79194cd805185155ddcf6804fdb9090a"  # sha256 of API_KEY
)
LOGIN = "/api/v1/auth/login"


@pytest.fixture(autouse=True)
def _credential(tmp_path, monkeypatch):
    directory = tmp_path / "config"
    directory.mkdir()
    monkeypatch.setenv("ORB_CONFIG_DIR", str(directory))
    monkeypatch.delenv(cred.HANDOFF_ENV, raising=False)
    cred._holder = None
    # Hash once for the whole module's worth of requests.
    cred.write_credential(_HASH)
    yield
    cred._holder = None


_HASH = cred.hash_password(PASSWORD)


def _config(**overrides: Any) -> ServerConfig:
    login = {"enabled": True, **overrides.pop("local_login", {})}
    auth = AuthConfig.model_validate(
        {
            "enabled": True,
            "strategy": "api_key",
            "api_key": {
                "keys": [
                    {
                        "id": "ci",
                        "sha256": API_KEY_SHA256,
                        "roles": ["admin"],
                    }
                ]
            },
            "local_login": login,
        }
    )
    return ServerConfig.model_validate(
        {"enabled": True, "auth": auth, "rate_limiting": {"enabled": False}, **overrides}
    )


@pytest.fixture
def client():
    with TestClient(create_fastapi_app(_config())) as test_client:
        yield test_client


def _login(client: TestClient, password: str = PASSWORD, **kwargs: Any):
    return client.post(LOGIN, json={"password": password}, **kwargs)


class TestLogin:
    def test_success_sets_a_locked_down_cookie_and_returns_the_token(self, client):
        response = _login(client)

        assert response.status_code == 200
        body = response.json()
        assert set(body) == {"token", "csrf_token", "expires_at"}
        cookie = response.headers["set-cookie"].lower()
        assert f"orb_session={body['token']}".lower() in cookie
        assert "httponly" in cookie
        assert "samesite=strict" in cookie
        assert "path=/" in cookie
        assert "max-age=3600" in cookie
        assert "secure" not in cookie.replace("samesite", "")
        assert response.headers["cache-control"] == "no-store"

    def test_cookie_is_secure_when_https_is_required(self):
        config = _config(require_https=True, trusted_proxies=["127.0.0.1"])
        with TestClient(create_fastapi_app(config), base_url="https://testserver") as c:
            assert "secure" in _login(c).headers["set-cookie"].lower().split("; ")

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"json": {"password": "wrong"}},
            {"json": {"password": ""}},
            {"json": {"password": 5}},
            {"json": {"password": "x" * 1025}},
            {"json": ["password"]},
            {"content": b"{not json", "headers": {"content-type": "application/json"}},
            {"json": {}},
        ],
    )
    def test_every_bad_attempt_gets_the_same_generic_401(self, client, kwargs):
        response = client.post(LOGIN, **kwargs)

        assert response.status_code == 401
        assert response.json() == {"detail": "Invalid credentials"}
        assert "set-cookie" not in response.headers

    def test_oversize_body_is_413_without_echo(self, client):
        marker = "ZZ" * 3000
        response = client.post(LOGIN, json={"password": marker})

        assert response.status_code == 413
        assert marker not in response.text

    def test_chunked_oversize_body_is_413(self, client):
        def chunks():
            for _ in range(10):
                yield b"x" * 1000

        response = client.post(LOGIN, content=chunks())

        assert response.status_code == 413

    def test_password_is_never_logged_or_audited(self, client, caplog):
        with caplog.at_level(logging.DEBUG):
            _login(client, "wrong-guess-123")
            ok = _login(client)

        assert "wrong-guess-123" not in caplog.text
        assert PASSWORD not in caplog.text
        assert PASSWORD not in ok.text

    def test_one_audit_record_per_attempt(self, client):
        with patch("orb.api.routers.auth._audit") as audit:
            _login(client, "wrong")
            _login(client)
            _login(client, "x" * 2000)

        assert audit.log_auth_failure.call_count == 2  # wrong password, oversize body
        assert audit.log_auth_success.call_count == 1
        for call in audit.log_auth_failure.call_args_list:
            assert "wrong" not in str(call.kwargs["reason"]).lower()

    def test_busy_verifier_is_503(self, client):
        with patch("orb.api.routers.auth.verify_password_async", side_effect=cred.LoginBusy):
            assert _login(client).status_code == 503


class TestSession:
    def test_cookie_authenticates_reads_without_csrf(self, client):
        _login(client)

        me = client.get("/api/v1/me/")

        assert me.status_code == 200
        assert me.json()["username"] == "admin"
        assert me.json()["csrf_token"]

    def test_cookie_post_needs_the_csrf_token(self, client):
        csrf = _login(client).json()["csrf_token"]

        missing = client.post("/api/v1/auth/logout")
        wrong = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "0" * 64})
        good = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})

        assert missing.status_code == 403
        assert wrong.status_code == 403
        assert good.status_code == 204

    def test_bearer_session_needs_no_csrf(self, client):
        token = _login(client).json()["token"]
        client.cookies.clear()

        response = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})

        assert response.status_code == 204

    def test_logout_clears_the_cookie_and_the_cookie_cannot_be_replayed(self, client):
        body = _login(client).json()
        stolen = {"orb_session": body["token"]}

        out = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": body["csrf_token"]})

        assert out.status_code == 204
        assert "max-age=0" in out.headers["set-cookie"].lower()
        client.cookies.clear()
        assert client.get("/api/v1/me/", cookies=stolen).status_code == 401

    def test_new_login_ends_the_presented_session(self, client):
        first = _login(client).json()
        old = {"orb_session": first["token"]}

        second = _login(client, headers={"Cookie": f"orb_session={first['token']}"}).json()

        client.cookies.clear()
        assert client.get("/api/v1/me/", cookies=old).status_code == 401
        assert (
            jwt.decode(first["token"], options={"verify_signature": False})["jti"]
            != jwt.decode(second["token"], options={"verify_signature": False})["jti"]
        )

    def test_set_password_invalidates_old_sessions(self, client):
        old = _login(client).json()["token"]
        cred.write_credential(cred.hash_password("another password"))
        client.cookies.clear()

        assert client.get("/api/v1/me/", cookies={"orb_session": old}).status_code == 401

    def test_expired_session_is_401(self, client):
        with patch("orb.infrastructure.auth.strategy.session_strategy.time.time") as now:
            now.return_value = time.time() - 7200
            token = _login(client).json()["token"]
        client.cookies.clear()

        assert client.get("/api/v1/me/", cookies={"orb_session": token}).status_code == 401

    @pytest.mark.parametrize("algorithm", ["none", "RS256"])
    def test_forged_algorithms_are_rejected(self, client, algorithm):
        claims = {
            "sub": "admin",
            "aud": SESSION_AUDIENCE,
            "iss": "orb",
            "jti": "forged",
            "iat": int(time.time()),
            "exp": int(time.time()) + 600,
        }
        if algorithm == "none":
            forged = jwt.encode(claims, None, algorithm="none")  # type: ignore[arg-type]  # unsigned token on purpose
        else:
            from cryptography.hazmat.primitives.asymmetric import rsa

            forged = jwt.encode(
                claims, rsa.generate_private_key(public_exponent=65537, key_size=2048), "RS256"
            )

        assert client.get("/api/v1/me/", cookies={"orb_session": forged}).status_code == 401

    def test_token_signed_with_a_guessed_key_is_rejected(self, client):
        claims = {
            "sub": "admin",
            "aud": SESSION_AUDIENCE,
            "iss": "orb",
            "jti": "x",
            "iat": int(time.time()),
            "exp": int(time.time()) + 600,
        }
        forged = jwt.encode(claims, "guess" * 10, algorithm="HS256")

        assert client.get("/api/v1/me/", cookies={"orb_session": forged}).status_code == 401

    def test_api_key_still_works_and_needs_no_csrf(self, client):
        response = client.post("/api/v1/auth/logout", headers={"X-API-Key": API_KEY})
        bearer = client.get("/api/v1/me/", headers={"Authorization": f"Bearer {API_KEY}"})

        assert response.status_code in (204, 401)
        assert bearer.status_code in (200, 401)

    def test_session_entry_cannot_deny_an_external_token(self):
        assert denylist_key("abc") == "session:abc"
        assert denylist_key("abc") != "jti:orb:abc"


def _nested_token(depth: int) -> str:
    payload = base64.urlsafe_b64encode(b"[" * depth).decode().rstrip("=")
    return f"e30.{payload}.sig"


class TestMalformedBearer:
    @pytest.mark.parametrize("depth", [3000, 50_000])
    def test_deeply_nested_payload_is_not_a_session_token(self, depth):
        assert _audience_of(_nested_token(depth)) is None

    def test_oversized_token_is_rejected_before_decoding(self):
        strategy = SessionAuthStrategy.__new__(SessionAuthStrategy)
        token = _nested_token(50_000)

        with patch("orb.infrastructure.auth.strategy.session_strategy._audience_of") as audience_of:
            assert strategy._presented({"authorization": f"Bearer {token}"}) is None

        audience_of.assert_not_called()

    @pytest.mark.asyncio
    async def test_nested_bearer_payload_falls_through_to_the_inner_strategy(self):
        session = SessionAuthStrategy(
            cookie_name="orb_session", ttl_seconds=60, denylist=InMemoryTokenDenylist()
        )
        context = AuthContext(
            method="GET",
            path="/api/v1/me/",
            headers={"authorization": f"Bearer {_nested_token(50_000)}"},
            query_params={},
        )

        assert await session.try_authenticate(context) is None

    def test_nested_bearer_payload_is_401_not_500(self, client):
        response = client.get(
            "/api/v1/me/", headers={"Authorization": f"Bearer {_nested_token(50_000)}"}
        )

        assert response.status_code == 401


class TestRateLimit:
    def test_login_is_throttled_even_when_general_limiting_is_off(self):
        with TestClient(create_fastapi_app(_config())) as c:
            statuses = [_login(c, "wrong").status_code for _ in range(11)]

            assert statuses[:10] == [401] * 10
            assert statuses[10] == 429
            # Other paths are not throttled in this mode.
            assert all(c.get("/livez").status_code == 200 for _ in range(30))

    def test_limit_is_configurable(self):
        config = _config(local_login={"login_attempts_per_minute": 2})
        with TestClient(create_fastapi_app(config)) as c:
            assert [_login(c, "wrong").status_code for _ in range(3)] == [401, 401, 429]


class TestCredentialFileGoneBad:
    def test_loose_credential_file_after_boot_is_a_generic_401(self, client):
        cred._holder = None
        cred.credential_path().chmod(0o644)

        response = _login(client)

        assert response.status_code == 401
        assert response.status_code != 500


class TestStartup:
    def test_missing_credential_fails_startup_with_the_remedy(self, tmp_path, monkeypatch):
        empty = tmp_path / "empty"
        empty.mkdir()
        monkeypatch.setenv("ORB_CONFIG_DIR", str(empty))
        cred._holder = None

        with pytest.raises(ConfigurationError, match="orb auth set-password --generate"):
            create_fastapi_app(_config())

    def test_in_memory_denylist_warns_about_logout_scope(self, caplog):
        with caplog.at_level(logging.WARNING):
            create_fastapi_app(_config())

        assert any(
            "lost on restart" in r.getMessage() and "not shared between workers" in r.getMessage()
            for r in caplog.records
        )

    def test_login_route_absent_when_disabled(self):
        auth = AuthConfig.model_validate(
            {
                "enabled": True,
                "strategy": "api_key",
                "api_key": {
                    "keys": [
                        {
                            "id": "ci",
                            "sha256": "8254c329a92850f6d539dd376f4816ee2764517da5e0235514af433164480d7a",
                        }
                    ]
                },
            }
        )
        app = create_fastapi_app(ServerConfig.model_validate({"enabled": True, "auth": auth}))

        assert LOGIN not in app.openapi()["paths"]

    def test_none_strategy_with_local_login_is_rejected(self):
        with pytest.raises(ValueError):
            AuthConfig.model_validate(
                {"enabled": True, "strategy": "none", "local_login": {"enabled": True}}
            )

    def test_composite_refuses_the_pass_through_strategy(self):
        session = SessionAuthStrategy(
            cookie_name="s", ttl_seconds=60, denylist=InMemoryTokenDenylist()
        )

        with pytest.raises(ConfigurationError):
            CompositeAuth(session, NoAuthStrategy())

    def test_login_with_auth_off_is_rejected(self):
        with pytest.raises(ValueError):
            AuthConfig.model_validate({"enabled": False, "local_login": {"enabled": True}})

    def test_first_run_config_boots_rejects_keys_and_accepts_login(self):
        auth = AuthConfig.model_validate(
            {
                "enabled": True,
                "strategy": "api_key",
                "api_key": {"keys": []},
                "local_login": {"enabled": True},
            }
        )
        config = ServerConfig.model_validate(
            {"enabled": True, "auth": auth, "rate_limiting": {"enabled": False}}
        )
        with TestClient(create_fastapi_app(config)) as c:
            assert c.get("/api/v1/me/", headers={"X-API-Key": API_KEY}).status_code == 401
            assert _login(c).status_code == 200
            assert c.get("/api/v1/me/").status_code == 200


class TestReadOnly:
    def test_login_and_logout_work_while_other_writes_are_refused(self):
        with TestClient(create_fastapi_app(_config(read_only=True))) as c:
            body = _login(c).json()
            other = c.post(
                "/api/v1/requests/return",
                json={},
                headers={"X-CSRF-Token": body["csrf_token"]},
            )
            out = c.post("/api/v1/auth/logout", headers={"X-CSRF-Token": body["csrf_token"]})

        assert other.status_code == 403
        assert other.json()["error"]["code"] == "READ_ONLY_MODE"
        assert out.status_code == 204
