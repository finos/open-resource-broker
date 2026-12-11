"""Helpers that build signing keys, JWKS documents and tokens for strategy tests."""

from __future__ import annotations

import io
import json
import time
from typing import Any, Optional

import jwt
import requests
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from orb.infrastructure.adapters.ports.auth import AuthContext


def response(doc: Any, status: int = 200) -> requests.Response:
    """Return a real ``requests.Response`` whose body is *doc* as JSON."""
    resp = requests.Response()
    resp.status_code = status
    resp.raw = io.BytesIO(json.dumps(doc).encode())
    return resp


def bearer_context(token: str, **kwargs: Any) -> AuthContext:
    """Return an AuthContext carrying *token* as a bearer credential."""
    return AuthContext(
        method="GET",
        path="/api/v1/templates",
        headers={"authorization": f"Bearer {token}"},
        query_params={},
        **kwargs,
    )


class TestIssuer:
    """An RSA signing key with its JWKS entry and a token factory."""

    __test__ = False

    def __init__(self, kid: str = "key-1", issuer: str = "https://idp.example.com") -> None:
        self.kid = kid
        self.issuer = issuer
        self.private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        jwk = json.loads(RSAAlgorithm.to_jwk(self.private_key.public_key()))
        jwk.update({"kid": kid, "use": "sig", "alg": "RS256"})
        self.jwk = jwk

    @property
    def jwks(self) -> dict[str, Any]:
        return {"keys": [self.jwk]}

    def token(
        self,
        audience: str = "orb",
        algorithm: str = "RS256",
        headers: Optional[dict[str, Any]] = None,
        drop: tuple[str, ...] = (),
        key: Any = None,
        **claims: Any,
    ) -> str:
        now = int(time.time())
        payload: dict[str, Any] = {
            "iss": self.issuer,
            "aud": audience,
            "sub": "svc-account",
            "iat": now,
            "exp": now + 600,
            "jti": "jti-1",
            "roles": ["operator"],
        }
        payload.update(claims)
        for name in drop:
            payload.pop(name, None)
        return jwt.encode(
            payload,
            key if key is not None else self.private_key,
            algorithm=algorithm,
            headers={"kid": self.kid, **(headers or {})},
        )
