"""Enhanced bearer token authentication strategy with denylist and rate limiting."""

from __future__ import annotations

import asyncio
import base64
import json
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
from orb.infrastructure.auth.token_denylist import TokenDenylistPort, resolve_denylist
from orb.infrastructure.auth.token_fingerprint import fingerprint_token
from orb.infrastructure.logging.logger import AuthAuditLogger, get_logger

if TYPE_CHECKING:
    pass


_MAX_TRACKED_ROTATIONS = 1024


def _number(config: Any, name: str, default: Any) -> Any:
    """Read a numeric option from *config*, ignoring values of another type."""
    value = getattr(config, name, default)
    return value if isinstance(value, (int, float)) else default


class EnhancedBearerTokenStrategy(AuthPort):
    """Enhanced authentication strategy with JWT denylist and rate limiting."""

    def __init__(
        self,
        secret_key: str,
        denylist: TokenDenylistPort,
        algorithm: str = "HS256",
        token_expiry: int = 3600,
        enabled: bool = True,
        rate_limit_enabled: bool = True,
        max_attempts: int = 10,
        rate_window: int = 60,
        rotation_window_fraction: float = 0.0,
        max_session_seconds: int | None = None,
        rotation_grace: float = 10.0,
    ) -> None:
        """
        Initialize enhanced bearer token strategy.

        Args:
            secret_key: Secret key for JWT signing/verification
            denylist: Token denylist implementation
            algorithm: JWT algorithm to use
            token_expiry: Token expiry time in seconds
            enabled: Whether this strategy is enabled
            rate_limit_enabled: Whether rate limiting is enabled
            max_attempts: Maximum validation attempts per window
            rate_window: Rate limit window in seconds
            rotation_window_fraction: Hand out a replacement token once less than this
                fraction of a token's lifetime remains (0 disables rotation)
            max_session_seconds: Stop rotating this long after the original login
                (default: 8 times ``token_expiry``)
            rotation_grace: Seconds the old token keeps working after it was rotated, so
                requests already in flight are not rejected
        """
        self.secret_key = secret_key
        self.denylist = denylist
        self.algorithm = algorithm
        self.token_expiry = token_expiry
        self.enabled = enabled
        self.rate_limit_enabled = rate_limit_enabled
        self.rate_limiter = RateLimiter(max_attempts, rate_window)
        self.logger = get_logger(__name__)
        self.audit_logger = AuthAuditLogger()
        self.rotation_window_fraction = rotation_window_fraction
        self.max_session_seconds = max_session_seconds or 8 * token_expiry
        self._rotation_grace = rotation_grace
        # fingerprint of a rotated token -> (replacement, time of rotation). Per process.
        self._rotated: dict[str, tuple[str, float]] = {}
        self._rotation_locks: dict[str, asyncio.Lock] = {}

        # Validate secret key strength (minimum 256 bits = 32 bytes)
        if len(secret_key.encode()) < 32:
            raise ConfigurationError(
                "Bearer token secret_key must be at least 32 bytes for security."
            )

    async def authenticate(self, context: AuthContext) -> AuthResult:
        """
        Authenticate request using Bearer token.

        Args:
            context: Authentication context with request headers

        Returns:
            Authentication result
        """
        # Rate limiting by IP
        if self.rate_limit_enabled and context.client_ip:
            if self.rate_limiter.is_rate_limited(context.client_ip):
                self.logger.warning("Rate limit exceeded for IP: %s", context.client_ip)
                return AuthResult(
                    status=AuthStatus.FAILED,
                    error_message="Too many authentication attempts",
                )

        # Extract Bearer token from Authorization header
        auth_header = context.headers.get("authorization", "")

        if not auth_header.startswith("Bearer "):
            return AuthResult(
                status=AuthStatus.FAILED,
                error_message="Missing or invalid Authorization header",
            )

        token = auth_header[7:].strip()

        # Reject empty tokens
        if not token:
            return AuthResult(
                status=AuthStatus.INVALID,
                error_message="Empty token",
            )

        # Reject tokens with invalid characters (header injection attempts)
        if not all(c.isalnum() or c in "._-" for c in token):
            return AuthResult(
                status=AuthStatus.INVALID,
                error_message="Invalid token format",
            )

        return await self.validate_token(token)

    async def validate_token(self, token: str) -> AuthResult:
        """
        Validate JWT token with denylist check.

        Args:
            token: JWT token to validate

        Returns:
            Authentication result with user information
        """
        try:
            fingerprint = fingerprint_token(token)
            # Check denylist first (fail fast). A token that was just rotated stays
            # usable for the grace period so requests already in flight succeed.
            if not self._in_rotation_grace(fingerprint) and await self.denylist.is_denylisted(
                token
            ):
                self.logger.warning("Attempted use of revoked JWT")
                return AuthResult(
                    status=AuthStatus.INVALID,
                    error_message="Token has been revoked",
                )

            # Decode and verify JWT token
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.algorithm],
                options={
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_iat": True,
                    "require": ["exp", "iat", "sub"],
                },
            )

            # Extract user information from token
            user_id = payload.get("sub")
            user_roles, permissions = extract_authz_claims(payload)
            exp = payload.get("exp")

            if not user_id:
                return AuthResult(status=AuthStatus.INVALID, error_message="Token missing user ID")

            self.logger.debug("Auth validated for user: %s", user_id)

            replacement = await self._rotate_if_due(token, fingerprint, payload)

            return AuthResult(
                status=AuthStatus.SUCCESS,
                user_id=user_id,
                user_roles=user_roles,
                permissions=permissions,
                # A fingerprint, not the raw JWT — AuthResult is attached
                # wholesale to request.state, so the raw credential must
                # never be retrievable from it. Denylisting still operates
                # on the raw token passed to revoke_token() separately.
                token=fingerprint,
                expires_at=exp,
                replacement_token=replacement,
                metadata={
                    "strategy": "enhanced_bearer_token",
                    "algorithm": self.algorithm,
                    "issued_at": payload.get("iat"),
                    "issuer": payload.get("iss"),
                },
            )

        except jwt.ExpiredSignatureError:
            return AuthResult(status=AuthStatus.EXPIRED, error_message="Token has expired")
        except jwt.InvalidTokenError as e:
            self.logger.warning("JWT validation failed: %s", str(e))
            return AuthResult(status=AuthStatus.INVALID, error_message="Invalid token")
        except Exception as e:
            self.logger.error("Auth validation error: %s", e)
            return AuthResult(status=AuthStatus.FAILED, error_message="Token validation failed")

    def _in_rotation_grace(self, fingerprint: str) -> bool:
        entry = self._rotated.get(fingerprint)
        return entry is not None and time.time() - entry[1] <= self._rotation_grace

    async def _rotate_if_due(
        self, token: str, fingerprint: str, payload: dict[str, Any]
    ) -> str | None:
        """Return a replacement for *token* when it is in its rotation window.

        The first caller mints the replacement and denylists the old token; callers
        that present the same token within the grace period get the same replacement.
        Refresh tokens are never rotated, and nothing is rotated once the session is
        older than ``max_session_seconds``, so a stolen token cannot be chained forever.
        """
        if self.rotation_window_fraction <= 0 or payload.get("type") == "refresh":
            return None
        iat, exp = payload.get("iat"), payload.get("exp")
        now = time.time()
        if not isinstance(iat, (int, float)) or not isinstance(exp, (int, float)):
            return None
        if exp - now > self.rotation_window_fraction * (exp - iat):
            return None

        lock = self._rotation_locks.setdefault(fingerprint, asyncio.Lock())
        async with lock:
            entry = self._rotated.get(fingerprint)
            if entry is not None:
                return entry[0] if self._in_rotation_grace(fingerprint) else None
            auth_time = payload.get("auth_time", iat)
            if (
                not isinstance(auth_time, (int, float))
                or now - auth_time > self.max_session_seconds
            ):
                return None
            roles, permissions = extract_authz_claims(payload)
            if not await self.denylist.add_token(token, int(exp)):
                return None
            replacement = self._create_access_token(
                str(payload["sub"]), roles, permissions, auth_time=int(auth_time)
            )
            self._rotated[fingerprint] = (replacement, now)
            self._prune_rotations(now)
            return replacement

    def _prune_rotations(self, now: float) -> None:
        """Forget rotations older than the grace period and bound both tables."""
        expired = [k for k, (_, at) in self._rotated.items() if now - at > self._rotation_grace]
        for key in expired:
            del self._rotated[key]
        while len(self._rotated) > _MAX_TRACKED_ROTATIONS:
            del self._rotated[next(iter(self._rotated))]
        if len(self._rotation_locks) > _MAX_TRACKED_ROTATIONS:
            for key in [k for k, lk in self._rotation_locks.items() if not lk.locked()]:
                if key not in self._rotated:
                    del self._rotation_locks[key]

    async def refresh_token(self, refresh_token: str) -> AuthResult:
        """
        Refresh access token using refresh token.

        Args:
            refresh_token: Refresh token

        Returns:
            New authentication result with fresh token
        """
        try:
            # Check denylist
            if await self.denylist.is_denylisted(refresh_token):
                return AuthResult(
                    status=AuthStatus.INVALID,
                    error_message="Refresh token has been revoked",
                )

            # Validate refresh token
            payload = jwt.decode(
                refresh_token,
                self.secret_key,
                algorithms=[self.algorithm],
                options={"verify_signature": True, "verify_exp": True},
            )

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
                metadata={"strategy": "enhanced_bearer_token", "refreshed": True},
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
        Revoke token by adding to denylist.

        Args:
            token: Token to revoke

        Returns:
            True if token was revoked
        """
        try:
            # Extract expiration from JWT payload without verification
            # (token is being revoked, we only need exp for denylist TTL)
            revoked_user_id: str | None = None
            try:
                payload_part = token.split(".")[1]
                # Add padding if needed
                padding = 4 - len(payload_part) % 4
                if padding != 4:
                    payload_part += "=" * padding
                decoded = json.loads(base64.urlsafe_b64decode(payload_part))
                expires_at = decoded.get("exp")
                revoked_user_id = decoded.get("sub")
            except Exception:
                expires_at = None

            # Add to denylist
            success = await self.denylist.add_token(token, expires_at)

            if success:
                self.logger.info("JWT revoked and added to denylist")
                self.audit_logger.log_token_revoked(
                    user_id=revoked_user_id,
                    auth_strategy=self.get_strategy_name(),
                )
            else:
                self.logger.error("Failed to add JWT to denylist")

            return success

        except Exception as e:
            self.logger.error("Auth revocation error: %s", e)
            return False

    @classmethod
    def from_auth_config(cls, auth_config: Any) -> EnhancedBearerTokenStrategy:
        """
        Build strategy instance from AuthConfig.

        Extracts the bearer_token sub-config and uses the shared token denylist.

        Args:
            auth_config: AuthConfig instance with typed bearer_token sub-config

        Returns:
            Configured EnhancedBearerTokenStrategy

        Raises:
            ConfigurationError: If required fields are missing or invalid
        """
        bearer_cfg = getattr(auth_config, "bearer_token", None)
        if bearer_cfg is None:
            raise ConfigurationError(
                "Enhanced bearer token authentication requires auth.bearer_token configuration."
            )
        raw_secret = getattr(bearer_cfg, "secret_key", None)
        if raw_secret is None:
            raise ConfigurationError(
                "Enhanced bearer token authentication requires a secret_key in auth.bearer_token config."
            )
        # SecretStr — call .get_secret_value() to obtain the plain string for JWT ops.
        secret_key: str = (
            raw_secret.get_secret_value()
            if hasattr(raw_secret, "get_secret_value")
            else str(raw_secret)
        )
        if not secret_key:
            raise ConfigurationError(
                "Enhanced bearer token authentication requires a secret_key in auth.bearer_token config."
            )
        return cls(
            secret_key=secret_key,
            denylist=resolve_denylist(),
            algorithm=getattr(bearer_cfg, "algorithm", "HS256"),
            token_expiry=getattr(bearer_cfg, "token_expiry", 3600),
            enabled=True,
            rotation_window_fraction=_number(bearer_cfg, "rotation_window_fraction", 0.0),
            max_session_seconds=_number(bearer_cfg, "max_session_seconds", None),
        )

    def get_strategy_name(self) -> str:
        """Get strategy name."""
        return "enhanced_bearer_token"

    def is_enabled(self) -> bool:
        """Check if strategy is enabled."""
        return self.enabled

    def _create_access_token(
        self,
        user_id: str,
        roles: list[str],
        permissions: list[str],
        auth_time: int | None = None,
    ) -> str:
        """
        Create a new access token.

        Args:
            user_id: User identifier
            roles: User roles
            permissions: User permissions
            auth_time: When the original login happened; carried unchanged into
                replacement tokens so rotation cannot extend a session forever

        Returns:
            JWT access token
        """
        now = int(time.time())
        payload = {
            "sub": user_id,
            "roles": roles,
            "permissions": permissions,
            "type": "access",
            "auth_time": auth_time if auth_time is not None else now,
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
            "exp": now + (self.token_expiry * 24),
            "iss": "open-resource-broker",
        }

        return jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
