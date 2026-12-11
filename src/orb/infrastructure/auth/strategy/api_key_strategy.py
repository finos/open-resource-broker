"""API key authentication strategy."""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.adapters.ports.auth import (
    AuthContext,
    AuthPort,
    AuthResult,
    AuthStatus,
)

_MAX_KEY_LENGTH = 256
_HEADER = "x-api-key"


class ApiKeyAuthStrategy(AuthPort):
    """Authenticate callers by an ``X-API-Key`` header checked against stored digests.

    Only SHA-256 digests are configured.  The presented key is hashed and compared
    with every stored digest in constant time and without an early exit, so
    response timing does not reveal which entry matched.  Logs and audit records
    carry the key id, never the key.
    """

    def __init__(self, keys: list[Any]) -> None:
        self._entries = [(entry.id, entry.sha256, list(entry.roles)) for entry in keys]

    async def authenticate(self, context: AuthContext) -> AuthResult:
        key = context.headers.get(_HEADER, "")
        if not key:
            return AuthResult(status=AuthStatus.FAILED, error_message="Missing API key")
        return await self.validate_token(key)

    async def validate_token(self, token: str) -> AuthResult:
        """Validate an API key presented as *token*."""
        if len(token) > _MAX_KEY_LENGTH:
            return AuthResult(status=AuthStatus.INVALID, error_message="Invalid API key")
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        matched: tuple[str, list[str]] | None = None
        for key_id, stored, roles in self._entries:
            if hmac.compare_digest(digest, stored) and matched is None:
                matched = (key_id, roles)
        if matched is None:
            return AuthResult(status=AuthStatus.INVALID, error_message="Invalid API key")
        key_id, roles = matched
        return AuthResult(
            status=AuthStatus.SUCCESS,
            user_id=f"apikey:{key_id}",
            user_roles=roles,
            metadata={"strategy": "api_key", "key_id": key_id},
        )

    async def refresh_token(self, refresh_token: str) -> AuthResult:
        return AuthResult(status=AuthStatus.FAILED, error_message="API keys cannot be refreshed")

    async def revoke_token(self, token: str) -> bool:
        """API keys are revoked by removing them from the configuration."""
        return False

    @classmethod
    def from_auth_config(cls, auth_config: Any) -> ApiKeyAuthStrategy:
        """Build the strategy from ``auth.api_key``."""
        cfg = getattr(auth_config, "api_key", None)
        if cfg is None:
            raise ConfigurationError("api_key authentication requires auth.api_key configuration.")
        return cls(cfg.keys)

    def get_strategy_name(self) -> str:
        """Return ``api_key``."""
        return "api_key"

    def is_enabled(self) -> bool:
        """Always True: the strategy exists only when configured."""
        return True
