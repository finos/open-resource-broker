"""OpenID Connect authentication strategy with discovery."""

from __future__ import annotations

from typing import Any, Optional

from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.auth.jwks import JWKSFetchError
from orb.infrastructure.auth.strategy.jwks_jwt_strategy import JWKSJWTStrategy
from orb.infrastructure.auth.token_denylist import TokenDenylistPort, resolve_denylist


class OIDCAuthStrategy(JWKSJWTStrategy):
    """Authenticate bearer access tokens issued by an OpenID Connect provider.

    The key set location comes from the provider's discovery document, which must
    name exactly the configured issuer and an https ``jwks_uri``.  Anything else
    fails the request; there is no fallback.  ``jti`` is honoured for revocation
    when a token carries one but is not required.
    """

    name = "oidc"

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        denylist: TokenDenylistPort,
        roles_claim: str = "roles",
        jwks_uri_override: Optional[str] = None,
        logger: Optional[Any] = None,
    ) -> None:
        super().__init__(
            issuer=issuer,
            audience=audience,
            denylist=denylist,
            roles_claim=roles_claim,
            logger=logger,
        )
        self._jwks_uri_override = jwks_uri_override
        self._discovery_url = f"{issuer.rstrip('/')}/.well-known/openid-configuration"

    async def _jwks_url(self) -> str:
        if self._jwks_uri_override:
            return self._jwks_uri_override
        document = await self._jwks.get_document(self._discovery_url)
        if document.get("issuer") != self.issuer:
            raise JWKSFetchError("discovery document names a different issuer")
        jwks_uri = document.get("jwks_uri")
        if not isinstance(jwks_uri, str) or not jwks_uri.lower().startswith("https://"):
            raise JWKSFetchError("discovery document has no https jwks_uri")
        return jwks_uri

    @classmethod
    def from_auth_config(cls, auth_config: Any) -> OIDCAuthStrategy:
        """Build the strategy from ``auth.oidc``."""
        cfg = getattr(auth_config, "oidc", None)
        if cfg is None:
            raise ConfigurationError(
                "oidc authentication requires auth.oidc configuration (issuer, audience)."
            )
        return cls(
            issuer=cfg.issuer,
            audience=cfg.audience,
            roles_claim=cfg.roles_claim,
            jwks_uri_override=cfg.jwks_uri_override,
            denylist=resolve_denylist(),
        )
