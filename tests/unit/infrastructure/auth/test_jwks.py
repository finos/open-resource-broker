"""Unit tests for the shared JWKS cache."""

from __future__ import annotations

import asyncio
import gzip
import io
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from unittest.mock import patch

import jwt
import pytest
import requests
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from jwt.algorithms import ECAlgorithm, RSAAlgorithm

from orb.config.schemas.server_schema import CognitoAuthSubConfig
from orb.infrastructure.auth import jwks as jwks_module
from orb.infrastructure.auth.jwks import MAX_DOCUMENT_BYTES, JWKSCache, JWKSFetchError, validate_jwk

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]

URL = "https://idp.example.com/.well-known/jwks.json"


@pytest.fixture(autouse=True)
def _reset_forced_refetch_state():
    jwks_module._last_forced.clear()
    yield
    jwks_module._last_forced.clear()


def _response(doc: Any, status: int = 200) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response.raw = io.BytesIO(json.dumps(doc).encode())
    return response


def _rsa_jwk(kid: str, **extra: Any) -> dict[str, Any]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(key.public_key()))
    jwk.update({"kid": kid, **extra})
    return jwk


def _ec_jwk(kid: str, curve: Any = None, **extra: Any) -> dict[str, Any]:
    key = ec.generate_private_key(curve or ec.SECP256R1())
    jwk = json.loads(ECAlgorithm.to_jwk(key.public_key()))
    jwk.update({"kid": kid, **extra})
    return jwk


def _age(cache: dict, url: str, seconds: float) -> None:
    cache[url]["fetched_at"] -= seconds


class TestSharing:
    async def test_two_consumers_share_one_dict_and_fetch_once(self):
        shared: dict = {}
        doc = {"keys": [{"kid": "a"}]}
        with patch("requests.get", return_value=_response(doc)) as get:
            first = await JWKSCache(shared, ttl=3600).get_document(URL)
            second = await JWKSCache(shared, ttl=3600).get_document(URL)

        assert first == second == doc
        get.assert_called_once_with(URL, timeout=30, stream=True, allow_redirects=False)
        assert set(shared[URL]) == {"fetched_at", "jwks"}

    async def test_twenty_concurrent_calls_fetch_once(self):
        shared: dict = {}

        def slow_get(*_a, **_k):
            time.sleep(0.05)
            return _response({"keys": []})

        with patch("requests.get", side_effect=slow_get) as get:
            cache = JWKSCache(shared, ttl=3600)
            await asyncio.gather(*(cache.get_document(URL) for _ in range(20)))

        assert get.call_count == 1


class TestRefetchAndStale:
    async def test_unknown_kid_refetches_once_then_is_rate_limited(self):
        shared: dict = {}
        old = {"keys": [_rsa_jwk("old")]}
        new = {"keys": [_rsa_jwk("old"), _rsa_jwk("new")]}
        with patch("requests.get", side_effect=[_response(old)]):
            await JWKSCache(shared, ttl=3600).get_document(URL)
        _age(shared, URL, 120)

        with patch("requests.get", side_effect=[_response(new)]) as get:
            cache = JWKSCache(shared, ttl=3600)
            assert await cache.get_key(URL, "new") is not None
            assert await cache.get_key(URL, "still-unknown") is None
            assert await cache.get_key(URL, "another-unknown") is None

        assert get.call_count == 1

    async def test_stale_entry_served_within_grace_then_fails_closed(self):
        shared: dict = {}
        doc = {"keys": []}
        with patch("requests.get", return_value=_response(doc)):
            await JWKSCache(shared, ttl=10, stale_grace=100).get_document(URL)

        down = requests.ConnectionError("down")
        _age(shared, URL, 50)
        with patch("requests.get", side_effect=down):
            assert await JWKSCache(shared, ttl=10, stale_grace=100).get_document(URL) == doc

        _age(shared, URL, 100)
        with patch("requests.get", side_effect=down):
            with pytest.raises(JWKSFetchError):
                await JWKSCache(shared, ttl=10, stale_grace=100).get_document(URL)

    async def test_33rd_url_evicts_the_oldest(self):
        shared: dict = {}
        cache = JWKSCache(shared, ttl=3600)
        with patch("requests.get", side_effect=lambda *a, **k: _response({"keys": []})):
            for i in range(33):
                await cache.get_document(f"https://idp.example.com/{i}.json")

        assert len(shared) == 32
        assert "https://idp.example.com/0.json" not in shared
        assert "https://idp.example.com/32.json" in shared


class TestKeyAcceptance:
    async def test_ec_key_is_accepted_with_its_curve_algorithm(self):
        doc = {"keys": [_ec_jwk("ec", alg="ES256", use="sig")]}
        with patch("requests.get", return_value=_response(doc)):
            found = await JWKSCache({}, ttl=3600).get_key(URL, "ec")

        assert found is not None and found[1] == "ES256"

    async def test_token_with_a_different_header_algorithm_is_rejected(self):
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        jwk = json.loads(RSAAlgorithm.to_jwk(private.public_key()))
        jwk.update({"kid": "k", "alg": "RS256"})
        token = jwt.encode({"sub": "x"}, private, algorithm="RS384", headers={"kid": "k"})
        with patch("requests.get", return_value=_response({"keys": [jwk]})):
            found = await JWKSCache({}, ttl=3600).get_key(URL, "k")
        assert found is not None
        key, alg = found

        with pytest.raises(jwt.InvalidAlgorithmError):
            jwt.decode(token, key, algorithms=[alg])

    @pytest.mark.parametrize(
        "jwk",
        [
            pytest.param(_rsa_jwk("k", alg="HS256"), id="rsa-with-hs256"),
            pytest.param(_rsa_jwk("k", alg="none"), id="rsa-with-none"),
            pytest.param(_rsa_jwk("k", use="enc"), id="use-enc"),
            pytest.param(_ec_jwk("k", ec.SECP384R1(), alg="ES256"), id="p384-with-es256"),
            pytest.param({"kid": "k", "kty": "oct", "k": "c2VjcmV0"}, id="oct"),
            pytest.param({"kid": "k", "kty": "OKP", "crv": "Ed25519", "x": "AA"}, id="okp"),
            pytest.param({"kid": "k", "kty": "EC", "crv": "secp256k1"}, id="unknown-curve"),
            pytest.param(_rsa_jwk("k", alg=["RS256"]), id="alg-not-a-string"),
        ],
    )
    async def test_unsuitable_keys_are_rejected(self, jwk):
        assert validate_jwk(jwk) is None
        with patch("requests.get", return_value=_response({"keys": [jwk]})):
            with pytest.raises(jwt.InvalidTokenError):
                await JWKSCache({}, ttl=3600).get_key(URL, "k")

    def test_algorithm_defaults_come_from_the_key(self):
        assert validate_jwk(_rsa_jwk("k")) == "RS256"
        assert validate_jwk(_rsa_jwk("k", alg="RS512")) == "RS512"
        assert validate_jwk(_ec_jwk("k", ec.SECP384R1())) == "ES384"
        assert validate_jwk(_ec_jwk("k", ec.SECP521R1())) == "ES512"


class TestConfig:
    def test_http_jwks_url_is_rejected_at_config_load(self):
        with pytest.raises(ValueError, match="https"):
            CognitoAuthSubConfig(jwks_url="http://idp.example.com/jwks.json")  # type: ignore[call-arg]

    def test_https_jwks_url_is_accepted(self):
        assert CognitoAuthSubConfig(jwks_url=URL).jwks_url == URL  # type: ignore[call-arg]


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):  # noqa: D102
        return

    def do_GET(self):  # noqa: N802, D102
        if self.path == "/ok":
            body, headers = json.dumps({"keys": []}).encode(), {}
        elif self.path == "/big":
            body, headers = b'{"keys": "' + b"a" * (MAX_DOCUMENT_BYTES + 10) + b'"}', {}
        elif self.path == "/bomb":
            body = gzip.compress(b'{"keys": "' + b"a" * (5 * MAX_DOCUMENT_BYTES) + b'"}')
            headers = {"Content-Encoding": "gzip"}
        elif self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.end_headers()
            return
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def live_server(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


class TestFetchLimits:
    async def test_well_formed_document_is_fetched_from_a_live_server(self, live_server):
        assert await JWKSCache({}, ttl=60).get_document(f"{live_server}/ok") == {"keys": []}

    @pytest.mark.parametrize("path", ["/big", "/bomb", "/redirect"])
    async def test_oversize_gzip_bomb_and_redirect_are_rejected(self, live_server, path):
        with pytest.raises(JWKSFetchError):
            await JWKSCache({}, ttl=60).get_document(f"{live_server}{path}")

    async def test_oversize_body_without_declared_length_is_rejected(self):
        response = requests.Response()
        response.status_code = 200
        response.raw = io.BytesIO(b'{"keys": "' + b"a" * (MAX_DOCUMENT_BYTES + 10) + b'"}')
        with patch("requests.get", return_value=response):
            with pytest.raises(JWKSFetchError):
                await JWKSCache({}, ttl=60).get_document(URL)

    async def test_non_object_document_is_rejected(self):
        with patch("requests.get", return_value=_response(["not", "an", "object"])):
            with pytest.raises(JWKSFetchError):
                await JWKSCache({}, ttl=60).get_document(URL)
