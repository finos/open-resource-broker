"""Shared verification path for strategies that validate JWTs against a JWKS."""

from __future__ import annotations

from abc import abstractmethod
from typing import Any, Optional

import jwt

from orb.infrastructure.adapters.ports.auth import (
    AuthContext,
    AuthPort,
    AuthResult,
    AuthStatus,
)
from orb.infrastructure.auth.claims import extract_authz_claims
from orb.infrastructure.auth.jwks import SHARED_JWKS_CACHE, JWKSCache, JWKSFetchError
from orb.infrastructure.auth.token_denylist import InMemoryTokenDenylist, TokenDenylistPort
from orb.infrastructure.auth.token_fingerprint import fingerprint_token
from orb.infrastructure.logging.logger import get_logger

_MAX_TOKEN_LENGTH = 8192
_JWKS_TTL_SECONDS = 3600


class JWKSJWTStrategy(AuthPort):
    """Verify a bearer JWT with a key published by an issuer.

    The signature algorithm comes from the published key (see ``JWKSCache.get_key``),
    never from the token header, and exactly that algorithm is passed to the
    decoder.  ``iss`` and ``aud`` are always enforced.  A token whose ``jti`` was
    revoked is rejected; ``jti`` itself is never consumed, so reuse is allowed.
    """

    name: str = ""
    _required_claims: tuple[str, ...] = ("exp", "iat", "sub", "aud", "iss")

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        denylist: TokenDenylistPort,
        roles_claim: str = "roles",
        logger: Any = None,
    ) -> None:
        """Set the issuer, audience, roles claim, denylist and logger; warn on an in-memory denylist."""
        self.issuer = issuer
        self.audience = audience
        self.roles_claim = roles_claim
        self._denylist = denylist
        self._logger = logger or get_logger(type(self).__module__)
        self._jwks = JWKSCache(SHARED_JWKS_CACHE, _JWKS_TTL_SECONDS, logger=self._logger)
        if isinstance(denylist, InMemoryTokenDenylist):
            self._logger.warning(
                "%s revocation uses an in-memory denylist: a revoked token is accepted again "
                "after a restart and is not shared between worker processes. Use a shared "
                "denylist when running more than one process.",
                self.name,
            )

    @abstractmethod
    async def _jwks_url(self) -> str:
        """Return the https URL of the issuer's key set."""

    async def authenticate(self, context: AuthContext) -> AuthResult:
        header = context.headers.get("authorization", "")
        if not header.startswith("Bearer "):
            return AuthResult(
                status=AuthStatus.FAILED,
                error_message="Missing or invalid Authorization header",
            )
        return await self.validate_token(header[7:].strip())

    async def _verify(self, token: str) -> dict[str, Any]:
        """Return the verified claims of *token*.

        Raises:
            jwt.InvalidTokenError: The token or its signing key is not acceptable.
            JWKSFetchError: The key set could not be obtained.
        """
        if not token or len(token) > _MAX_TOKEN_LENGTH:
            raise jwt.InvalidTokenError("Invalid token format")
        kid = jwt.get_unverified_header(token).get("kid")
        if not isinstance(kid, str) or not kid:
            raise jwt.InvalidTokenError("Token missing key ID")
        found = await self._jwks.get_key(await self._jwks_url(), kid)
        if found is None:
            raise jwt.InvalidTokenError("Unable to verify token signature")
        key, algorithm = found
        payload = jwt.decode(
            token,
            key,
            algorithms=[algorithm],
            audience=self.audience,
            issuer=self.issuer,
            options={"require": list(self._required_claims)},
        )
        jti = payload.get("jti")
        if jti is not None and await self._denylist.is_denylisted(self._jti_key(payload)):
            raise jwt.InvalidTokenError("Token has been revoked")
        return payload

    def _jti_key(self, payload: dict[str, Any]) -> str:
        return f"jti:{payload['iss']}:{payload['jti']}"

    async def validate_token(self, token: str) -> AuthResult:
        try:
            payload = await self._verify(token)
        except jwt.ExpiredSignatureError:
            return AuthResult(status=AuthStatus.EXPIRED, error_message="Token has expired")
        except jwt.InvalidTokenError as exc:
            return AuthResult(status=AuthStatus.INVALID, error_message=f"Invalid token: {exc!s}")
        except JWKSFetchError:
            return AuthResult(status=AuthStatus.FAILED, error_message="Token validation failed")
        except Exception as exc:
            self._logger.error("%s token validation error: %s", self.name, type(exc).__name__)
            return AuthResult(status=AuthStatus.FAILED, error_message="Token validation failed")

        roles, permissions = extract_authz_claims(
            {**payload, "roles": payload.get(self.roles_claim)}
        )
        return AuthResult(
            status=AuthStatus.SUCCESS,
            user_id=str(payload["sub"]),
            user_roles=roles,
            permissions=permissions,
            token=fingerprint_token(token),
            expires_at=payload.get("exp"),
            metadata={
                "strategy": self.name,
                "issuer": payload.get("iss"),
                "issued_at": payload.get("iat"),
            },
        )

    async def refresh_token(self, refresh_token: str) -> AuthResult:
        return AuthResult(
            status=AuthStatus.FAILED,
            error_message=f"{self.name} tokens are issued by the identity provider",
        )

    async def revoke_token(self, token: str) -> bool:
        """Deny the token's ``jti`` until it expires; only a verified token can be revoked."""
        try:
            payload = await self._verify(token)
            jti = payload.get("jti")
            if jti is None:
                return False
            expires_at: Optional[int] = payload.get("exp")
            return await self._denylist.add_token(self._jti_key(payload), expires_at)
        except Exception:
            return False

    def get_strategy_name(self) -> str:
        """Return the configured strategy name."""
        return self.name

    def is_enabled(self) -> bool:
        """Always True: the strategy exists only when configured."""
        return True
