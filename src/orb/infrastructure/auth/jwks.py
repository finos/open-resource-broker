"""Shared JWKS document cache for JWT authentication strategies.

The cache is the single place that talks to a JWKS (or discovery) endpoint.  It
bounds what a malicious or broken endpoint can do: https is enforced by the
configuration layer, redirects are refused, the body is size capped while it is
decoded, fetches run off the event loop, and concurrent callers share one fetch.
"""

from __future__ import annotations

import asyncio
import json
import time
import weakref
from typing import Any, Optional
from urllib.parse import urlsplit

import jwt
import requests
from jwt.algorithms import ECAlgorithm, RSAAlgorithm

from orb.infrastructure.logging.logger import get_logger

MAX_DOCUMENT_BYTES = 1024 * 1024
_CHUNK_BYTES = 65536
_FETCH_TIMEOUT_SECONDS = 30
_FORCED_REFETCH_INTERVAL_SECONDS = 60.0
_MAX_URLS = 32
_RSA_ALGORITHMS = frozenset({"RS256", "RS384", "RS512"})
_EC_ALGORITHM_BY_CURVE = {"P-256": "ES256", "P-384": "ES384", "P-521": "ES512"}

# Documents fetched on behalf of the strategies that do not keep a cache of their own.
SHARED_JWKS_CACHE: dict[str, dict[str, Any]] = {}

# url -> monotonic time of the last forced (unknown key id) refetch attempt.
_last_forced: dict[str, float] = {}
# One lock table per running loop, so tests that create a loop each do not share locks.
_locks: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, asyncio.Lock]]" = (
    weakref.WeakKeyDictionary()
)


class JWKSFetchError(Exception):
    """The JWKS or discovery document could not be fetched or was not acceptable."""


def validate_jwk(jwk: dict[str, Any]) -> Optional[str]:
    """Return the signature algorithm for *jwk*, or None when the key must not be used.

    A key is accepted only when ``use`` is absent or ``sig``, ``kty`` is RSA or EC
    and ``alg``, when present, is an RS*/ES* algorithm that matches the key type
    and curve.  The returned algorithm comes from the key, never from a token.
    """
    use, kty, alg = jwk.get("use"), jwk.get("kty"), jwk.get("alg")
    if use not in (None, "sig") or not isinstance(kty, str):
        return None
    if alg is not None and not isinstance(alg, str):
        return None
    if kty == "RSA":
        if alg is None:
            return "RS256"
        return alg if alg in _RSA_ALGORITHMS else None
    if kty == "EC":
        crv = jwk.get("crv")
        expected = _EC_ALGORITHM_BY_CURVE.get(crv) if isinstance(crv, str) else None
        if expected is None or alg not in (None, expected):
            return None
        return expected
    return None


def _safe_url(url: str) -> str:
    """Return *url* without query or fragment, for logging."""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}{parts.path}"


def _fetch_document(url: str) -> dict[str, Any]:
    """Fetch and parse the JSON document at *url* under the size and redirect limits."""
    response = requests.get(url, timeout=_FETCH_TIMEOUT_SECONDS, stream=True, allow_redirects=False)
    try:
        if 300 <= response.status_code < 400:
            raise JWKSFetchError("redirects are not followed")
        response.raise_for_status()
        declared = response.headers.get("Content-Length", "")
        if declared.isdigit() and int(declared) > MAX_DOCUMENT_BYTES:
            raise JWKSFetchError("document exceeds the size limit")
        chunks: list[bytes] = []
        total = 0
        # iter_content yields decoded bytes, so a compressed body is capped too.
        for chunk in response.iter_content(_CHUNK_BYTES):
            total += len(chunk)
            if total > MAX_DOCUMENT_BYTES:
                raise JWKSFetchError("document exceeds the size limit")
            chunks.append(chunk)
        document = json.loads(b"".join(chunks))
    finally:
        response.close()
    if not isinstance(document, dict):
        raise JWKSFetchError("document is not a JSON object")
    return document


class JWKSCache:
    """TTL cache over a caller-owned dict of JWKS documents.

    Entries have the shape ``{"fetched_at": <monotonic seconds>, "jwks": <document>}``
    and are written into the dict given at construction, so several consumers
    (or a class-level cache) share one set of fetched documents.

    Args:
        cache: Dict that holds the entries.
        ttl: Seconds an entry is served without refetching.
        stale_grace: Extra seconds an expired entry is served when the endpoint
            cannot be reached.
        logger: Logger with ``warning``; defaults to the module logger.
    """

    def __init__(
        self,
        cache: dict[str, dict[str, Any]],
        ttl: int,
        stale_grace: int = 3600,
        logger: Any = None,
    ) -> None:
        self._cache = cache
        self._ttl = ttl
        self._stale_grace = stale_grace
        self._logger = logger or get_logger(__name__)

    def _lock_for(self, url: str) -> asyncio.Lock:
        per_loop = _locks.setdefault(asyncio.get_running_loop(), {})
        return per_loop.setdefault(url, asyncio.Lock())

    def _fresh(self, entry: Optional[dict[str, Any]]) -> bool:
        return entry is not None and time.monotonic() - entry["fetched_at"] < self._ttl

    async def get_document(self, url: str, *, force: bool = False) -> dict[str, Any]:
        """Return the document at *url*, fetching it when absent, expired or *force*d.

        Raises:
            JWKSFetchError: The endpoint failed and no entry within the stale
                grace period exists.
        """
        entry = self._cache.get(url)
        if not force and self._fresh(entry):
            return entry["jwks"]  # type: ignore[index]  # _fresh() proved entry is not None

        requested_at = time.monotonic()
        async with self._lock_for(url):
            entry = self._cache.get(url)
            # Another caller fetched while this one waited for the lock.
            if entry is not None and entry["fetched_at"] >= requested_at:
                return entry["jwks"]
            if not force and self._fresh(entry):
                return entry["jwks"]  # type: ignore[index]  # _fresh() proved entry is not None
            try:
                document = await asyncio.to_thread(_fetch_document, url)
            except Exception as exc:
                age = time.monotonic() - entry["fetched_at"] if entry else None
                if entry is not None and age is not None and age < self._ttl + self._stale_grace:
                    self._logger.warning(
                        "JWKS endpoint %s unavailable (%s); serving a cached copy",
                        _safe_url(url),
                        type(exc).__name__,
                    )
                    return entry["jwks"]
                self._logger.warning(
                    "JWKS endpoint %s unavailable (%s)", _safe_url(url), type(exc).__name__
                )
                raise JWKSFetchError(f"could not fetch {_safe_url(url)}") from exc
            self._store(url, document)
            return document

    def _store(self, url: str, document: dict[str, Any]) -> None:
        if url not in self._cache:
            while len(self._cache) >= _MAX_URLS:
                oldest = min(self._cache, key=lambda u: self._cache[u]["fetched_at"])
                del self._cache[oldest]
        self._cache[url] = {"fetched_at": time.monotonic(), "jwks": document}

    async def get_key(self, url: str, kid: str) -> Optional[tuple[Any, str]]:
        """Return ``(public_key, algorithm)`` for *kid*, or None when no such key exists.

        An unknown *kid* triggers one forced refetch, at most once a minute per URL,
        so a key rotation is picked up without letting callers drive the fetch rate.

        Raises:
            jwt.InvalidTokenError: The matching JWK is not acceptable (see ``validate_jwk``).
            JWKSFetchError: The document could not be obtained.
        """
        document = await self.get_document(url)
        jwk = _find_jwk(document, kid)
        if jwk is None:
            entry = self._cache.get(url)
            last = max(entry["fetched_at"] if entry else 0.0, _last_forced.get(url, 0.0))
            if time.monotonic() - last >= _FORCED_REFETCH_INTERVAL_SECONDS:
                _last_forced[url] = time.monotonic()
                if len(_last_forced) > 4 * _MAX_URLS:
                    _last_forced.pop(next(iter(_last_forced)))
                document = await self.get_document(url, force=True)
                jwk = _find_jwk(document, kid)
        if jwk is None:
            return None
        alg = validate_jwk(jwk)
        if alg is None:
            raise jwt.InvalidTokenError("Unsupported or unsuitable signing key")
        try:
            algorithm = RSAAlgorithm if jwk["kty"] == "RSA" else ECAlgorithm
            return algorithm.from_jwk(json.dumps(jwk)), alg
        except Exception as exc:
            raise jwt.InvalidTokenError("Malformed signing key") from exc


def _find_jwk(document: dict[str, Any], kid: str) -> Optional[dict[str, Any]]:
    keys = document.get("keys", [])
    if not isinstance(keys, list):
        return None
    for key in keys:
        if isinstance(key, dict) and key.get("kid") == kid:
            return key
    return None
