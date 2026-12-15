"""Login sessions for the local admin account."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import uuid
from typing import Any, Optional

import jwt

from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.adapters.ports.auth import AuthContext, AuthResult, AuthStatus
from orb.infrastructure.auth.admin_credential import credential_path, load_credential
from orb.infrastructure.auth.token_denylist import TokenDenylistPort
from orb.infrastructure.auth.token_fingerprint import fingerprint_token
from orb.infrastructure.logging.logger import get_logger

SESSION_AUDIENCE = "orb-session"
SESSION_ISSUER = "orb"
SESSION_USER = "admin"
CSRF_HEADER = "x-csrf-token"

_ALGORITHM = "HS256"
_REQUIRED_CLAIMS = ["exp", "iat", "sub", "aud", "iss", "jti"]
_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_MAX_TOKEN_LENGTH = 4096


def denylist_key(jti: str) -> str:
    """Return the denylist entry for a session id.

    The ``session:`` prefix keeps these entries apart from the ``jti:<issuer>:<id>``
    entries of external issuers, so a token from an issuer called ``orb`` can never
    collide with a session.
    """
    return f"session:{jti}"


def _cookie_value(cookie_header: str, name: str) -> Optional[str]:
    for part in cookie_header.split(";"):
        key, _, value = part.strip().partition("=")
        if key == name and value:
            return value
    return None


def _audience_of(token: str) -> Any:
    """Return the unverified ``aud`` claim of *token*, or None when it cannot be read."""
    try:
        segment = token.split(".")[1]
        payload = json.loads(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)))
        return payload.get("aud") if isinstance(payload, dict) else None
    except (IndexError, ValueError, RecursionError):
        return None


class SessionAuthStrategy:
    """Issue and verify browser login sessions.

    A session is an HS256 JWT signed with the credential's ``session_key`` (the
    algorithm is fixed, never read from the token). It travels in an HttpOnly cookie
    or, for the UI backend, as ``Authorization: Bearer``. A request that carries no
    session gets ``None`` from :meth:`try_authenticate` so the configured strategy
    decides. Requests authenticated by cookie must also present the CSRF token.
    """

    def __init__(
        self,
        *,
        cookie_name: str,
        ttl_seconds: int,
        denylist: TokenDenylistPort,
        logger: Optional[Any] = None,
    ) -> None:
        """Set the cookie name, session lifetime, denylist and logger."""
        self.cookie_name = cookie_name
        self.ttl_seconds = ttl_seconds
        self.denylist = denylist
        self._logger = logger or get_logger(__name__)
        self._key_cache: Optional[bytes] = None
        self._key_stamp: Optional[tuple[bool, int]] = None

    # -- key handling -------------------------------------------------------

    def _session_key(self) -> Optional[bytes]:
        """Return the signing key, re-read whenever the credential file changes."""
        try:
            stamp = (True, os.stat(credential_path()).st_mtime_ns)
        except OSError:
            stamp = (False, 0)
        if self._key_stamp != stamp:
            try:
                credential = load_credential()
            except ConfigurationError:
                credential = None
            self._key_cache = credential.session_key if credential else None
            self._key_stamp = stamp
        return self._key_cache

    @staticmethod
    def _csrf_token(session_key: bytes, jti: str) -> str:
        """Derive the CSRF token from a key that is separate from the signing key."""
        csrf_key = hmac.new(session_key, b"orb-csrf-v1", hashlib.sha256).digest()
        return hmac.new(csrf_key, jti.encode("utf-8"), hashlib.sha256).hexdigest()

    # -- issuing ------------------------------------------------------------

    def issue(self) -> dict[str, Any]:
        """Mint a new session with a fresh id.

        Raises:
            ConfigurationError: There is no admin credential to sign with.
        """
        key = self._session_key()
        if key is None:
            raise ConfigurationError("No admin credential is available to sign sessions")
        now = int(time.time())
        jti = uuid.uuid4().hex
        expires_at = now + self.ttl_seconds
        token = jwt.encode(
            {
                "sub": SESSION_USER,
                "roles": ["admin"],
                "aud": SESSION_AUDIENCE,
                "iss": SESSION_ISSUER,
                "jti": jti,
                "iat": now,
                "exp": expires_at,
            },
            key,
            algorithm=_ALGORITHM,
        )
        return {
            "token": token,
            "csrf_token": self._csrf_token(key, jti),
            "expires_at": expires_at,
            "jti": jti,
        }

    # -- reading ------------------------------------------------------------

    def _presented(self, headers: dict[str, str]) -> Optional[tuple[str, str]]:
        """Return ``(token, source)`` for the session the request carries, if any.

        An explicit non-session bearer credential wins over a cookie, so API clients
        are never treated as browser sessions.
        """
        authorization = headers.get("authorization", "")
        if authorization.startswith("Bearer "):
            token = authorization[7:].strip()
            if len(token) <= _MAX_TOKEN_LENGTH and _audience_of(token) == SESSION_AUDIENCE:
                return token, "bearer"
            return None
        cookie = _cookie_value(headers.get("cookie", ""), self.cookie_name)
        if cookie and len(cookie) <= _MAX_TOKEN_LENGTH:
            return cookie, "cookie"
        return None

    def _verify(self, token: str, key: bytes) -> dict[str, Any]:
        return jwt.decode(
            token,
            key,
            algorithms=[_ALGORITHM],
            audience=SESSION_AUDIENCE,
            issuer=SESSION_ISSUER,
            options={"require": _REQUIRED_CLAIMS},
        )

    async def try_authenticate(self, context: AuthContext) -> Optional[AuthResult]:
        """Authenticate a session, or return None when the request carries none."""
        presented = self._presented(context.headers)
        key = self._session_key()
        if presented is None or key is None:
            return None
        token, source = presented
        try:
            payload = self._verify(token, key)
        except jwt.ExpiredSignatureError:
            return AuthResult(status=AuthStatus.EXPIRED, error_message="Session has expired")
        except jwt.InvalidTokenError:
            return AuthResult(status=AuthStatus.INVALID, error_message="Invalid session")
        jti = str(payload["jti"])
        if await self.denylist.is_denylisted(denylist_key(jti)):
            return AuthResult(status=AuthStatus.INVALID, error_message="Session has ended")

        csrf = self._csrf_token(key, jti)
        if source == "cookie" and context.method.upper() in _UNSAFE_METHODS:
            supplied = context.headers.get(CSRF_HEADER, "")
            if not hmac.compare_digest(supplied.encode("utf-8"), csrf.encode("utf-8")):
                return AuthResult(
                    status=AuthStatus.INSUFFICIENT_PERMISSIONS,
                    user_id=SESSION_USER,
                    error_message="Missing or invalid CSRF token",
                )
        return AuthResult(
            status=AuthStatus.SUCCESS,
            user_id=SESSION_USER,
            user_roles=["admin"],
            token=fingerprint_token(token),
            expires_at=payload.get("exp"),
            metadata={
                "strategy": "session",
                "source": source,
                "session_id": jti,
                # Only a cookie session needs the token; a bearer session never does.
                **({"csrf_token": csrf} if source == "cookie" else {}),
            },
        )

    # -- ending -------------------------------------------------------------

    async def end_presented(self, headers: dict[str, str]) -> bool:
        """Deny the session the request carries, if it is a valid one. Returns True when ended."""
        presented = self._presented(headers)
        key = self._session_key()
        if presented is None or key is None:
            return False
        try:
            payload = self._verify(presented[0], key)
        except jwt.InvalidTokenError:
            return False
        return await self.denylist.add_token(denylist_key(str(payload["jti"])), payload.get("exp"))
