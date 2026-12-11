"""Unit tests for the service-account JWT strategy."""

from __future__ import annotations

import base64
import json
from typing import Any
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from orb.config.schemas.server_schema import AuthConfig, ServiceAccountJWTSubConfig
from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.adapters.ports.auth import AuthStatus
from orb.infrastructure.auth import jwks as jwks_module
from orb.infrastructure.auth.strategy.service_account_jwt_strategy import (
    ServiceAccountJWTStrategy,
)
from orb.infrastructure.auth.token_denylist import InMemoryTokenDenylist
from orb.infrastructure.auth.token_fingerprint import fingerprint_token
from tests.unit.infrastructure.auth.jwt_helpers import TestIssuer, bearer_context, response

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]

JWKS_URL = "https://idp.example.com/jwks.json"
ISSUER = "https://idp.example.com"


@pytest.fixture(autouse=True)
def _clean_jwks_state():
    jwks_module.SHARED_JWKS_CACHE.clear()
    jwks_module._last_forced.clear()
    yield
    jwks_module.SHARED_JWKS_CACHE.clear()
    jwks_module._last_forced.clear()


@pytest.fixture
def issuer() -> TestIssuer:
    return TestIssuer(issuer=ISSUER)


def _strategy(denylist=None) -> ServiceAccountJWTStrategy:
    return ServiceAccountJWTStrategy(
        jwks_url=JWKS_URL,
        issuer=ISSUER,
        audience="orb",
        denylist=denylist or InMemoryTokenDenylist(),
    )


async def _authenticate(strategy, issuer, token) -> Any:
    with patch("requests.get", side_effect=lambda *a, **k: response(issuer.jwks)):
        return await strategy.authenticate(bearer_context(token))


async def test_valid_token_authenticates_with_roles_and_fingerprint(issuer):
    token = issuer.token()
    result = await _authenticate(_strategy(), issuer, token)

    assert result.status == AuthStatus.SUCCESS
    assert result.user_id == "svc-account"
    assert result.user_roles == ["operator"]
    assert result.token == fingerprint_token(token)
    assert token not in repr(result)


async def test_hs256_token_signed_with_the_public_key_is_rejected(issuer):
    public_pem = json.dumps(issuer.jwk)
    forged = _forge_hs256(issuer, public_pem)
    result = await _authenticate(_strategy(), issuer, forged)

    assert result.status in (AuthStatus.INVALID, AuthStatus.FAILED)


def _forge_hs256(issuer: TestIssuer, secret: str) -> str:
    """Hand-build an HS256 JWT so the test does not depend on PyJWT refusing PEM secrets."""
    import hashlib
    import hmac
    import time

    def b64(data: bytes) -> bytes:
        return base64.urlsafe_b64encode(data).rstrip(b"=")

    header = b64(json.dumps({"alg": "HS256", "typ": "JWT", "kid": issuer.kid}).encode())
    now = int(time.time())
    payload = b64(
        json.dumps(
            {
                "iss": ISSUER,
                "aud": "orb",
                "sub": "attacker",
                "iat": now,
                "exp": now + 600,
                "jti": "x",
                "roles": ["admin"],
            }
        ).encode()
    )
    signature = hmac.new(secret.encode(), header + b"." + payload, hashlib.sha256).digest()
    return (header + b"." + payload + b"." + b64(signature)).decode()


async def test_alg_none_token_is_rejected(issuer):
    header = base64.urlsafe_b64encode(
        json.dumps({"alg": "none", "kid": issuer.kid}).encode()
    ).rstrip(b"=")
    body = base64.urlsafe_b64encode(
        json.dumps({"iss": ISSUER, "aud": "orb", "sub": "a", "exp": 9999999999}).encode()
    ).rstrip(b"=")
    token = (header + b"." + body + b".AAAA").decode()

    result = await _authenticate(_strategy(), issuer, token)

    assert result.status != AuthStatus.SUCCESS


async def test_token_signed_with_another_rsa_algorithm_is_rejected(issuer):
    result = await _authenticate(_strategy(), issuer, issuer.token(algorithm="RS384"))

    assert result.status == AuthStatus.INVALID


async def test_wrong_audience_is_rejected(issuer):
    result = await _authenticate(_strategy(), issuer, issuer.token(audience="someone-else"))

    assert result.status == AuthStatus.INVALID


async def test_wrong_issuer_is_rejected(issuer):
    result = await _authenticate(_strategy(), issuer, issuer.token(iss="https://evil.example.com"))

    assert result.status == AuthStatus.INVALID


async def test_expired_token_is_reported_as_expired(issuer):
    result = await _authenticate(_strategy(), issuer, issuer.token(exp=1, iat=0))

    assert result.status == AuthStatus.EXPIRED


@pytest.mark.parametrize("claim", ["jti", "exp", "iat", "sub", "aud", "iss"])
async def test_missing_required_claim_is_rejected(issuer, claim):
    result = await _authenticate(_strategy(), issuer, issuer.token(drop=(claim,)))

    assert result.status in (AuthStatus.INVALID, AuthStatus.EXPIRED)


async def test_unknown_kid_is_rejected(issuer):
    other = TestIssuer(kid="other", issuer=ISSUER)
    result = await _authenticate(_strategy(), issuer, other.token())

    assert result.status == AuthStatus.INVALID


async def test_revoked_jti_is_rejected_and_unrevoked_jti_can_be_reused(issuer):
    strategy = _strategy()
    token = issuer.token(jti="reusable")

    assert (await _authenticate(strategy, issuer, token)).status == AuthStatus.SUCCESS
    assert (await _authenticate(strategy, issuer, token)).status == AuthStatus.SUCCESS

    assert await strategy.revoke_token(token) is True
    assert (await _authenticate(strategy, issuer, token)).status == AuthStatus.INVALID


async def test_jti_revocation_is_per_issuer_and_a_raw_token_equal_to_jti_is_unaffected(issuer):
    denylist = InMemoryTokenDenylist()
    strategy = _strategy(denylist)
    await denylist.add_token("jti:https://other-issuer.example.com:jti-1")
    await denylist.add_token("jti-1")

    result = await _authenticate(strategy, issuer, issuer.token(jti="jti-1"))

    assert result.status == AuthStatus.SUCCESS


async def test_forged_token_cannot_be_revoked(issuer):
    strategy = _strategy()
    forged = issuer.token(key=TestIssuer().private_key, jti="victim")

    with patch("requests.get", side_effect=lambda *a, **k: response(issuer.jwks)):
        assert await strategy.revoke_token(forged) is False
    assert (await _authenticate(strategy, issuer, issuer.token(jti="victim"))).status == (
        AuthStatus.SUCCESS
    )


async def test_missing_authorization_header_fails(issuer):
    from orb.infrastructure.adapters.ports.auth import AuthContext

    result = await _strategy().authenticate(
        AuthContext(method="GET", path="/x", headers={}, query_params={})
    )

    assert result.status == AuthStatus.FAILED


async def test_unreachable_jwks_endpoint_fails_closed(issuer):
    import requests

    with patch("requests.get", side_effect=requests.ConnectionError("down")):
        result = await _strategy().authenticate(bearer_context(issuer.token()))

    assert result.status == AuthStatus.FAILED


def test_in_memory_denylist_logs_a_single_process_warning():
    warnings: list[str] = []

    class _Logger:
        def warning(self, msg, *args):
            warnings.append(msg % args if args else msg)

        def error(self, *a, **k):
            return None

        def debug(self, *a, **k):
            return None

        def info(self, *a, **k):
            return None

    ServiceAccountJWTStrategy(
        jwks_url=JWKS_URL,
        issuer=ISSUER,
        audience="orb",
        denylist=InMemoryTokenDenylist(),
        logger=_Logger(),
    )

    assert any("in-memory denylist" in w for w in warnings)


class TestConfig:
    def test_audience_is_required(self):
        with pytest.raises(ValidationError):
            ServiceAccountJWTSubConfig.model_validate({"jwks_url": JWKS_URL, "issuer": ISSUER})

    def test_empty_audience_is_rejected(self):
        with pytest.raises(ValidationError):
            ServiceAccountJWTSubConfig.model_validate(
                {"jwks_url": JWKS_URL, "issuer": ISSUER, "audience": ""}
            )

    def test_http_jwks_url_is_rejected(self):
        with pytest.raises(ValidationError, match="https"):
            ServiceAccountJWTSubConfig.model_validate(
                {
                    "jwks_url": "http://idp.example.com/jwks.json",
                    "issuer": ISSUER,
                    "audience": "orb",
                }
            )

    def test_selecting_the_strategy_without_its_config_raises(self):
        auth_config = AuthConfig.model_validate(
            {"enabled": True, "strategy": "service_account_jwt"}
        )
        with pytest.raises(ConfigurationError):
            ServiceAccountJWTStrategy.from_auth_config(auth_config)

    def test_registered_in_the_auth_registry(self):
        from orb.infrastructure.auth.registry import get_auth_registry

        assert "service_account_jwt" in get_auth_registry().list_strategies()

    def test_builds_from_auth_config(self):
        auth_config = AuthConfig.model_validate(
            {
                "enabled": True,
                "strategy": "service_account_jwt",
                "service_account_jwt": {
                    "jwks_url": JWKS_URL,
                    "issuer": ISSUER,
                    "audience": "orb",
                },
            }
        )

        strategy = ServiceAccountJWTStrategy.from_auth_config(auth_config)

        assert strategy.get_strategy_name() == "service_account_jwt"


def test_enhanced_bearer_and_service_account_share_the_registered_denylist():
    from orb.infrastructure.auth.strategy.bearer_token_strategy_enhanced import (
        EnhancedBearerTokenStrategy,
    )

    shared = InMemoryTokenDenylist()
    auth_config = AuthConfig.model_validate(
        {
            "enabled": True,
            "strategy": "bearer_token_enhanced",
            "bearer_token": {"secret_key": "k" * 40},
        }
    )

    with patch(
        "orb.infrastructure.auth.strategy.bearer_token_strategy_enhanced.resolve_denylist",
        return_value=shared,
    ):
        strategy = EnhancedBearerTokenStrategy.from_auth_config(auth_config)

    assert strategy.denylist is shared
