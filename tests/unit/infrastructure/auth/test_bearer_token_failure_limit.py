"""Failed-attempt limiter on the base bearer_token strategy."""

from __future__ import annotations

import logging
import time
from unittest.mock import patch

import jwt
import pytest

from orb.api.server import create_fastapi_app
from orb.config.schemas.server_schema import ServerConfig
from orb.infrastructure.adapters.ports.auth import AuthContext, AuthStatus
from orb.infrastructure.auth.rate_limiter import RateLimiter
from orb.infrastructure.auth.strategy import bearer_token_strategy_enhanced
from orb.infrastructure.auth.strategy.bearer_token_strategy import BearerTokenStrategy

pytestmark = [pytest.mark.unit]

SECRET = "k" * 40


def _valid_token() -> str:
    now = int(time.time())
    return jwt.encode(
        {"sub": "alice", "roles": ["viewer"], "iat": now, "exp": now + 600}, SECRET, "HS256"
    )


def _context(token: str, ip: str = "198.51.100.7") -> AuthContext:
    return AuthContext(
        method="GET",
        path="/x",
        headers={"authorization": f"Bearer {token}"},
        query_params={},
        client_ip=ip,
    )


def _strategy(limit: int = 20) -> BearerTokenStrategy:
    return BearerTokenStrategy(secret_key=SECRET, failed_attempts_per_minute=limit)


@pytest.mark.asyncio
class TestFailureLimit:
    async def test_valid_token_is_accepted_after_twenty_bad_ones_from_the_same_ip(self):
        strategy = _strategy()
        for _ in range(20):
            bad = await strategy.authenticate(_context("bad.token.value"))
            assert bad.status == AuthStatus.INVALID

        result = await strategy.authenticate(_context(_valid_token()))

        assert result.status == AuthStatus.SUCCESS

    async def test_twenty_first_bad_token_gets_the_throttle_message(self):
        strategy = _strategy()
        for _ in range(20):
            await strategy.authenticate(_context("bad.token.value"))

        result = await strategy.authenticate(_context("bad.token.value"))

        assert result.status == AuthStatus.FAILED
        assert result.error_message == "Too many authentication attempts"

    async def test_valid_tokens_are_never_limited(self):
        strategy = _strategy(limit=1)
        results = [await strategy.authenticate(_context(_valid_token())) for _ in range(50)]

        assert all(r.status == AuthStatus.SUCCESS for r in results)

    async def test_zero_disables_the_limiter(self):
        strategy = _strategy(limit=0)
        for _ in range(50):
            result = await strategy.authenticate(_context("bad.token.value"))

        assert result.status == AuthStatus.INVALID

    async def test_other_client_addresses_are_unaffected(self):
        strategy = _strategy()
        for _ in range(21):
            await strategy.authenticate(_context("bad.token.value", ip="198.51.100.7"))

        result = await strategy.authenticate(_context("bad.token.value", ip="198.51.100.8"))

        assert result.status == AuthStatus.INVALID

    async def test_requests_without_a_token_do_not_count(self):
        strategy = _strategy(limit=2)
        empty = AuthContext(
            method="GET", path="/x", headers={}, query_params={}, client_ip="198.51.100.7"
        )
        for _ in range(10):
            await strategy.authenticate(empty)

        result = await strategy.authenticate(_context("bad.token.value"))

        assert result.status == AuthStatus.INVALID

    async def test_limit_is_configurable_through_the_sub_config(self):
        from orb.config.schemas.server_schema import AuthConfig

        auth_config = AuthConfig.model_validate(
            {
                "enabled": True,
                "strategy": "bearer_token",
                "bearer_token": {"secret_key": SECRET, "failed_attempts_per_minute": 3},
            }
        )
        strategy = BearerTokenStrategy.from_auth_config(auth_config)
        for _ in range(3):
            await strategy.authenticate(_context("bad.token.value"))

        result = await strategy.authenticate(_context("bad.token.value"))

        assert result.error_message == "Too many authentication attempts"


class TestRateLimiter:
    def test_old_import_path_still_works(self):
        assert bearer_token_strategy_enhanced.RateLimiter is RateLimiter

    def test_failure_counters_expire_with_the_window(self):
        limiter = RateLimiter(max_attempts=2, window_seconds=60)
        limiter.record_failure("ip")
        limiter.record_failure("ip")
        assert limiter.is_blocked("ip") is True

        with patch("orb.infrastructure.auth.rate_limiter.time.time", return_value=time.time() + 61):
            assert limiter.is_blocked("ip") is False

    def test_is_blocked_does_not_record_an_attempt(self):
        limiter = RateLimiter(max_attempts=1, window_seconds=60)

        assert limiter.is_blocked("ip") is False
        assert limiter.is_blocked("ip") is False

    def test_failure_counters_do_not_mix_with_attempt_counters(self):
        limiter = RateLimiter(max_attempts=1, window_seconds=60)
        limiter.is_rate_limited("ip")

        assert limiter.is_blocked("ip") is False


def _messages(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "orb.api.server"]


def _build(**server: object) -> None:
    create_fastapi_app(ServerConfig.model_validate({"enabled": True, **server}))


class TestSharedAddressWarning:
    def _bearer(self) -> dict:
        return {
            "auth": {
                "enabled": True,
                "strategy": "bearer_token",
                "bearer_token": {"secret_key": SECRET},
            }
        }

    def test_warns_behind_a_non_loopback_host_without_trusted_proxies(self, caplog):
        with caplog.at_level(logging.WARNING, logger="orb.api.server"):
            _build(host="0.0.0.0", **self._bearer())  # noqa: S104

        assert any("trusted_proxies" in m and "bearer_token" in m for m in _messages(caplog))

    def test_quiet_with_trusted_proxies_configured(self, caplog):
        with caplog.at_level(logging.WARNING, logger="orb.api.server"):
            _build(host="0.0.0.0", trusted_proxies=["10.0.0.1"], **self._bearer())  # noqa: S104

        assert not any("share one" in m for m in _messages(caplog))

    def test_quiet_on_loopback(self, caplog):
        with caplog.at_level(logging.WARNING, logger="orb.api.server"):
            _build(host="127.0.0.1", **self._bearer())

        assert not any("share one" in m for m in _messages(caplog))

    def test_quiet_when_auth_is_off(self, caplog):
        with caplog.at_level(logging.WARNING, logger="orb.api.server"):
            _build(host="127.0.0.1", auth={"enabled": False, "strategy": "none"})

        assert not any("share one" in m for m in _messages(caplog))
