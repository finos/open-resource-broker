"""Shared JWKS document cache for JWT authentication strategies."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import requests


class JWKSCache:
    """TTL cache over a caller-owned dict of JWKS documents.

    Entries have the shape ``{"fetched_at": <monotonic seconds>, "jwks": <document>}``
    and are written into the dict given at construction, so several consumers
    (or a class-level cache) can share one set of fetched documents.
    """

    def __init__(self, cache: dict[str, dict[str, Any]], ttl: int) -> None:
        self._cache = cache
        self._ttl = ttl

    async def get_document(self, url: str) -> dict[str, Any]:
        """Return the document at *url*, fetching it when absent or older than the TTL."""
        cached = self._cache.get(url)
        if cached is not None and time.monotonic() - cached["fetched_at"] < self._ttl:
            return cached["jwks"]

        def _fetch() -> dict[str, Any]:
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            return response.json()

        document = await asyncio.to_thread(_fetch)
        self._cache[url] = {"fetched_at": time.monotonic(), "jwks": document}
        return document
