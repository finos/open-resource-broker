"""Combine the login session with the configured authentication strategy."""

from __future__ import annotations

from typing import Any

from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.adapters.ports.auth import AuthContext, AuthPort, AuthResult
from orb.infrastructure.auth.strategy.no_auth_strategy import NoAuthStrategy
from orb.infrastructure.auth.strategy.session_strategy import SessionAuthStrategy


class CompositeAuth(AuthPort):
    """Try the login session first, then the configured strategy.

    The configured strategy must be a real one: wrapping the pass-through
    ``NoAuthStrategy`` would let every request without a session in.
    """

    def __init__(self, session: SessionAuthStrategy, inner: AuthPort) -> None:
        """Pair the session strategy with the *inner* strategy; ``none`` as inner is refused."""
        if isinstance(inner, NoAuthStrategy):
            raise ConfigurationError(
                "Local login needs a real authentication strategy next to it; "
                "'none' would admit every request without a session."
            )
        self.session = session
        self._inner = inner

    async def authenticate(self, context: AuthContext) -> AuthResult:
        result = await self.session.try_authenticate(context)
        if result is not None:
            return result
        return await self._inner.authenticate(context)

    async def validate_token(self, token: str) -> AuthResult:
        return await self._inner.validate_token(token)

    async def refresh_token(self, refresh_token: str) -> AuthResult:
        return await self._inner.refresh_token(refresh_token)

    async def revoke_token(self, token: str) -> bool:
        return await self._inner.revoke_token(token)

    def get_strategy_name(self) -> str:
        """Return the inner strategy name."""
        return self._inner.get_strategy_name()

    def is_enabled(self) -> bool:
        """Return whether the inner strategy is enabled."""
        return self._inner.is_enabled()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)
