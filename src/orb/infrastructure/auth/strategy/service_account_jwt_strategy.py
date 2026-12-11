"""Service-account JWT authentication strategy."""

from __future__ import annotations

from typing import Any, Optional

from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.auth.strategy.jwks_jwt_strategy import JWKSJWTStrategy
from orb.infrastructure.auth.token_denylist import TokenDenylistPort, resolve_denylist


class ServiceAccountJWTStrategy(JWKSJWTStrategy):
    """Authenticate machine callers with JWTs signed by one configured issuer.

    Every token must carry ``exp``, ``iat``, ``sub``, ``aud``, ``jti`` and ``iss``.
    """

    name = "service_account_jwt"
    _required_claims = ("exp", "iat", "sub", "aud", "iss", "jti")

    def __init__(
        self,
        *,
        jwks_url: str,
        issuer: str,
        audience: str,
        denylist: TokenDenylistPort,
        roles_claim: str = "roles",
        logger: Optional[Any] = None,
    ) -> None:
        self._configured_jwks_url = jwks_url
        super().__init__(
            issuer=issuer,
            audience=audience,
            denylist=denylist,
            roles_claim=roles_claim,
            logger=logger,
        )

    async def _jwks_url(self) -> str:
        return self._configured_jwks_url

    @classmethod
    def from_auth_config(cls, auth_config: Any) -> ServiceAccountJWTStrategy:
        """Build the strategy from ``auth.service_account_jwt``."""
        cfg = getattr(auth_config, "service_account_jwt", None)
        if cfg is None:
            raise ConfigurationError(
                "service_account_jwt authentication requires auth.service_account_jwt "
                "configuration (jwks_url, issuer, audience)."
            )
        return cls(
            jwks_url=cfg.jwks_url,
            issuer=cfg.issuer,
            audience=cfg.audience,
            roles_claim=cfg.roles_claim,
            denylist=resolve_denylist(),
        )
