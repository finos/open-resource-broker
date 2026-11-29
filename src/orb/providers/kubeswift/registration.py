"""Registration of the KubeSwift provider type.

ORB's bootstrap finds the provider through the ``orb.providers`` entry point
and calls these functions by naming convention
(``register_<type>_provider``, ``initialize_<type>_provider``, ...).
"""

from __future__ import annotations

from typing import Any, Optional

from orb.providers.kubeswift.provider_plugin import PROVIDER_TYPE, KubeSwiftPlugin

_plugin = KubeSwiftPlugin()


def create_kubeswift_config(data: Any) -> Any:
    """Build a :class:`KubeSwiftProviderConfig` from a dict or ``ProviderInstanceConfig``."""
    from orb.providers.base.config_input import provider_config_mapping
    from orb.providers.kubeswift.configuration.config import KubeSwiftProviderConfig

    return KubeSwiftProviderConfig(**provider_config_mapping(data))


def register_kubeswift_provider(
    registry: Any = None, logger: Any = None, instance_name: Optional[str] = None
) -> None:
    """Register the provider type (or one named instance) with the provider registry."""
    _plugin.register_provider(registry, logger, instance_name=instance_name)


def register_kubeswift_provider_instance(provider_instance: Any, logger: Any = None) -> bool:
    """Register a configured ``kubeswift`` provider instance; ``False`` on failure."""
    try:
        from orb.providers.registry import get_provider_registry

        registry = get_provider_registry()
        if not registry.is_provider_registered(PROVIDER_TYPE):
            _plugin.register_provider(registry, logger)
        _plugin.register_provider(registry, logger, instance_name=provider_instance.name)
        return True
    except Exception as exc:
        if logger:
            logger.error(
                "Failed to register KubeSwift provider instance %s: %s",
                provider_instance.name,
                exc,
                exc_info=True,
            )
        return False


def initialize_kubeswift_provider(template_factory: Any = None, logger: Any = None) -> None:
    """Register settings, template extension and class, CLI spec, field mapping and defaults."""
    _plugin.initialize_provider(template_factory, logger)


def register_kubeswift_services_with_di(container: Any) -> None:
    """Register the provider's services (the example-template generator) with DI."""
    _plugin.register_services_with_di(container)


def register_kubeswift_template_factory(factory: Any, logger: Any = None) -> None:
    """Build ``kubeswift`` template rows as :class:`KubeSwiftTemplate`."""
    from orb.providers.kubeswift.domain.template.kubeswift_template import KubeSwiftTemplate

    factory.register_provider_template_class(PROVIDER_TYPE, KubeSwiftTemplate)


__all__ = [
    "create_kubeswift_config",
    "initialize_kubeswift_provider",
    "register_kubeswift_provider",
    "register_kubeswift_provider_instance",
    "register_kubeswift_services_with_di",
    "register_kubeswift_template_factory",
]
