"""Unit tests for the API key strategy."""

from __future__ import annotations

import hashlib
import logging
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from orb.config.schemas.server_schema import ApiKeySubConfig, AuthConfig
from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.adapters.ports.auth import AuthContext, AuthStatus
from orb.infrastructure.auth.strategy import api_key_strategy
from orb.infrastructure.auth.strategy.api_key_strategy import ApiKeyAuthStrategy

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]

KEY_A = "key-a-" + "x" * 40
KEY_B = "key-b-" + "y" * 40


def _digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _config(*entries) -> ApiKeySubConfig:
    return ApiKeySubConfig.model_validate({"keys": list(entries)})


def _strategy() -> ApiKeyAuthStrategy:
    return ApiKeyAuthStrategy(
        _config(
            {"id": "ci", "sha256": _digest(KEY_A), "roles": ["operator"]},
            {"id": "ro", "sha256": _digest(KEY_B)},
        ).keys
    )


def _context(key=None) -> AuthContext:
    headers = {} if key is None else {"x-api-key": key}
    return AuthContext(method="GET", path="/x", headers=headers, query_params={})


async def test_valid_key_authenticates_with_its_id_and_roles():
    result = await _strategy().authenticate(_context(KEY_A))

    assert result.status == AuthStatus.SUCCESS
    assert result.user_id == "apikey:ci"
    assert result.user_roles == ["operator"]


async def test_default_role_is_viewer():
    result = await _strategy().authenticate(_context(KEY_B))

    assert result.user_roles == ["viewer"]


@pytest.mark.parametrize("key", [None, "", "wrong", "x" * 300])
async def test_unknown_missing_or_oversize_key_is_rejected(key):
    result = await _strategy().authenticate(_context(key))

    assert result.status in (AuthStatus.FAILED, AuthStatus.INVALID)


async def test_every_stored_hash_is_compared_without_early_exit():
    with patch.object(
        api_key_strategy.hmac, "compare_digest", wraps=api_key_strategy.hmac.compare_digest
    ) as compare:
        await _strategy().authenticate(_context(KEY_A))

    assert compare.call_count == 2


async def test_key_never_appears_in_logs_or_result(caplog):
    caplog.set_level(logging.DEBUG)
    strategy = _strategy()

    ok = await strategy.authenticate(_context(KEY_A))
    bad = await strategy.authenticate(_context(KEY_A + "-wrong"))

    assert KEY_A not in caplog.text
    assert KEY_A not in repr(ok) and KEY_A not in repr(bad)


async def test_tokens_cannot_be_refreshed_or_revoked():
    strategy = _strategy()

    assert (await strategy.refresh_token("x")).status == AuthStatus.FAILED
    assert await strategy.revoke_token("x") is False


class TestConfig:
    def test_plaintext_key_in_sha256_is_rejected_and_not_echoed(self):
        with pytest.raises(ValidationError) as excinfo:
            _config({"id": "ci", "sha256": KEY_A})

        assert KEY_A not in str(excinfo.value)

    def test_duplicate_ids_are_rejected(self):
        with pytest.raises(ValidationError, match="duplicate"):
            _config(
                {"id": "ci", "sha256": _digest(KEY_A)},
                {"id": "ci", "sha256": _digest(KEY_B)},
            )

    def test_at_least_one_key_is_required_unless_local_login_is_enabled(self):
        def auth(**extra):
            return AuthConfig.model_validate(
                {"enabled": True, "strategy": "api_key", "api_key": {"keys": []}, **extra}
            )

        with pytest.raises(ValidationError, match="at least one"):
            auth()
        assert auth(local_login={"enabled": True}).api_key.keys == []  # type: ignore[union-attr]

    def test_selecting_the_strategy_without_its_config_raises(self):
        with pytest.raises(ConfigurationError):
            ApiKeyAuthStrategy.from_auth_config(
                AuthConfig.model_validate({"enabled": True, "strategy": "api_key"})
            )

    def test_registered_and_buildable(self):
        from orb.infrastructure.auth.registry import get_auth_registry

        auth_config = AuthConfig.model_validate(
            {
                "enabled": True,
                "strategy": "api_key",
                "api_key": {"keys": [{"id": "ci", "sha256": _digest(KEY_A)}]},
            }
        )

        assert get_auth_registry().get_strategy("api_key", auth_config).get_strategy_name() == (
            "api_key"
        )
