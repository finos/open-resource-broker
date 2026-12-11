"""Bearer token authentication strategy."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

import jwt

from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.adapters.ports.auth import (
    AuthContext,
    AuthPort,
    AuthResult,
    AuthStatus,
)
from orb.infrastructure.auth.claims import extract_authz_claims
from orb.infrastructure.auth.rate_limiter import RateLimiter
from orb.infrastructure.auth.token_fingerprint import fingerprint_token
from orb.infrastructure.logging.logger import get_logger

if TYPE_CHECKING:
    pass


class BearerTokenStrategy(AuthPort):
    """Authentication strategy using Bearer tokens (JWT)."""

    def __init__(
        self,
        secret_key: str,
        algorithm: str = "HS256",
        token_expiry: int = 3600,  # 1 hour
        enabled: bool = True,
        failed_attempts_per_minute: int = 20,
    ) -> None:
        """
        Initialize bearer token strategy.

        Args:
            secret_key: Secret key for JWT signing/verification
            algorithm: JWT algorithm to use
            token_expiry: Token expiry time in seconds
            enabled: Whether this strategy is enabled
            failed_attempts_per_minute: Failed token attempts per client address after
                which further failures are answered without detail (0 disables). A
                valid token is accepted regardless.
        """
        if len(secret_key.encode()) < 32:
            raise ValueError("Bearer token secret_key must be at least 32 bytes for security.")
        self.secret_key = secret_key
        self.algorithm = algorithm
        self.token_expiry = token_expiry
        self.enabled = enabled
        self.logger = get_logger(__name__)
        self._failure_limiter = (
            RateLimiter(max_attempts=failed_attempts_per_minute, window_seconds=60)
            if failed_attempts_per_minute > 0
            else None
        )

    async def authenticate(self, context: AuthContext) -> AuthResult:
        """
        Authenticate request using Bearer token.

        Args:
            context: Authentication context with request headers

        Returns:
            Authentication result
        """
        # Extract Bearer token from Authorization header
        auth_header = context.headers.get("authorization", "")

        if not auth_header.startswith("Bearer "):
            return AuthResult(
                status=AuthStatus.FAILED,
                error_message="Missing or invalid Authorization header",
            )

        token = auth_header[7:].strip()  # Remove "Bearer " prefix and sanitize

        # Reject empty tokens
        if not token:
            return AuthResult(
                status=AuthStatus.INVALID,
                error_message="Empty token",
            )

        # Reject tokens with invalid characters (header injection attempts)
        # JWT tokens should only contain Base64URL characters: A-Za-z0-9_-.
        if not all(c.isalnum() or c in "._-" for c in token):
            return AuthResult(
                status=AuthStatus.INVALID,
                error_message="Invalid token format",
            )

        result = await self.validate_token(token)
        if result.status == AuthStatus.INVALID:
            return self._throttle_failure(result, context.client_ip)
        return result

    def _throttle_failure(self, result: AuthResult, client_ip: str | None) -> AuthResult:
        """Count a rejected token against the caller's address.

        The token has already been validated, so a valid token is never affected.
        Once the address has used up its failures, further rejections are answered
        with a generic throttle message. An expired token carries a valid
        signature and is not a guess, so it is not counted.
        """
        limiter = self._failure_limiter
        if limiter is None or not client_ip:
            return result
        if limiter.is_blocked(client_ip):
            return AuthResult(
                status=AuthStatus.FAILED, error_message="Too many authentication attempts"
            )
        limiter.record_failure(client_ip)
        return result

    async def validate_token(self, token: str) -> AuthResult:
        """
        Validate JWT token.

        Args:
            token: JWT token to validate

        Returns:
            Authentication result with user information
        """
        try:
            # Decode and verify JWT token
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])

            # Check token expiration
            exp = payload.get("exp")
            if exp and time.time() > exp:
                return AuthResult(status=AuthStatus.EXPIRED, error_message="Token has expired")

            # Extract user information from token
            user_id = payload.get("sub")
            user_roles, permissions = extract_authz_claims(payload)

            if not user_id:
                return AuthResult(status=AuthStatus.INVALID, error_message="Token missing user ID")

            self.logger.debug("Auth validated for user: %s", user_id)

            return AuthResult(
                status=AuthStatus.SUCCESS,
                user_id=user_id,
                user_roles=user_roles,
                permissions=permissions,
                # A fingerprint, not the raw JWT — AuthResult is attached
                # wholesale to request.state, so the raw credential must
                # never be retrievable from it.
                token=fingerprint_token(token),
                expires_at=exp,
                metadata={
                    "strategy": "bearer_token",
                    "algorithm": self.algorithm,
                    "issued_at": payload.get("iat"),
                    "issuer": payload.get("iss"),
                },
            )

        except jwt.ExpiredSignatureError:
            return AuthResult(status=AuthStatus.EXPIRED, error_message="Token has expired")
        except jwt.InvalidTokenError as e:
            return AuthResult(status=AuthStatus.INVALID, error_message=f"Invalid token: {e!s}")
        except Exception as e:
            self.logger.error("Auth validation error: %s", e)
            return AuthResult(status=AuthStatus.FAILED, error_message="Token validation failed")

    async def refresh_token(self, refresh_token: str) -> AuthResult:
        """
        Refresh access token using refresh token.

        Args:
            refresh_token: Refresh token

        Returns:
            New authentication result with fresh token
        """
        try:
            # Validate refresh token
            payload = jwt.decode(refresh_token, self.secret_key, algorithms=[self.algorithm])

            # Check if it's actually a refresh token
            token_type = payload.get("type")
            if token_type != "refresh":  # noqa: S105  # token type identifier, not a password
                return AuthResult(status=AuthStatus.INVALID, error_message="Invalid refresh token")

            # Create new access token
            user_id = payload.get("sub")
            user_roles, permissions = extract_authz_claims(payload)

            new_token = self._create_access_token(user_id or "", user_roles, permissions)

            return AuthResult(
                status=AuthStatus.SUCCESS,
                user_id=user_id,
                user_roles=user_roles,
                permissions=permissions,
                # A fingerprint, not the raw JWT — see validate_token().
                token=fingerprint_token(new_token),
                expires_at=int(time.time()) + self.token_expiry,
                metadata={"strategy": "bearer_token", "refreshed": True},
            )

        except jwt.InvalidTokenError as e:
            return AuthResult(
                status=AuthStatus.INVALID,
                error_message=f"Invalid refresh token: {e!s}",
            )
        except Exception as e:
            self.logger.error("Auth refresh error: %s", e)
            return AuthResult(status=AuthStatus.FAILED, error_message="Token refresh failed")

    async def revoke_token(self, token: str) -> bool:
        """
        Revoke token (add to denylist).

        Note: This is a simplified implementation. In production,
        you would maintain a token denylist in a database or cache.

        Args:
            token: Token to revoke

        Returns:
            True if token was revoked
        """
        raise NotImplementedError(
            "Token revocation not supported by BearerTokenStrategy. "
            "Use EnhancedBearerTokenStrategy for revocation support."
        )

    @classmethod
    def from_auth_config(cls, auth_config: Any) -> BearerTokenStrategy:
        """
        Build strategy instance from AuthConfig.

        Extracts and validates the bearer_token sub-config, then constructs
        a ``BearerTokenStrategy``.

        Args:
            auth_config: AuthConfig instance with typed bearer_token sub-config

        Returns:
            Configured BearerTokenStrategy

        Raises:
            ConfigurationError: If required fields are missing or invalid
        """
        bearer_cfg = getattr(auth_config, "bearer_token", None)
        if bearer_cfg is None:
            raise ConfigurationError(
                "Bearer token authentication requires auth.bearer_token configuration. "
                "Set auth.bearer_token.secret_key in your server config."
            )
        raw_secret = getattr(bearer_cfg, "secret_key", None)
        if raw_secret is None:
            raise ConfigurationError(
                "Bearer token authentication requires a secret_key in auth.bearer_token config."
            )
        # SecretStr — call .get_secret_value() to obtain the plain string for JWT ops.
        secret_key: str = (
            raw_secret.get_secret_value()
            if hasattr(raw_secret, "get_secret_value")
            else str(raw_secret)
        )
        if not secret_key:
            raise ConfigurationError(
                "Bearer token authentication requires a secret_key in auth.bearer_token config."
            )
        if len(secret_key.encode()) < 32:
            raise ConfigurationError(
                "Bearer token secret_key must be at least 32 bytes for security."
            )
        failed_limit = getattr(bearer_cfg, "failed_attempts_per_minute", 20)
        return cls(
            secret_key=secret_key,
            algorithm=getattr(bearer_cfg, "algorithm", "HS256"),
            token_expiry=getattr(bearer_cfg, "token_expiry", 3600),
            enabled=True,
            failed_attempts_per_minute=failed_limit if isinstance(failed_limit, int) else 20,
        )

    def get_strategy_name(self) -> str:
        """
        Get strategy name.

        Returns:
            Strategy name
        """
        return "bearer_token"

    def is_enabled(self) -> bool:
        """
        Check if strategy is enabled.

        Returns:
            Whether strategy is enabled
        """
        return self.enabled

    def _create_access_token(self, user_id: str, roles: list[str], permissions: list[str]) -> str:
        """
        Create a new access token.

        Args:
            user_id: User identifier
            roles: User roles
            permissions: User permissions

        Returns:
            JWT access token
        """
        now = int(time.time())
        payload = {
            "sub": user_id,
            "roles": roles,
            "permissions": permissions,
            "type": "access",
            "iat": now,
            "exp": now + self.token_expiry,
            "iss": "open-resource-broker",
        }

        return jwt.encode(payload, self.secret_key, algorithm=self.algorithm)

    def create_refresh_token(self, user_id: str, roles: list[str], permissions: list[str]) -> str:
        """
        Create a refresh token.

        Args:
            user_id: User identifier
            roles: User roles
            permissions: User permissions

        Returns:
            JWT refresh token
        """
        now = int(time.time())
        payload = {
            "sub": user_id,
            "roles": roles,
            "permissions": permissions,
            "type": "refresh",
            "iat": now,
            "exp": now + (self.token_expiry * 24),  # Refresh tokens last 24x longer
            "iss": "open-resource-broker",
        }

        return jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
