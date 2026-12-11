"""Unit tests for the OIDC strategy."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests
from pydantic import ValidationError

from orb.config.schemas.server_schema import AuthConfig, OIDCSubConfig
from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.adapters.ports.auth import AuthStatus
from orb.infrastructure.auth import jwks as jwks_module
from orb.infrastructure.auth.strategy.oidc_strategy import OIDCAuthStrategy
from orb.infrastructure.auth.token_denylist import InMemoryTokenDenylist
from tests.unit.infrastructure.auth.jwt_helpers import TestIssuer, bearer_context, response

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]

ISSUER = "https://login.example.com/tenant"
DISCOVERY_URL = f"{ISSUER}/.well-known/openid-configuration"
JWKS_URI = "https://login.example.com/tenant/keys"


@pytest.fixture(autouse=True)
def _clean_jwks_state():
    jwks_module.SHARED_JWKS_CACHE.clear()
    jwks_module._last_forced.clear()
    yield
    jwks_module.SHARED_JWKS_CACHE.clear()
    jwks_module._last_forced.clear()


def _strategy(**overrides) -> OIDCAuthStrategy:
    kwargs = {"issuer": ISSUER, "audience": "orb", "denylist": InMemoryTokenDenylist()}
    kwargs.update(overrides)
    return OIDCAuthStrategy(**kwargs)


def _fake_get(issuer: TestIssuer, discovery=None):
    document = {"issuer": ISSUER, "jwks_uri": JWKS_URI} if discovery is None else discovery
    calls: list[str] = []

    def fake(url, **_kwargs):
        calls.append(url)
        if url == DISCOVERY_URL:
            return response(document)
        if url == JWKS_URI:
            return response(issuer.jwks)
        return response({}, status=404)

    fake.calls = calls  # type: ignore[attr-defined]
    return fake


async def test_valid_token_authenticates_through_discovery():
    issuer = TestIssuer(issuer=ISSUER)
    fake = _fake_get(issuer)
    with patch("requests.get", side_effect=fake):
        result = await _strategy().authenticate(bearer_context(issuer.token()))

    assert result.status == AuthStatus.SUCCESS
    assert result.user_roles == ["operator"]


async def test_discovery_is_fetched_once_then_served_from_cache():
    issuer = TestIssuer(issuer=ISSUER)
    fake = _fake_get(issuer)
    strategy = _strategy()
    with patch("requests.get", side_effect=fake):
        await strategy.authenticate(bearer_context(issuer.token()))
        await strategy.authenticate(bearer_context(issuer.token()))

    assert fake.calls.count(DISCOVERY_URL) == 1
    assert fake.calls.count(JWKS_URI) == 1


@pytest.mark.parametrize(
    "document",
    [
        pytest.param({"issuer": "https://evil.example.com", "jwks_uri": JWKS_URI}, id="issuer"),
        pytest.param({"issuer": ISSUER, "jwks_uri": "http://login.example.com/keys"}, id="http"),
        pytest.param({"issuer": ISSUER}, id="no-jwks-uri"),
        pytest.param({"issuer": ISSUER, "jwks_uri": 5}, id="uri-not-string"),
        pytest.param({"issuer": ISSUER + "/", "jwks_uri": JWKS_URI}, id="issuer-not-exact"),
    ],
)
async def test_bad_discovery_document_fails_closed(document):
    issuer = TestIssuer(issuer=ISSUER)
    fake = _fake_get(issuer, discovery=document)
    with patch("requests.get", side_effect=fake):
        result = await _strategy().authenticate(bearer_context(issuer.token()))

    assert result.status in (AuthStatus.FAILED, AuthStatus.INVALID)
    assert JWKS_URI not in fake.calls


async def test_discovery_document_that_is_not_an_object_fails_closed():
    issuer = TestIssuer(issuer=ISSUER)
    with patch("requests.get", side_effect=lambda url, **k: response(["x"])):
        result = await _strategy().authenticate(bearer_context(issuer.token()))

    assert result.status == AuthStatus.FAILED


async def test_issuer_mismatch_in_token_is_rejected():
    issuer = TestIssuer(issuer=ISSUER)
    token = issuer.token(iss="https://evil.example.com")
    with patch("requests.get", side_effect=_fake_get(issuer)):
        result = await _strategy().authenticate(bearer_context(token))

    assert result.status == AuthStatus.INVALID


async def test_wrong_audience_is_rejected():
    issuer = TestIssuer(issuer=ISSUER)
    with patch("requests.get", side_effect=_fake_get(issuer)):
        result = await _strategy().authenticate(bearer_context(issuer.token(audience="other")))

    assert result.status == AuthStatus.INVALID


async def test_jti_is_optional_but_revocation_applies_when_present():
    issuer = TestIssuer(issuer=ISSUER)
    strategy = _strategy()
    with patch("requests.get", side_effect=_fake_get(issuer)):
        assert (
            await strategy.authenticate(bearer_context(issuer.token(drop=("jti",))))
        ).status == AuthStatus.SUCCESS
        token = issuer.token(jti="revoke-me")
        assert await strategy.revoke_token(token) is True
        assert (await strategy.authenticate(bearer_context(token))).status == AuthStatus.INVALID


async def test_jwks_uri_override_skips_discovery():
    issuer = TestIssuer(issuer=ISSUER)
    fake = _fake_get(issuer)
    with patch("requests.get", side_effect=fake):
        result = await _strategy(jwks_uri_override=JWKS_URI).authenticate(
            bearer_context(issuer.token())
        )

    assert result.status == AuthStatus.SUCCESS
    assert DISCOVERY_URL not in fake.calls


async def test_unreachable_discovery_fails_closed():
    issuer = TestIssuer(issuer=ISSUER)
    with patch("requests.get", side_effect=requests.ConnectionError("down")):
        result = await _strategy().authenticate(bearer_context(issuer.token()))

    assert result.status == AuthStatus.FAILED


class TestConfig:
    def test_missing_audience_fails_config_load(self):
        with pytest.raises(ValidationError):
            OIDCSubConfig.model_validate({"issuer": ISSUER})

    def test_http_issuer_is_rejected(self):
        with pytest.raises(ValidationError, match="https"):
            OIDCSubConfig.model_validate({"issuer": "http://login.example.com", "audience": "a"})

    def test_http_jwks_uri_override_is_rejected(self):
        with pytest.raises(ValidationError, match="https"):
            OIDCSubConfig.model_validate(
                {"issuer": ISSUER, "audience": "a", "jwks_uri_override": "http://x/keys"}
            )

    def test_selecting_the_strategy_without_its_config_raises(self):
        with pytest.raises(ConfigurationError):
            OIDCAuthStrategy.from_auth_config(
                AuthConfig.model_validate({"enabled": True, "strategy": "oidc"})
            )

    def test_registered_and_buildable(self):
        from orb.infrastructure.auth.registry import get_auth_registry

        auth_config = AuthConfig.model_validate(
            {
                "enabled": True,
                "strategy": "oidc",
                "oidc": {"issuer": ISSUER, "audience": "orb"},
            }
        )
        strategy = get_auth_registry().get_strategy("oidc", auth_config)

        assert strategy.get_strategy_name() == "oidc"


def test_cognito_strategy_logs_a_deprecation_warning_pointing_to_oidc():
    from orb.providers.aws.auth.cognito_strategy import CognitoAuthStrategy

    logger = MagicMock()
    auth_config = AuthConfig.model_validate({"enabled": True, "strategy": "cognito"})
    with (
        patch("boto3.client"),
        patch(
            "orb.infrastructure.di.container.get_container", side_effect=Exception("no container")
        ),
        patch("orb.infrastructure.adapters.logging_adapter.LoggingAdapter", return_value=logger),
    ):
        CognitoAuthStrategy.from_auth_config(auth_config)

    messages = [str(c.args[0]) for c in logger.warning.call_args_list]
    assert sum("oidc" in m for m in messages) == 1
