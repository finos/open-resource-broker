"""Port adapter registrations for dependency injection."""

from orb.config.managers.configuration_manager import ConfigurationManager
from orb.domain.base.ports import (
    ConfigLifecyclePort,
    ConfigPathsPort,
    ConfigSectionsPort,
    ConfigurationPort,
    ConfigValuePort,
    ContainerPort,
    ErrorHandlingPort,
    ProviderConfigPort,
    ProviderSelectionPort,
    TemplateConfigurationPort,
)
from orb.domain.base.ports.logging_port import LoggingPort
from orb.domain.base.ports.spec_rendering_port import SpecRenderingPort
from orb.infrastructure.adapters.error_handling_adapter import ErrorHandlingAdapter
from orb.infrastructure.adapters.factories.container_adapter_factory import (
    ContainerAdapterFactory,
)
from orb.infrastructure.adapters.logging_adapter import LoggingAdapter
from orb.infrastructure.template.configuration_manager import TemplateConfigurationManager


def _build_format_selector(c):
    from orb.infrastructure.scheduler.factory import SchedulerStrategyFactory
    from orb.interface.format_selection import FormatSelector
    from orb.interface.response_formatting_service import ResponseFormattingService

    # The factory is resolved on the first invalidation and kept, so a SIGHUP handler
    # that invalidates after startup never has to call into the container.
    factory: list[SchedulerStrategyFactory] = []

    def invalidate() -> None:
        """Resolve the scheduler strategy factory once."""
        if not factory:
            factory.append(c.get(SchedulerStrategyFactory))
        factory[0].invalidate()

    return FormatSelector(
        lambda: c.get(ResponseFormattingService),
        lambda: c.get(ConfigSectionsPort),
        lambda n: c.get(SchedulerStrategyFactory).create_strategy(n, c),
        invalidate,
    )


def register_port_adapters(container):
    """Register all port adapters in the DI container."""

    # Register configuration port with adapter
    def create_configuration_adapter(container):
        """Create configuration adapter using DI-managed ConfigurationManager."""
        from orb.infrastructure.adapters.configuration_adapter import ConfigurationAdapter

        config_manager = container.get(ConfigurationManager)  # Use DI instance
        return ConfigurationAdapter(config_manager, container.get(LoggingPort))

    container.register_singleton(ConfigurationPort, create_configuration_adapter)

    # Register each focused port against the same ConfigurationAdapter singleton,
    # since ConfigurationPort composes them (DIP: depend on abstraction)
    for narrow_port in (
        ProviderConfigPort,
        ConfigSectionsPort,
        ConfigPathsPort,
        ConfigValuePort,
        ConfigLifecyclePort,
    ):
        container.register_singleton(narrow_port, lambda c: c.get(ConfigurationPort))

    # Register UnitOfWorkFactory (abstract -> concrete mapping)
    def create_unit_of_work_factory(c):
        from orb.infrastructure.utilities.factories.repository_factory import UnitOfWorkFactory

        config_manager = c.get(ConfigurationManager)
        return UnitOfWorkFactory(config_manager, LoggingAdapter("unit_of_work"))

    from orb.domain.base import UnitOfWorkFactory as BaseUnitOfWorkFactory

    container.register_singleton(BaseUnitOfWorkFactory, create_unit_of_work_factory)

    # Register logging port adapter
    container.register_singleton(LoggingPort, lambda c: LoggingAdapter("application"))

    # Eager, so Templates built before TemplateFactory is resolved still warn.
    from orb.domain.template.template_aggregate import set_deprecation_reporter

    set_deprecation_reporter(container.get(LoggingPort))

    # Register container port adapter using factory to avoid circular dependency
    container.register_singleton(ContainerPort, ContainerAdapterFactory.create_adapter)

    # Register error handling port adapter
    container.register_singleton(ErrorHandlingAdapter, lambda c: ErrorHandlingAdapter())
    container.register_singleton(ErrorHandlingPort, lambda c: c.get(ErrorHandlingAdapter))

    # Register template configuration port adapter
    from orb.infrastructure.adapters.template_configuration_adapter import (
        TemplateConfigurationAdapter,
    )

    container.register_singleton(
        TemplateConfigurationAdapter,
        lambda c: TemplateConfigurationAdapter(
            template_manager=c.get(TemplateConfigurationManager),
            logger=c.get(LoggingPort),
        ),
    )
    container.register_singleton(
        TemplateConfigurationPort, lambda c: c.get(TemplateConfigurationAdapter)
    )

    # Register spec rendering port
    def create_spec_renderer(c):
        """Create Jinja spec renderer."""
        from orb.infrastructure.template.jinja_spec_renderer import JinjaSpecRenderer

        return JinjaSpecRenderer(logger=c.get(LoggingPort))

    container.register_singleton(SpecRenderingPort, create_spec_renderer)

    # Register provider selection port adapter
    def create_provider_selection_adapter(c):
        """Create provider selection adapter wrapping ProviderRegistryService."""
        from orb.application.services.provider_registry_service import ProviderRegistryService
        from orb.infrastructure.adapters.provider_selection_adapter import ProviderSelectionAdapter

        provider_registry_service = c.get(ProviderRegistryService)
        return ProviderSelectionAdapter(provider_registry_service)

    container.register_singleton(ProviderSelectionPort, create_provider_selection_adapter)

    # Register path resolution port adapter
    from orb.domain.base.ports.path_resolution_port import PathResolutionPort
    from orb.infrastructure.adapters.path_resolution_adapter import PathResolutionAdapter

    container.register_singleton(PathResolutionPort, lambda c: PathResolutionAdapter())

    # Register in-memory cache service as CacheServicePort implementation.
    # The handler (SyncAndGetRequestHandler) calls only the sync convenience methods
    # (get_cached_request / cache_request / is_caching_enabled).
    # TODO: replace with a config-driven implementation (Redis etc.) when needed.
    from orb.application.ports.cache_service_port import CacheServicePort
    from orb.infrastructure.caching.in_memory_cache_service import InMemoryCacheService

    container.register_singleton(CacheServicePort, lambda _: InMemoryCacheService())

    # Register console port adapter
    from orb.domain.base.ports.console_port import ConsolePort
    from orb.infrastructure.adapters.console_adapter import RichConsoleAdapter

    container.register_singleton(ConsolePort, lambda c: RichConsoleAdapter())

    # Register TemplateDTOFactory as the TemplateDTOFactoryPort implementation.
    # GetTemplateHandler (application layer) injects TemplateDTOFactoryPort to convert
    # domain templates to TemplateDTOs without importing infrastructure directly.
    from orb.application.ports.template_dto_factory_port import TemplateDTOFactoryPort
    from orb.infrastructure.template.factories import TemplateDTOFactory

    container.register_singleton(TemplateDTOFactoryPort, lambda c: TemplateDTOFactory())

    # Register system info port adapter
    from orb.application.ports.system_info_port import SystemInfoPort
    from orb.infrastructure.adapters.system_info_adapter import PsutilSystemInfoAdapter

    container.register_singleton(SystemInfoPort, lambda _: PsutilSystemInfoAdapter())

    # Register TokenDenylistPort with an in-process InMemoryTokenDenylist as the
    # default implementation.  Production deployments that require a shared
    # denylist (e.g. Redis) should override this registration after bootstrap.
    from orb.infrastructure.auth.token_denylist import InMemoryTokenDenylist, TokenDenylistPort

    container.register_singleton(TokenDenylistPort, lambda _: InMemoryTokenDenylist())

    # Telemetry read-back defaults to adapters that report "no backend configured".
    # A deployment with a log, trace or metrics store overrides these registrations.
    from orb.domain.base.ports.telemetry_read_ports import (
        LogReadPort,
        MetricsReadPort,
        TraceReadPort,
    )
    from orb.infrastructure.observability.null_read_adapters import (
        NullLogReadAdapter,
        NullMetricsReadAdapter,
        NullTraceReadAdapter,
    )

    container.register_singleton(LogReadPort, lambda _: NullLogReadAdapter())
    container.register_singleton(TraceReadPort, lambda _: NullTraceReadAdapter())
    container.register_singleton(MetricsReadPort, lambda _: NullMetricsReadAdapter())

    # Register response formatting service
    from orb.application.ports.scheduler_port import SchedulerPort
    from orb.interface.response_formatting_service import ResponseFormattingService

    container.register_singleton(
        ResponseFormattingService,
        lambda c: ResponseFormattingService(c.get(SchedulerPort)),
    )

    from orb.interface.format_selection import FormatSelector

    container.register_singleton(FormatSelector, _build_format_selector)
