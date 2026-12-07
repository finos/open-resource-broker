"""Infrastructure service registrations for dependency injection."""

from orb.config.managers.configuration_manager import ConfigurationManager
from orb.domain.base.ports import ConfigSectionsPort, ProviderConfigPort
from orb.domain.base.ports.logging_port import LoggingPort
from orb.domain.machine.repository import MachineRepository
from orb.domain.request.repository import RequestRepository
from orb.domain.template.repository import TemplateRepository
from orb.infrastructure.di.container import DIContainer
from orb.infrastructure.template.configuration_manager import TemplateConfigurationManager


def register_infrastructure_services(container: DIContainer) -> None:
    """Register infrastructure services."""

    # Register template services
    _register_template_services(container)

    # Register repository services
    _register_repository_services(container)

    # Register the fulfilment state machine (single status-write authority)
    _register_fulfilment_state_machine(container)

    # Register provisioning orchestration service
    _register_provisioning_orchestration_service(container)

    # Register the background request reconciler
    _register_deadline_release_service(container)
    _register_request_reconciler(container)

    # Register caching services
    _register_caching_services(container)


def _register_fulfilment_state_machine(container: DIContainer) -> None:
    """Register the FulfilmentStateMachine with the configured grace period."""
    from orb.domain.base.clock import Clock, SystemClock
    from orb.domain.request.fulfillment_config import fulfillment_defaults_from_request_config
    from orb.domain.request.fulfilment_state_machine import FulfilmentStateMachine

    if not container.is_registered(Clock):
        container.register_instance(Clock, SystemClock())

    def create_fulfilment_state_machine(c: DIContainer) -> FulfilmentStateMachine:
        config_port = c.get(ConfigSectionsPort)
        request_config = config_port.get_request_config()
        grace_period = int(request_config.get("default_timeout", 3600))
        logger = c.get(LoggingPort)
        logger.info("FulfilmentStateMachine grace period resolved to %ds", grace_period)
        return FulfilmentStateMachine(
            grace_period_seconds=grace_period,
            fulfilment_defaults=fulfillment_defaults_from_request_config(request_config),
            clock=c.get(Clock),
        )

    container.register_singleton(FulfilmentStateMachine, create_fulfilment_state_machine)


def _register_template_services(container: DIContainer):
    """Register template configuration services."""

    # Register template defaults port with inline factory
    def create_template_defaults_service(c):
        """Create template defaults service with injected dependencies."""
        from orb.application.services.template_defaults_service import (
            TemplateDefaultsService,
        )
        from orb.domain.base.ports.provider_registry_port import ProviderRegistryPort
        from orb.domain.template.factory import TemplateFactoryPort
        from orb.infrastructure.registry.template_extension_registry import (
            TemplateExtensionRegistryAdapter,
        )

        # The factory exposes registered provider template subclasses so the
        # defaults merge can derive alias groups for their top-level
        # AliasChoices fields (not just the base Template).  Resolved
        # opportunistically — the service works without it.
        template_factory = None
        try:
            template_factory = c.get(TemplateFactoryPort)
        except Exception as exc:  # pragma: no cover — defensive
            c.get(LoggingPort).debug("Template factory unavailable for defaults service: %s", exc)

        return TemplateDefaultsService(
            config_manager=c.get(ProviderConfigPort),
            config_sections_port=c.get(ConfigSectionsPort),
            logger=c.get(LoggingPort),
            template_factory=template_factory,
            extension_registry=TemplateExtensionRegistryAdapter(),
            provider_registry=c.get_optional(ProviderRegistryPort),
        )

    from orb.application.services.template_defaults_service import TemplateDefaultsService
    from orb.domain.template.ports.template_defaults_port import TemplateDefaultsPort

    # Register the concrete class and the port so either can be injected; the
    # port resolves to the same singleton.
    container.register_singleton(TemplateDefaultsService, create_template_defaults_service)
    container.register_singleton(TemplateDefaultsPort, lambda c: c.get(TemplateDefaultsService))

    # Register template generation service.
    # The service depends on TemplateExampleGeneratorResolverPort; the
    # TemplateExampleGeneratorRegistry satisfies that protocol structurally so
    # it is passed directly — no separate adapter class is needed.
    def create_template_generation_service(c):
        """Create template generation service with injected dependencies."""
        from orb.application.ports.scheduler_port import SchedulerPort
        from orb.application.services.provider_registry_service import ProviderRegistryService
        from orb.application.services.template_generation_service import (
            TemplateGenerationService,
        )
        from orb.domain.base.ports.path_resolution_port import PathResolutionPort
        from orb.infrastructure.registry.template_example_generator_registry import (
            TemplateExampleGeneratorRegistry,
        )

        return TemplateGenerationService(
            config_manager=c.get(ProviderConfigPort),
            config_sections_port=c.get(ConfigSectionsPort),
            scheduler_strategy=c.get(SchedulerPort),
            logger=c.get(LoggingPort),
            provider_registry_service=c.get(ProviderRegistryService),
            generator_resolver=TemplateExampleGeneratorRegistry,
            path_resolver=c.get(PathResolutionPort),
        )

    from orb.application.services.template_generation_service import TemplateGenerationService

    container.register_singleton(TemplateGenerationService, create_template_generation_service)

    # Register TemplateFactory as a singleton so handlers can receive it via DI
    def create_template_factory(c: DIContainer):
        import importlib

        from orb.domain.template.factory import TemplateFactory
        from orb.providers.registry import (
            get_provider_registry,
            has_registration_module,
            registered_plugin,
        )

        factory = TemplateFactory(logger=c.get(LoggingPort))
        logger_port = c.get(LoggingPort)

        for _name in get_provider_registry().get_registered_types():
            _mod_path = f"orb.providers.{_name}.registration"
            try:
                if not has_registration_module(_name):
                    _plugin = registered_plugin(_name)
                    _tpl = _plugin.template_class() if _plugin is not None else None
                    if _tpl is not None:
                        factory.register_provider_template_class(_name, _tpl)
                    continue
                _mod = importlib.import_module(_mod_path)
                _reg_fn = getattr(_mod, f"register_{_name}_template_factory", None)
                if _reg_fn is not None:
                    _reg_fn(factory, logger_port)
            except ImportError as exc:
                logger_port.debug(
                    "%s provider module not available; provider-specific templates will not be"
                    " registered: %s",
                    _name,
                    exc,
                )
            except Exception as exc:
                logger_port.warning(
                    "Provider %s template factory registration failed; "
                    "its templates will not be available: %s",
                    _name,
                    exc,
                    exc_info=True,
                )
        return factory

    from orb.domain.template.factory import TemplateFactory, TemplateFactoryPort

    container.register_singleton(TemplateFactory, create_template_factory)
    container.register_singleton(TemplateFactoryPort, lambda c: c.get(TemplateFactory))

    # Register template configuration manager with factory function
    def create_template_configuration_manager(
        c: DIContainer,
    ) -> TemplateConfigurationManager:
        """Create TemplateConfigurationManager."""
        from orb.application.ports.scheduler_port import SchedulerPort
        from orb.application.services.provider_registry_service import ProviderRegistryService
        from orb.config.managers.configuration_manager import ConfigurationManager
        from orb.domain.base.ports.provider_registry_port import ProviderRegistryPort
        from orb.domain.template.factory import TemplateFactory
        from orb.domain.template.ports.template_defaults_port import TemplateDefaultsPort

        return TemplateConfigurationManager(
            config_manager=c.get(ConfigurationManager),
            scheduler_strategy=c.get(SchedulerPort),
            logger=c.get(LoggingPort),
            event_publisher=None,
            template_defaults_service=c.get(TemplateDefaultsPort),  # type: ignore[arg-type]  # __init__ declares template_defaults_service as TemplateDefaultsService | None; the value passed is TemplateDefaultsPort
            provider_registry_service=c.get(ProviderRegistryService),
            template_factory=c.get(TemplateFactory),
            registry=c.get(ProviderRegistryPort),
        )

    container.register_singleton(
        TemplateConfigurationManager, create_template_configuration_manager
    )


def _register_repository_services(container: DIContainer) -> None:
    """Register repository services."""
    # Storage strategies are now registered by storage_services.py
    # No need to register them here anymore
    # Register repository factory with singleton EventBus injected
    from orb.application.events.bus.event_bus import EventBus
    from orb.infrastructure.template.configuration_manager import (
        TemplateConfigurationManager,
    )
    from orb.infrastructure.template.configured_template_repository import (
        create_configured_template_repository,
    )
    from orb.infrastructure.utilities.factories.repository_factory import RepositoryFactory

    container.register_singleton(
        RepositoryFactory,
        lambda c: RepositoryFactory(
            config_manager=c.get(ConfigurationManager),
            logger=c.get(LoggingPort),
            event_bus=c.get_optional(EventBus),
        ),
    )

    # Register repositories
    container.register_singleton(
        RequestRepository,
        lambda c: c.get(RepositoryFactory).create_request_repository(),
    )

    container.register_singleton(
        MachineRepository,
        lambda c: c.get(RepositoryFactory).create_machine_repository(),
    )

    def create_template_repository(container: DIContainer) -> TemplateRepository:
        """Create TemplateRepository."""
        return create_configured_template_repository(
            template_manager=container.get(TemplateConfigurationManager),
            logger=container.get(LoggingPort),
        )

    # Register with appropriate factory functions
    container.register_singleton(TemplateRepository, create_template_repository)


def _register_provisioning_orchestration_service(container: DIContainer) -> None:
    """Register ProvisioningOrchestrationService with CircuitBreakerStrategy wired in."""
    from orb.application.ports.scheduler_port import SchedulerPort
    from orb.application.services.provisioning_orchestration_service import (
        ProvisioningOrchestrationService,
    )
    from orb.domain.base import UnitOfWorkFactory
    from orb.domain.base.ports import (
        ConfigSectionsPort,
        EventPublisherPort,
        LoggingPort,
        ProviderSelectionPort,
    )
    from orb.domain.request.fulfilment_state_machine import FulfilmentStateMachine
    from orb.infrastructure.resilience.strategy.circuit_breaker import CircuitBreakerStrategy

    def create_provisioning_orchestration_service(
        c: DIContainer,
    ) -> ProvisioningOrchestrationService:
        return ProvisioningOrchestrationService(
            logger=c.get(LoggingPort),
            uow_factory=c.get(UnitOfWorkFactory),
            scheduler=c.get(SchedulerPort),
            provider_selection_port=c.get(ProviderSelectionPort),
            provider_config_port=c.get(ProviderConfigPort),
            config_port=c.get(ConfigSectionsPort),
            circuit_breaker_factory=CircuitBreakerStrategy,
            state_machine=c.get(FulfilmentStateMachine),
            event_publisher=c.get(EventPublisherPort),
        )

    container.register_singleton(
        ProvisioningOrchestrationService, create_provisioning_orchestration_service
    )


def _register_deadline_release_service(container: DIContainer) -> None:
    """Register the service that releases machines a deadline outcome left unstarted."""
    from orb.application.ports.command_bus_port import CommandBusPort
    from orb.application.services.deadline_release_service import DeadlineReleaseService
    from orb.application.services.machine_sync_service import MachineSyncService
    from orb.domain.base import UnitOfWorkFactory
    from orb.domain.base.clock import Clock, SystemClock
    from orb.domain.base.ports.provider_selection_port import ProviderSelectionPort

    def create_deadline_release_service(c: DIContainer) -> DeadlineReleaseService:
        clock = c.get_optional(Clock) or SystemClock()
        return DeadlineReleaseService(
            uow_factory=c.get(UnitOfWorkFactory),
            machine_sync_service=c.get(MachineSyncService),
            command_bus=c.get(CommandBusPort),
            logger=c.get(LoggingPort),
            clock=clock.now,
            monotonic=clock.monotonic,
            provider_selection_port=c.get(ProviderSelectionPort),
        )

    container.register_singleton(DeadlineReleaseService, create_deadline_release_service)


def _register_request_reconciler(container: DIContainer) -> None:
    """Register the background request reconciler (started by long-running servers)."""
    from orb.application.services.deadline_release_service import DeadlineReleaseService
    from orb.application.services.machine_sync_service import MachineSyncService
    from orb.application.services.request_reconciler import RequestReconciler
    from orb.application.services.request_status_service import RequestStatusService
    from orb.domain.base import UnitOfWorkFactory
    from orb.infrastructure.resilience.strategy.circuit_breaker import CircuitBreakerStrategy

    def create_request_reconciler(c: DIContainer) -> RequestReconciler:
        return RequestReconciler(
            uow_factory=c.get(UnitOfWorkFactory),
            machine_sync_service=c.get(MachineSyncService),
            status_service=c.get(RequestStatusService),
            config_port=c.get(ConfigSectionsPort),
            circuit_breaker_factory=CircuitBreakerStrategy,
            logger=c.get(LoggingPort),
            deadline_release=c.get_optional(DeadlineReleaseService),
        )

    container.register_singleton(RequestReconciler, create_request_reconciler)


def _register_caching_services(container: DIContainer) -> None:
    """Register caching services."""
    from orb.config.managers.configuration_manager import ConfigurationManager
    from orb.domain.base import UnitOfWorkFactory
    from orb.infrastructure.caching.request_cache_service import RequestCacheService

    def create_request_cache_service(c: DIContainer) -> RequestCacheService:
        return RequestCacheService(
            uow_factory=c.get(UnitOfWorkFactory),
            config_manager=c.get(ConfigurationManager),
            logger=c.get(LoggingPort),
        )

    container.register_singleton(RequestCacheService, create_request_cache_service)
