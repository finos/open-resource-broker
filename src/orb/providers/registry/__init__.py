"""Provider registry package - re-exports all public symbols for backward compatibility."""

from orb.providers.registry.defaults_loader_registry import DefaultsLoaderRegistry
from orb.providers.registry.plugin_instances import has_registration_module, registered_plugin
from orb.providers.registry.provider_registry import (
    ProviderRegistry,
    get_provider_registry,
    resolve_container,
)
from orb.providers.registry.types import (
    ProviderFactoryBase,
    ProviderRegistration,
    UnsupportedProviderError,
)

__all__ = [
    "DefaultsLoaderRegistry",
    "ProviderRegistry",
    "get_provider_registry",
    "resolve_container",
    "has_registration_module",
    "registered_plugin",
    "ProviderFactoryBase",
    "ProviderRegistration",
    "UnsupportedProviderError",
]
