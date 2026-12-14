"""Provider service registrations for dependency injection."""

from typing import Any

from orb.domain.base.ports import ProviderConfigPort
from orb.infrastructure.di.container import DIContainer
from orb.infrastructure.logging.logger import get_logger


def register_provider_services(container: DIContainer) -> None:
    """Register provider application services and utilities."""

    # Register application services
    _register_application_services(container)

    # Register provider-specific utility services
    _register_provider_utility_services(container)


def _register_application_services(container: DIContainer) -> None:
    """Register application services with their dependencies."""
    from orb.application.services.machine_sync_service import MachineSyncService
    from orb.application.services.provider_health_prober import ProviderHealthProber
    from orb.application.services.provider_registry_service import ProviderRegistryService
    from orb.domain.base.ports.logging_port import LoggingPort
    from orb.domain.base.ports.provider_registry_port import ProviderRegistryPort
    from orb.domain.services.template_validation_domain_service import (
        TemplateValidationDomainService,
    )
    from orb.infrastructure.di.buses import CommandBus
    from orb.providers.registry import get_provider_registry

    prober_holder: list[ProviderHealthProber] = []

    def _create_provider_registry(c):
        from orb.infrastructure.services.provider_selection_service import ProviderSelectionService

        registry = get_provider_registry()
        config_port = c.get(ProviderConfigPort)
        registry._config_port = config_port
        registry.container = c
        if not prober_holder:
            prober_holder.append(ProviderHealthProber(registry=registry, logger=c.get(LoggingPort)))
        # Wire the selection service with the shared health prober so selection
        # and ``orb providers health`` reuse one TTL cache and thread bound.
        registry._selection_service = ProviderSelectionService(
            registry=registry,
            config_port=config_port,
            health_prober=prober_holder[0],
        )
        return registry

    container.register_singleton(ProviderRegistryPort, _create_provider_registry)

    def create_provider_health_prober(c):
        """Return the shared bounded, TTL-cached provider health prober."""
        c.get(ProviderRegistryPort)
        return prober_holder[0]

    container.register_singleton(ProviderHealthProber, create_provider_health_prober)

    def create_provider_registry_service(c):
        """Build the provider registry service."""
        registry = c.get(ProviderRegistryPort)
        validation_service = c.get(TemplateValidationDomainService)
        logger = c.get(LoggingPort)
        health_prober = c.get(ProviderHealthProber)
        return ProviderRegistryService(
            registry, validation_service, logger, health_prober=health_prober
        )

    container.register_singleton(ProviderRegistryService, create_provider_registry_service)

    # Machine sync service - lazy initialization
    def create_machine_sync_service(c):
        """Build the machine sync service."""
        from orb.application.services.provider_registry_service import ProviderRegistryService
        from orb.domain.base import UnitOfWorkFactory
        from orb.domain.base.clock import Clock
        from orb.domain.base.ports.event_publisher_port import EventPublisherPort

        command_bus = c.get(CommandBus)
        uow_factory = c.get(UnitOfWorkFactory)
        config_port = c.get(ProviderConfigPort)
        logger = c.get(LoggingPort)
        provider_registry_service = c.get(ProviderRegistryService)
        return MachineSyncService(
            command_bus,
            uow_factory,
            config_port,
            logger,
            provider_registry_service,
            clock=c.get_optional(Clock),
            event_publisher=c.get_optional(EventPublisherPort),
        )

    container.register_singleton(MachineSyncService, create_machine_sync_service)


def _register_plugin_utility_services(
    name: str, plugin: Any, container: DIContainer, logger: Any
) -> None:
    """Wire a provider that has no registration module from its plugin instance."""
    if plugin is None:
        logger.debug("%s provider not available, skipping utility service registration", name)
        return
    try:
        plugin.initialize_provider(template_factory=None, logger=None)
        plugin.register_services_with_di(container)
    except Exception as e:
        logger.warning("Failed to register %s utility services: %s", name, e, exc_info=True)


def _register_provider_utility_services(container: DIContainer) -> None:
    """Register provider-specific utility services for all registered providers."""
    import importlib

    from orb.providers.registry import (
        get_provider_registry,
        has_registration_module,
        registered_plugin,
    )

    logger = get_logger(__name__)

    registered_types = get_provider_registry().get_registered_types()
    if not registered_types:
        logger.warning(
            "No providers registered when wiring utility services; "
            "ensure entry-points are installed (run 'uv sync' or 'pip install -e .')."
        )

    for name in registered_types:
        mod_path = f"orb.providers.{name}.registration"
        if not has_registration_module(name):
            _register_plugin_utility_services(name, registered_plugin(name), container, logger)
            continue
        try:
            mod = importlib.import_module(mod_path)

            # Call initialize_<name>_provider to populate satellite registries
            # (CLISpecRegistry, FieldMappingRegistry, DefaultsLoaderRegistry,
            # ProviderSettingsRegistry, TemplateExtensionRegistry).  We pass
            # template_factory=None here; the DI services step below wires the
            # template adapter separately once TemplateFactory is available.
            init_fn = getattr(mod, f"initialize_{name}_provider", None)
            if init_fn is not None:
                init_fn(template_factory=None, logger=None)
                logger.debug("%s satellite registries populated via initialize", name)

            # Register DI utility services (e.g. AWS template adapter, clients)
            di_fn = getattr(mod, f"register_{name}_services_with_di", None)
            if di_fn is not None:
                di_fn(container)
                logger.debug("%s utility services registered with DI", name)

            # Register auth strategies so the auth registry can resolve them
            # without server.py importing provider classes directly.
            # Pass None for the logging port; registration is best-effort and
            # the bootstrap logger (ContextLogger) does not implement LoggingPort.
            auth_fn = getattr(mod, f"register_{name}_auth_strategies", None)
            if auth_fn is not None:
                auth_fn(None)
                logger.debug("%s auth strategies registered", name)

        except Exception as e:
            logger.warning(
                "Failed to register %s utility services: %s",
                name,
                str(e),
                exc_info=True,
            )
