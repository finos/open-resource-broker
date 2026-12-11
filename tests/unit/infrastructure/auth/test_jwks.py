"""Unit tests for the shared JWKS cache."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from orb.infrastructure.auth.jwks import JWKSCache

pytestmark = pytest.mark.unit

URL = "https://idp.example.com/.well-known/jwks.json"


def _response(doc):
    resp = MagicMock()
    resp.json.return_value = doc
    return resp


@pytest.mark.asyncio
async def test_two_consumers_share_one_dict_and_fetch_once():
    shared: dict = {}
    doc = {"keys": [{"kid": "a"}]}
    with patch("requests.get", return_value=_response(doc)) as get:
        first = await JWKSCache(shared, ttl=3600).get_document(URL)
        second = await JWKSCache(shared, ttl=3600).get_document(URL)

    assert first == second == doc
    get.assert_called_once_with(URL, timeout=30)
    assert set(shared[URL]) == {"fetched_at", "jwks"}


@pytest.mark.asyncio
async def test_expired_entry_is_refetched():
    shared: dict = {}
    with patch("requests.get", return_value=_response({"keys": []})) as get:
        cache = JWKSCache(shared, ttl=0)
        await cache.get_document(URL)
        await cache.get_document(URL)
    assert get.call_count == 2
