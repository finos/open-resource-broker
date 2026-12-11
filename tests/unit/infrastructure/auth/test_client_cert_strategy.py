"""Unit and middleware-level tests for the client certificate strategy."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from orb.api.middleware.auth_middleware import AuthMiddleware
from orb.api.routers.me import router as me_router
from orb.config.schemas.server_schema import AuthConfig, ClientCertSubConfig
from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.adapters.ports.auth import AuthContext, AuthStatus
from orb.infrastructure.auth.strategy.client_cert_strategy import ClientCertAuthStrategy

pytestmark = [pytest.mark.unit]

PROXY = "10.0.0.5"
GOOD_XFCC = 'By=spiffe://mesh/proxy;Hash=abc123;Subject="CN=svc.example.com,O=Acme";URI=spiffe://mesh/ns/ci/sa/runner'
CN_ONLY_XFCC = 'By=spiffe://mesh/proxy;Subject="CN=svc.example.com,O=Acme"'


def _strategy(**overrides) -> ClientCertAuthStrategy:
    kwargs = {
        "trusted_proxies": [PROXY],
        "identity_roles": {"spiffe://mesh/ns/ci/sa/runner": ["operator"]},
        "default_roles": ["viewer"],
        "logger": MagicMock(),
    }
    kwargs.update(overrides)
    return ClientCertAuthStrategy(**kwargs)


def _context(*, peer=PROXY, xfcc=None, tls=None) -> AuthContext:
    headers = {} if xfcc is None else {"x-forwarded-client-cert": xfcc}
    metadata = {} if tls is None else {"tls": tls}
    return AuthContext(
        method="GET",
        path="/x",
        headers=headers,
        query_params={},
        direct_client_ip=peer,
        metadata=metadata,
    )


@pytest.mark.asyncio
class TestStrategy:
    async def test_peer_certificate_scope_contract(self):
        """The ASGI TLS extension carries the verified peer DN (servers that provide it)."""
        result = await _strategy(trusted_proxies=[]).authenticate(
            _context(peer="203.0.113.9", tls={"client_cert_name": "CN=robot,O=Acme"})
        )

        assert result.status == AuthStatus.SUCCESS
        assert result.user_id == "cert:robot"
        assert result.user_roles == ["viewer"]

    async def test_peer_certificate_with_a_verification_error_is_rejected(self):
        result = await _strategy().authenticate(
            _context(tls={"client_cert_name": "CN=robot", "client_cert_error": "expired"})
        )

        assert result.status == AuthStatus.FAILED

    async def test_xfcc_from_a_trusted_proxy_uses_the_uri_san_and_maps_roles(self):
        result = await _strategy().authenticate(_context(xfcc=GOOD_XFCC))

        assert result.status == AuthStatus.SUCCESS
        assert result.user_id == "cert:spiffe://mesh/ns/ci/sa/runner"
        assert result.user_roles == ["operator"]

    async def test_xfcc_without_uri_falls_back_to_subject_common_name(self):
        result = await _strategy().authenticate(_context(xfcc=CN_ONLY_XFCC))

        assert result.user_id == "cert:svc.example.com"
        assert result.user_roles == ["viewer"]

    async def test_xfcc_from_an_untrusted_peer_is_ignored(self):
        result = await _strategy().authenticate(_context(peer="203.0.113.9", xfcc=GOOD_XFCC))

        assert result.status == AuthStatus.FAILED

    async def test_no_certificate_is_rejected(self):
        result = await _strategy().authenticate(_context())

        assert result.status == AuthStatus.FAILED

    @pytest.mark.parametrize(
        "xfcc",
        [
            "garbage",
            'Subject="CN=a";Subject="CN=b"',
            f"{CN_ONLY_XFCC},{CN_ONLY_XFCC}",
            'Subject="CN=a;URI=spiffe://x',
            'Subject="O=NoCommonName"',
            'Subject="CN=a,CN=b"',
            "Unknown=value",
            'URI=;Subject="CN=a"',
            "",
        ],
    )
    async def test_malformed_xfcc_is_rejected(self, xfcc):
        result = await _strategy().authenticate(_context(xfcc=xfcc))

        assert result.status == AuthStatus.FAILED

    async def test_truncated_xfcc_is_rejected(self):
        padded = CN_ONLY_XFCC + ";Hash=" + "a" * 2000
        truncated = padded[:1000]

        result = await _strategy().authenticate(_context(xfcc=truncated))

        assert result.status == AuthStatus.FAILED


class TestConfig:
    def test_empty_trusted_proxies_logs_a_warning(self):
        logger = MagicMock()
        _strategy(trusted_proxies=[], logger=logger)

        messages = [str(c.args[0]) for c in logger.warning.call_args_list]
        assert any("no usable certificate source" in m for m in messages)

    def test_trusted_proxies_present_logs_no_warning(self):
        logger = MagicMock()
        _strategy(logger=logger)

        logger.warning.assert_not_called()

    def test_selecting_the_strategy_without_its_config_raises(self):
        with pytest.raises(ConfigurationError):
            ClientCertAuthStrategy.from_auth_config(
                AuthConfig.model_validate({"enabled": True, "strategy": "client_cert"})
            )

    def test_defaults(self):
        cfg = ClientCertSubConfig.model_validate({})

        assert cfg.trusted_proxies == [] and cfg.default_roles == ["viewer"]

    def test_registered_and_buildable(self):
        from orb.infrastructure.auth.registry import get_auth_registry

        auth_config = AuthConfig.model_validate(
            {
                "enabled": True,
                "strategy": "client_cert",
                "client_cert": {"trusted_proxies": [PROXY]},
            }
        )

        assert get_auth_registry().get_strategy("client_cert", auth_config).get_strategy_name() == (
            "client_cert"
        )


def _app(strategy: ClientCertAuthStrategy, trusted_proxies=None) -> FastAPI:
    app = FastAPI()
    app.add_middleware(
        AuthMiddleware,
        auth_port=strategy,
        require_auth=True,
        trusted_proxies=trusted_proxies or [],
    )
    app.include_router(me_router)

    @app.get("/whoami")
    def whoami(request: Request):
        return {"user": request.state.user_id, "roles": request.state.user_roles}

    return app


class TestThroughTheAuthMiddleware:
    def test_xfcc_from_a_trusted_proxy_authenticates_end_to_end(self):
        client = TestClient(_app(_strategy()), client=(PROXY, 5000))

        response = client.get("/whoami", headers={"X-Forwarded-Client-Cert": GOOD_XFCC})

        assert response.status_code == 200
        assert response.json() == {
            "user": "cert:spiffe://mesh/ns/ci/sa/runner",
            "roles": ["operator"],
        }

    def test_identity_is_visible_through_me(self):
        client = TestClient(_app(_strategy()), client=(PROXY, 5000))

        response = client.get("/me/", headers={"X-Forwarded-Client-Cert": GOOD_XFCC})

        assert response.status_code == 200
        assert response.json()["username"] == "cert:spiffe://mesh/ns/ci/sa/runner"
        assert response.json()["role"] == "operator"

    def test_same_header_from_an_untrusted_peer_is_rejected(self):
        client = TestClient(_app(_strategy()), client=("203.0.113.9", 5000))

        response = client.get("/whoami", headers={"X-Forwarded-Client-Cert": GOOD_XFCC})

        assert response.status_code == 401

    def test_spoofed_x_forwarded_for_equal_to_a_trusted_proxy_is_ignored(self):
        client = TestClient(
            _app(_strategy(), trusted_proxies=[PROXY]), client=("203.0.113.9", 5000)
        )

        response = client.get(
            "/whoami",
            headers={"X-Forwarded-Client-Cert": GOOD_XFCC, "X-Forwarded-For": PROXY},
        )

        assert response.status_code == 401

    def test_missing_certificate_is_rejected(self):
        client = TestClient(_app(_strategy()), client=(PROXY, 5000))

        assert client.get("/whoami").status_code == 401

    def test_value_longer_than_the_middleware_limit_is_rejected(self):
        padded = CN_ONLY_XFCC + ";Hash=" + "a" * 2000
        client = TestClient(_app(_strategy()), client=(PROXY, 5000))

        response = client.get("/whoami", headers={"X-Forwarded-Client-Cert": padded})

        assert response.status_code == 401

    def test_second_header_line_wins_only_if_it_parses_alone(self):
        client = TestClient(_app(_strategy()), client=(PROXY, 5000))

        good_last = client.get(
            "/whoami",
            headers=[
                ("X-Forwarded-Client-Cert", "garbage"),
                ("X-Forwarded-Client-Cert", GOOD_XFCC),
            ],
        )
        bad_last = client.get(
            "/whoami",
            headers=[
                ("X-Forwarded-Client-Cert", GOOD_XFCC),
                ("X-Forwarded-Client-Cert", "garbage"),
            ],
        )

        assert good_last.status_code == 200
        assert good_last.json()["user"] == "cert:spiffe://mesh/ns/ci/sa/runner"
        assert bad_last.status_code == 401

    def test_tls_extension_from_the_server_reaches_the_strategy(self):
        seen: dict = {}

        class _Probe(ClientCertAuthStrategy):
            async def authenticate(self, context):
                seen.update(context.metadata)
                return await super().authenticate(context)

        app = _app(
            _Probe(
                trusted_proxies=[], identity_roles={}, default_roles=["viewer"], logger=MagicMock()
            )
        )

        async def inject_tls(scope, receive, send):
            if scope["type"] == "http":
                scope["extensions"] = {"tls": {"client_cert_name": "CN=robot", "extra": "dropped"}}
            await app(scope, receive, send)

        client = TestClient(inject_tls)  # type: ignore[arg-type]
        response = client.get("/whoami")

        assert response.status_code == 200
        assert seen["tls"] == {"client_cert_name": "CN=robot"}
