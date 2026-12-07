"""Core service registrations for dependency injection."""

from typing import TYPE_CHECKING

from orb.application.ports.scheduler_port import SchedulerPort
from orb.config.managers.configuration_manager import ConfigurationManager
from orb.domain.base.event_log import EventLogRepository
from orb.domain.base.ports import (
    ConfigSectionsPort,
    ConfigValuePort,
    EventPublisherPort,
    LoggingPort,
    ProviderDiscoveryPort,
    StoragePort,
)
from orb.infrastructure.di.buses import CommandBus, QueryBus
from orb.infrastructure.di.container import DIContainer
from orb.providers.base.metrics import NoOpProviderMetrics, OtelProviderMetrics, ProviderMetricsPort

if TYPE_CHECKING:
    from orb.application.events.bus.event_bus import EventBus


def _create_event_log_repository(c: DIContainer) -> EventLogRepository:
    """The event log repository over the configured storage backend."""
    from orb.infrastructure.storage.repositories.event_log_repository import (
        StorageEventLogRepository,
        create_event_log_strategy,
    )

    manager = c.get(ConfigurationManager)
    events = manager.app_config.events
    strategy = create_event_log_strategy(
        manager.get_storage_strategy(), manager.app_config.model_dump()
    )
    return StorageEventLogRepository(
        strategy,
        max_per_subject=events.max_events_per_request,
        retention_days=events.event_retention_days,
    )


def _register_event_log_recorder(c: DIContainer, bus: "EventBus") -> None:
    """Subscribe the event log recorder when events are enabled.

    A backend that cannot hold the log never keeps the application from starting.
    """
    from orb.application.events.handlers.event_log_recorder import (
        RECORDED_EVENT_TYPES,
        EventLogRecorder,
    )

    logger = c.get(LoggingPort)
    if not c.get(ConfigurationManager).app_config.events.enabled:
        return
    try:
        recorder = EventLogRecorder(c.get(EventLogRepository), logger)
    except Exception as e:
        logger.warning("Event log recorder not registered (event log disabled): %s", e)
        return
    for event_type in RECORDED_EVENT_TYPES:
        bus.register_handler(event_type, recorder)


def register_core_services(container: DIContainer) -> None:
    """Register core application services."""

    # ConfigurationManager is now registered earlier in lazy mode
    # Only register it here if not already registered (eager mode)
    if not container.has(ConfigurationManager):

        def create_configuration_manager(c):
            """Build the configuration manager."""
            return ConfigurationManager()  # Uses default config discovery

        container.register_singleton(ConfigurationManager, create_configuration_manager)

    # Register ProviderMetricsPort — OtelProviderMetrics when SDK available and
    # configured; NoOpProviderMetrics otherwise (safe default, no guards needed).
    def create_provider_metrics_port(c: DIContainer) -> ProviderMetricsPort:
        """Build the provider metrics port."""
        import importlib

        try:
            importlib.import_module("opentelemetry.metrics")
            # SDK present; return the OTel-backed implementation.
            # Instruments are acquired lazily so no MeterProvider is required yet.
            return OtelProviderMetrics()
        except ImportError:
            return NoOpProviderMetrics()

    container.register_singleton(ProviderMetricsPort, create_provider_metrics_port)

    # Register factories
    from orb.infrastructure.scheduler.factory import SchedulerStrategyFactory
    from orb.infrastructure.storage.factory import StorageStrategyFactory

    container.register_factory(
        SchedulerStrategyFactory, lambda c: SchedulerStrategyFactory(c.get(ConfigurationManager))
    )
    container.register_factory(
        StorageStrategyFactory, lambda c: StorageStrategyFactory(c.get(ConfigurationManager))
    )

    # Register template format converter

    # Register scheduler strategy
    container.register_factory(SchedulerPort, _create_scheduler_strategy)

    # Register storage strategy
    container.register_factory(StoragePort, _create_storage_strategy)

    # Register provider strategy
    container.register_factory(ProviderDiscoveryPort, _create_provider_strategy)

    # Register EventBus as singleton so all repositories and subscribers share one instance
    from orb.application.events.bus.event_bus import EventBus
    from orb.application.events.handlers.metrics_event_handler import MetricsEventHandler

    def create_event_bus(c: DIContainer) -> EventBus:
        """Build the event bus, register the metrics and logging handlers, and
        import the handlers package so its decorators register."""
        bus = EventBus(logger=c.get(LoggingPort))
        handler = MetricsEventHandler(logger=c.get(LoggingPort))
        bus.register_handler("RequestCreatedEvent", handler)
        bus.register_handler("RequestCompletedEvent", handler)
        bus.register_handler("RequestFailedEvent", handler)
        bus.register_handler("RequestStatusChangedEvent", handler)

        # Register the @event_handler logging handlers. Importing the package
        # runs the decorators; auto-registration binds them to this bus.
        import importlib

        importlib.import_module("orb.application.events.handlers")

        _register_event_log_recorder(c, bus)
        bus.auto_register_handlers(c.get(LoggingPort))

        # Wire SseEventHandler so domain events are pushed to active SSE
        # connections.  Guarded by a try/except so a missing [api] extra
        # or an import failure never prevents the application from starting.
        try:
            import json as _json

            from orb.api.routers.events import sse_event_bus
            from orb.application.events.base.event_handler import EventHandler
            from orb.domain.base.events import DomainEvent

            class _SseEventHandler(EventHandler):
                """Bridge between ORB's synchronous EventBus and the SSE pubsub.

                EventHandler's template-method ``handle()`` calls
                ``process_event()`` as its abstract hook; that's where the
                push to ``sse_event_bus`` lives. Overriding ``handle()``
                directly would skip the surrounding logging / retry /
                error-handling that the base class wraps around each
                handler invocation.
                """

                async def process_event(self, event: DomainEvent) -> None:
                    event_type = getattr(event, "event_type", event.__class__.__name__)
                    try:
                        payload = (
                            _json.loads(event.model_dump_json())
                            if hasattr(event, "model_dump_json")
                            else {}
                        )
                    except Exception:
                        payload = {}
                    await sse_event_bus.publish(event_type, payload)

            _sse_handler = _SseEventHandler()
            for _et in (
                "MachineCreatedEvent",
                "MachineStatusChangedEvent",
                "MachineTerminatedEvent",
                "RequestCreatedEvent",
                "RequestStatusChangedEvent",
                "RequestCompletedEvent",
                "RequestFailedEvent",
                "TemplateCreatedEvent",
                "TemplateUpdatedEvent",
                "TemplateDeletedEvent",
            ):
                bus.register_handler(_et, _sse_handler)
        except ImportError as _sse_err:
            # The [api] extra is optional; without it there is no SSE endpoint to
            # push to. Anything other than a missing module is a real failure and
            # must surface rather than silently disabling live updates.
            c.get(LoggingPort).warning(
                "SseEventHandler not registered with EventBus (SSE push disabled): %s", _sse_err
            )

        return bus

    container.register_singleton(EventBus, create_event_bus)
    container.register_singleton(EventLogRepository, _create_event_log_repository)

    # Register event publisher
    from orb.infrastructure.events.publisher import ConfigurableEventPublisher

    # One shared instance: it owns the ordered delivery chain, backlog cap and
    # drain state, and forwards every published event to the shared EventBus.
    container.register_singleton(
        EventPublisherPort,
        lambda c: ConfigurableEventPublisher(mode="logging", event_bus=c.get(EventBus)),
    )
    container.register_singleton(
        ConfigurableEventPublisher,
        lambda c: c.get(EventPublisherPort),
    )

    # Register command and query buses conditionally based on lazy loading mode
    # If lazy loading is enabled, buses will be registered by CQRS handler discovery
    # If lazy loading is disabled, register them as factories immediately
    if not container.is_lazy_loading_enabled():
        container.register_factory(
            CommandBus,
            lambda c: CommandBus(container=c, logger=c.get(LoggingPort)),
        )
        container.register_factory(
            QueryBus,
            lambda c: QueryBus(container=c, logger=c.get(LoggingPort)),
        )

    # Register native spec service
    def create_native_spec_service(c):
        """Create native spec service."""
        from orb.application.services.native_spec_service import NativeSpecService
        from orb.domain.base.ports.spec_rendering_port import SpecRenderingPort

        return NativeSpecService(
            config_port=c.get(ConfigSectionsPort),
            spec_renderer=c.get(SpecRenderingPort),
            logger=c.get(LoggingPort),
        )

    from orb.application.services.native_spec_service import NativeSpecService
    from orb.domain.base.ports.native_spec_port import NativeSpecPort

    container.register_factory(NativeSpecService, create_native_spec_service)
    # Also register under the domain port so provider code can resolve the
    # native-spec service without importing the concrete application service.
    container.register_factory(NativeSpecPort, create_native_spec_service)


def _create_scheduler_strategy(container: "DIContainer") -> SchedulerPort:
    """Create scheduler strategy using factory."""
    from orb.infrastructure.scheduler.factory import SchedulerStrategyFactory

    factory = container.get(SchedulerStrategyFactory)
    config = container.get(ConfigSectionsPort)
    scheduler_type = config.get_scheduler_strategy()
    return factory.create_strategy(scheduler_type, container)


def _create_storage_strategy(container: "DIContainer") -> StoragePort:
    """Create storage strategy using factory."""
    from orb.infrastructure.storage.factory import StorageStrategyFactory

    factory = container.get(StorageStrategyFactory)
    storage_type = container.get(ConfigSectionsPort).get_storage_strategy()
    return factory.create_strategy(storage_type, container.get(ConfigValuePort))


def _create_provider_strategy(container: "DIContainer") -> ProviderDiscoveryPort:
    """Create provider strategy using registry pattern."""
    from orb.domain.base.ports.logging_port import LoggingPort
    from orb.infrastructure.adapters.provider_discovery_adapter import ProviderDiscoveryAdapter
    from orb.providers.registry import get_provider_registry

    registry = get_provider_registry()
    return ProviderDiscoveryAdapter(registry, logger=container.get(LoggingPort))
