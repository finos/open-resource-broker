"""Client certificate authentication strategy."""

from __future__ import annotations

import re
from typing import Any, Optional

from cryptography import x509
from cryptography.x509.oid import NameOID

from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.adapters.ports.auth import (
    AuthContext,
    AuthPort,
    AuthResult,
    AuthStatus,
)
from orb.infrastructure.logging.logger import get_logger

_XFCC_HEADER = "x-forwarded-client-cert"
# AuthMiddleware cuts header values at this many characters. A value that reaches the
# limit may have been cut mid-field, where it can still look well formed, so it is refused.
_MIDDLEWARE_HEADER_LIMIT = 1000
_XFCC_KEYS = frozenset({"By", "Hash", "Cert", "Chain", "Subject", "URI", "DNS"})
_FIELD_RE = re.compile(r'^([A-Za-z]+)=("([^"\\]*)"|[^";,\\]*)$')


class _CertificateError(ValueError):
    """The certificate information is malformed or unusable."""


def _split_xfcc(value: str) -> list[str]:
    """Split one XFCC element into ``key=value`` fields, refusing anything but a single element."""
    fields: list[str] = []
    current: list[str] = []
    in_quotes = False
    for char in value:
        if char == '"':
            in_quotes = not in_quotes
        elif char == "," and not in_quotes:
            raise _CertificateError("multiple certificate elements")
        elif char == ";" and not in_quotes:
            fields.append("".join(current))
            current = []
            continue
        current.append(char)
    if in_quotes:
        raise _CertificateError("unterminated quote")
    fields.append("".join(current))
    return fields


def _common_name(distinguished_name: str) -> str:
    try:
        name = x509.Name.from_rfc4514_string(distinguished_name)
    except Exception as exc:
        raise _CertificateError("unreadable subject") from exc
    values = [attr.value for attr in name.get_attributes_for_oid(NameOID.COMMON_NAME)]
    if len(values) != 1 or not isinstance(values[0], str) or not values[0]:
        raise _CertificateError("subject needs exactly one common name")
    return values[0]


def parse_xfcc(value: str) -> str:
    """Return the identity in an Envoy ``X-Forwarded-Client-Cert`` value.

    The URI subject alternative name is preferred, else the subject common name.

    Raises:
        _CertificateError: The value is not exactly one well-formed element.
    """
    if not value or len(value) >= _MIDDLEWARE_HEADER_LIMIT:
        raise _CertificateError("missing or over-long header")
    found: dict[str, str] = {}
    for field in _split_xfcc(value):
        match = _FIELD_RE.match(field)
        if match is None or match.group(1) not in _XFCC_KEYS or match.group(1) in found:
            raise _CertificateError("malformed field")
        raw = match.group(2)
        field_value = raw[1:-1] if raw.startswith('"') else raw
        if not field_value:
            raise _CertificateError("empty field")
        found[match.group(1)] = field_value
    if "URI" in found:
        return found["URI"]
    if "Subject" in found:
        return _common_name(found["Subject"])
    raise _CertificateError("no URI or subject")


class ClientCertAuthStrategy(AuthPort):
    """Authenticate callers by a client certificate that something else has verified.

    ORB does no TLS termination or CA handling.  Two sources are read:

    * the ASGI ``tls`` extension, for servers that provide it.  ORB's own server,
      uvicorn, does not, so on uvicorn this source is never present;
    * the ``X-Forwarded-Client-Cert`` header, honoured only when the direct socket
      peer is one of ``trusted_proxies``.  The proxy must overwrite the header,
      not append to it.
    """

    def __init__(
        self,
        *,
        trusted_proxies: list[str],
        identity_roles: dict[str, list[str]],
        default_roles: list[str],
        logger: Optional[Any] = None,
    ) -> None:
        """Set the trusted proxies, the identity-to-role map and the default roles."""
        self._trusted_proxies = frozenset(trusted_proxies)
        self._identity_roles = {k: list(v) for k, v in identity_roles.items()}
        self._default_roles = list(default_roles)
        self._logger = logger or get_logger(__name__)
        if not self._trusted_proxies:
            self._logger.warning(
                "client_cert has no usable certificate source on uvicorn: set "
                "auth.client_cert.trusted_proxies to the proxy addresses that send "
                "X-Forwarded-Client-Cert, or run an ASGI server that provides the TLS extension."
            )

    def _identity(self, context: AuthContext) -> str:
        tls = context.metadata.get("tls")
        if isinstance(tls, dict) and tls.get("client_cert_name"):
            if tls.get("client_cert_error"):
                raise _CertificateError("peer certificate failed verification")
            return _common_name(str(tls["client_cert_name"]))
        if context.direct_client_ip in self._trusted_proxies:
            return parse_xfcc(context.headers.get(_XFCC_HEADER, ""))
        raise _CertificateError("no certificate")

    async def authenticate(self, context: AuthContext) -> AuthResult:
        try:
            identity = self._identity(context)
        except _CertificateError:
            return AuthResult(status=AuthStatus.FAILED, error_message="No valid client certificate")
        return AuthResult(
            status=AuthStatus.SUCCESS,
            user_id=f"cert:{identity}",
            user_roles=list(self._identity_roles.get(identity, self._default_roles)),
            metadata={"strategy": "client_cert"},
        )

    async def validate_token(self, token: str) -> AuthResult:
        return AuthResult(status=AuthStatus.FAILED, error_message="Not a token strategy")

    async def refresh_token(self, refresh_token: str) -> AuthResult:
        return AuthResult(status=AuthStatus.FAILED, error_message="Not a token strategy")

    async def revoke_token(self, token: str) -> bool:
        return False

    @classmethod
    def from_auth_config(cls, auth_config: Any) -> ClientCertAuthStrategy:
        """Build the strategy from ``auth.client_cert``."""
        cfg = getattr(auth_config, "client_cert", None)
        if cfg is None:
            raise ConfigurationError(
                "client_cert authentication requires auth.client_cert configuration."
            )
        return cls(
            trusted_proxies=cfg.trusted_proxies,
            identity_roles=cfg.identity_roles,
            default_roles=cfg.default_roles,
        )

    def get_strategy_name(self) -> str:
        """Return ``client_cert``."""
        return "client_cert"

    def is_enabled(self) -> bool:
        """Always True: the strategy exists only when configured."""
        return True
