"""Provider strategy lookup and release of provider-held credentials and clients."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, Optional

from orb.infrastructure.logging.logger import get_logger

if TYPE_CHECKING:
    from orb.domain.base.ports.provider_registry_port import ProviderRegistryPort

logger = get_logger(__name__)


def resolve_provider_strategy_class(provider_type: str, registry: Any = None) -> Optional[type]:
    """Return the strategy CLASS registered for a provider type, or ``None``."""
    try:
        if registry is None:
            return None
        # Ensure the provider type is registered so its class is available.
        registry.ensure_provider_type_registered(provider_type)
        reg = registry._get_type_registration(provider_type)
        return getattr(reg, "strategy_class", None)
    except Exception as exc:
        logger.debug("No strategy class for the provider type: %s", type(exc).__name__)
        return None


class ProviderInitResourceReleaser:
    """Lets provider types drop the credentials and clients cached while they were queried.

    The registry is a provider because resolving it can fail before a provider is
    configured; that failure is swallowed here exactly as the release itself is.
    """

    def __init__(self, registry_provider: Callable[[], ProviderRegistryPort]) -> None:
        self._registry_provider = registry_provider

    def resolve_strategy_class(self, provider_type: str) -> Optional[type]:
        """Return the strategy CLASS registered for a provider type, or ``None``."""
        try:
            registry = self._registry_provider()
        except Exception:
            return None
        return resolve_provider_strategy_class(provider_type, registry)

    def release(self, provider_types: set[str]) -> None:
        """Release what each provider type cached; failures are logged and swallowed.

        Cleanup never changes a command's result.
        """
        for provider_type in sorted(provider_types):
            try:
                strategy_class = self.resolve_strategy_class(provider_type)
                release = getattr(strategy_class, "release_init_resources", None)
                if release is not None:
                    release()
            except Exception as e:
                logger.debug("Could not release init resources for %s: %s", provider_type, e)
