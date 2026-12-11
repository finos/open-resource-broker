"""Registration of CLI handler classes in the dependency injection container.

Each ``register_<group>_handlers`` function registers the handler classes of one
command group. They are called lazily by :func:`orb.cli.registry.bind` on the
current container, so a command only pays for the group it runs, and each is
safe to call repeatedly: a class that is already registered is left alone.

Collaborators are resolved when a handler class is first built. A collaborator
that the handler only reaches inside a guarded block is passed as a provider
(``Callable[[], T]``) instead, so a failure to resolve it surfaces at the same
place it always did.
"""

from __future__ import annotations

from typing import Any, Callable, TypeVar

from orb.domain.base.ports import (
    ConfigLifecyclePort,
    ConfigPathsPort,
    ConfigValuePort,
    ProviderConfigPort,
)

T = TypeVar("T")


def _register(container: Any, cls: type[T], factory: Callable[[Any], T]) -> None:
    """Register ``cls`` as a singleton built by ``factory`` unless already registered."""
    if not container.is_registered(cls):
        container.register_singleton(cls, factory)


def register_request_handlers(container: Any) -> None:
    """Register the request command and query handler classes."""
    from orb.application.ports.query_bus_port import QueryBusPort
    from orb.application.ports.scheduler_port import SchedulerPort
    from orb.application.services.orchestration.acquire_machines import AcquireMachinesOrchestrator
    from orb.application.services.orchestration.cancel_request import CancelRequestOrchestrator
    from orb.application.services.orchestration.confirm_terminated import (
        ConfirmTerminatedOrchestrator,
    )
    from orb.application.services.orchestration.get_provisioning_stats import (
        GetProvisioningStatsOrchestrator,
    )
    from orb.application.services.orchestration.get_request_correlation import (
        GetRequestCorrelationOrchestrator,
    )
    from orb.application.services.orchestration.get_request_status import (
        GetRequestStatusOrchestrator,
    )
    from orb.application.services.orchestration.list_reclaimed_machines import (
        ListReclaimedMachinesOrchestrator,
    )
    from orb.application.services.orchestration.list_requests import ListRequestsOrchestrator
    from orb.application.services.orchestration.list_return_requests import (
        ListReturnRequestsOrchestrator,
    )
    from orb.application.services.orchestration.return_machines import ReturnMachinesOrchestrator
    from orb.application.services.orchestration.watch_request_status import (
        WatchRequestStatusOrchestrator,
    )
    from orb.domain.base import UnitOfWorkFactory
    from orb.interface.request_command_handlers import RequestWriteHandlers
    from orb.interface.request_query_handlers import RequestReadHandlers
    from orb.interface.response_formatting_service import ResponseFormattingService

    _register(
        container,
        RequestWriteHandlers,
        lambda c: RequestWriteHandlers(
            acquire_orchestrator=c.get(AcquireMachinesOrchestrator),
            return_orchestrator=c.get(ReturnMachinesOrchestrator),
            cancel_orchestrator=c.get(CancelRequestOrchestrator),
            confirm_orchestrator=c.get(ConfirmTerminatedOrchestrator),
            uow_factory=c.get(UnitOfWorkFactory),
            formatter=c.get(ResponseFormattingService),
            scheduler=c.get(SchedulerPort),
        ),
    )
    _register(
        container,
        RequestReadHandlers,
        lambda c: RequestReadHandlers(
            status_orchestrator=c.get(GetRequestStatusOrchestrator),
            list_requests_orchestrator=c.get(ListRequestsOrchestrator),
            list_return_requests_orchestrator=c.get(ListReturnRequestsOrchestrator),
            reclaimed_orchestrator=c.get(ListReclaimedMachinesOrchestrator),
            watch_orchestrator=c.get(WatchRequestStatusOrchestrator),
            stats_orchestrator=c.get(GetProvisioningStatsOrchestrator),
            correlation_orchestrator=c.get(GetRequestCorrelationOrchestrator),
            query_bus=c.get(QueryBusPort),
            formatter=c.get(ResponseFormattingService),
            scheduler=c.get(SchedulerPort),
        ),
    )


def register_machine_handlers(container: Any) -> None:
    """Register the machine handler class."""
    from orb.application.ports.query_bus_port import QueryBusPort
    from orb.application.services.orchestration.get_machine import GetMachineOrchestrator
    from orb.application.services.orchestration.list_machines import ListMachinesOrchestrator
    from orb.application.services.orchestration.start_machines import StartMachinesOrchestrator
    from orb.application.services.orchestration.stop_machines import StopMachinesOrchestrator
    from orb.interface.machine_command_handlers import MachineHandlers
    from orb.interface.response_formatting_service import ResponseFormattingService

    _register(
        container,
        MachineHandlers,
        lambda c: MachineHandlers(
            list_orchestrator=c.get(ListMachinesOrchestrator),
            get_orchestrator=c.get(GetMachineOrchestrator),
            stop_orchestrator=c.get(StopMachinesOrchestrator),
            start_orchestrator=c.get(StartMachinesOrchestrator),
            query_bus=c.get(QueryBusPort),
            formatter=c.get(ResponseFormattingService),
        ),
    )


def register_template_handlers(container: Any) -> None:
    """Register the template handler classes, including ``templates generate``."""
    from orb.application.ports.query_bus_port import QueryBusPort
    from orb.application.services.orchestration.create_template import CreateTemplateOrchestrator
    from orb.application.services.orchestration.delete_template import DeleteTemplateOrchestrator
    from orb.application.services.orchestration.get_template import GetTemplateOrchestrator
    from orb.application.services.orchestration.list_templates import ListTemplatesOrchestrator
    from orb.application.services.orchestration.refresh_templates import (
        RefreshTemplatesOrchestrator,
    )
    from orb.application.services.orchestration.update_template import UpdateTemplateOrchestrator
    from orb.application.services.orchestration.validate_template import (
        ValidateTemplateOrchestrator,
    )
    from orb.application.services.template_generation_service import TemplateGenerationService
    from orb.domain.base.ports.console_port import ConsolePort
    from orb.interface.response_formatting_service import ResponseFormattingService
    from orb.interface.template_command_handlers import (
        TemplateReadHandlers,
        TemplateWriteHandlers,
    )
    from orb.interface.templates_generate_handler import TemplatesGenerateHandler

    _register(
        container,
        TemplateReadHandlers,
        lambda c: TemplateReadHandlers(
            list_orchestrator=c.get(ListTemplatesOrchestrator),
            get_orchestrator=c.get(GetTemplateOrchestrator),
            validate_orchestrator=c.get(ValidateTemplateOrchestrator),
            query_bus=c.get(QueryBusPort),
            formatter=c.get(ResponseFormattingService),
            console_provider=lambda: c.get(ConsolePort),
        ),
    )
    _register(
        container,
        TemplateWriteHandlers,
        lambda c: TemplateWriteHandlers(
            create_orchestrator=c.get(CreateTemplateOrchestrator),
            update_orchestrator=c.get(UpdateTemplateOrchestrator),
            delete_orchestrator=c.get(DeleteTemplateOrchestrator),
            refresh_orchestrator=c.get(RefreshTemplatesOrchestrator),
            formatter=c.get(ResponseFormattingService),
        ),
    )
    _register(
        container,
        TemplatesGenerateHandler,
        lambda c: TemplatesGenerateHandler(
            template_service_provider=lambda: c.get(TemplateGenerationService),
            console_provider=lambda: c.get(ConsolePort),
        ),
    )


def register_config_handlers(container: Any) -> None:
    """Register the config handler class."""
    from orb.application.ports.command_bus_port import CommandBusPort
    from orb.application.ports.query_bus_port import QueryBusPort
    from orb.interface.config_command_handlers import ConfigHandlers
    from orb.interface.response_formatting_service import ResponseFormattingService

    _register(
        container,
        ConfigHandlers,
        lambda c: ConfigHandlers(
            query_bus=c.get(QueryBusPort),
            command_bus=c.get(CommandBusPort),
            formatter=c.get(ResponseFormattingService),
        ),
    )


def register_scheduler_handlers(container: Any) -> None:
    """Register the scheduler handler class."""
    from orb.application.ports.query_bus_port import QueryBusPort
    from orb.application.services.orchestration.get_scheduler_config import (
        GetSchedulerConfigOrchestrator,
    )
    from orb.application.services.orchestration.list_scheduler_strategies import (
        ListSchedulerStrategiesOrchestrator,
    )
    from orb.interface.response_formatting_service import ResponseFormattingService
    from orb.interface.scheduler_command_handlers import SchedulerHandlers

    _register(
        container,
        SchedulerHandlers,
        lambda c: SchedulerHandlers(
            list_orchestrator=c.get(ListSchedulerStrategiesOrchestrator),
            config_orchestrator=c.get(GetSchedulerConfigOrchestrator),
            query_bus=c.get(QueryBusPort),
            formatter=c.get(ResponseFormattingService),
        ),
    )


def register_storage_transfer_handlers(container: Any) -> None:
    """Register the storage transfer (export, import, backup, restore, wipe, compact) handlers."""
    from orb.domain.base import UnitOfWorkFactory
    from orb.domain.base.event_log import EventLogRepository
    from orb.domain.base.ports import LoggingPort
    from orb.interface.response_formatting_service import ResponseFormattingService
    from orb.interface.storage_transfer_handlers import StorageTransferHandlers

    _register(
        container,
        StorageTransferHandlers,
        lambda c: StorageTransferHandlers(
            uow_factory_provider=lambda: c.get(UnitOfWorkFactory),
            event_log_provider=lambda: c.get(EventLogRepository),
            formatter=c.get(ResponseFormattingService),
            logger_provider=lambda: c.get(LoggingPort),
            config_provider=lambda: c.get(ConfigValuePort),
        ),
    )


def register_storage_handlers(container: Any) -> None:
    """Register the storage handler class."""
    from orb.application.ports.query_bus_port import QueryBusPort
    from orb.application.services.orchestration.get_storage_config import (
        GetStorageConfigOrchestrator,
    )
    from orb.application.services.orchestration.list_storage_strategies import (
        ListStorageStrategiesOrchestrator,
    )
    from orb.config.manager import ConfigurationManager
    from orb.interface.response_formatting_service import ResponseFormattingService
    from orb.interface.storage_command_handlers import StorageHandlers

    _register(
        container,
        StorageHandlers,
        lambda c: StorageHandlers(
            list_orchestrator=c.get(ListStorageStrategiesOrchestrator),
            config_orchestrator=c.get(GetStorageConfigOrchestrator),
            query_bus_provider=lambda: c.get(QueryBusPort),
            config_manager_provider=lambda: c.get(ConfigurationManager),
            formatter=c.get(ResponseFormattingService),
        ),
    )


def _register_releaser(container: Any) -> None:
    """Register the releaser of provider resources cached while init-style commands run."""
    from orb.domain.base.ports.provider_registry_port import ProviderRegistryPort
    from orb.interface.provider_resource_release import ProviderInitResourceReleaser

    _register(
        container,
        ProviderInitResourceReleaser,
        lambda c: ProviderInitResourceReleaser(lambda: c.get(ProviderRegistryPort)),
    )


def _register_health_handler(container: Any) -> None:
    """Register the health check handler; every collaborator is resolved at its check."""
    from orb.application.ports.scheduler_port import SchedulerPort
    from orb.application.services.provider_registry_service import ProviderRegistryService
    from orb.domain.base.ports.console_port import ConsolePort
    from orb.domain.base.ports.health_check_port import HealthCheckPort
    from orb.domain.template.repository import TemplateRepository
    from orb.interface.health_command_handler import HealthHandlers

    _register(
        container,
        HealthHandlers,
        lambda c: HealthHandlers(
            scheduler_provider=lambda: c.get(SchedulerPort),
            config_provider=lambda: c.get(ConfigPathsPort),
            provider_config_provider=lambda: c.get(ProviderConfigPort),
            health_check_provider=lambda: c.get(HealthCheckPort),
            template_repository_provider=lambda: c.get(TemplateRepository),
            registry_provider=lambda: c.get(ProviderRegistryService),
            console_provider=lambda: c.get(ConsolePort),
        ),
    )


def _register_provider_config_handler(container: Any) -> None:
    """Register the ``providers add|remove|update|...`` handler class."""
    from orb.application.services.provider_registry_service import ProviderRegistryService
    from orb.config.managers.configuration_manager import ConfigurationManager
    from orb.domain.base.ports import ProviderSelectionPort
    from orb.interface.provider_config_handler import ProviderConfigHandler
    from orb.interface.provider_resource_release import ProviderInitResourceReleaser
    from orb.interface.response_formatting_service import ResponseFormattingService

    _register_releaser(container)
    _register(
        container,
        ProviderConfigHandler,
        lambda c: ProviderConfigHandler(
            selection_provider=lambda: c.get(ProviderSelectionPort),
            formatter_provider=lambda: c.get(ResponseFormattingService),
            registry_provider=lambda: c.get(ProviderRegistryService),
            releaser=c.get(ProviderInitResourceReleaser),
            config_manager_provider=lambda: c.get(ConfigurationManager),
        ),
    )


def register_provider_config_handlers(container: Any) -> None:
    """Register the provider configuration handler class."""
    _register_provider_config_handler(container)


def register_system_handlers(container: Any) -> None:
    """Register the system and provider status handler class and what it delegates to."""
    from orb.application.ports.query_bus_port import QueryBusPort
    from orb.application.services.orchestration.get_provider_config import (
        GetProviderConfigOrchestrator,
    )
    from orb.application.services.orchestration.get_provider_health import (
        GetProviderHealthOrchestrator,
    )
    from orb.application.services.orchestration.get_provider_metrics import (
        GetProviderMetricsOrchestrator,
    )
    from orb.application.services.orchestration.list_providers import ListProvidersOrchestrator
    from orb.application.services.provider_registry_service import ProviderRegistryService
    from orb.domain.base.ports import ProviderSelectionPort
    from orb.interface.health_command_handler import HealthHandlers
    from orb.interface.provider_config_handler import ProviderConfigHandler
    from orb.interface.response_formatting_service import ResponseFormattingService
    from orb.interface.system_command_handlers import SystemHandlers

    _register_health_handler(container)
    _register_provider_config_handler(container)
    _register(
        container,
        SystemHandlers,
        lambda c: SystemHandlers(
            provider_health_orchestrator=c.get(GetProviderHealthOrchestrator),
            list_providers_orchestrator=c.get(ListProvidersOrchestrator),
            provider_config_orchestrator=c.get(GetProviderConfigOrchestrator),
            provider_metrics_orchestrator=c.get(GetProviderMetricsOrchestrator),
            query_bus=c.get(QueryBusPort),
            formatter=c.get(ResponseFormattingService),
            config_port=c.get(ProviderConfigPort),
            selection_port=c.get(ProviderSelectionPort),
            registry_provider=lambda: c.get(ProviderRegistryService),
            health_handler=c.get(HealthHandlers),
            provider_config_handler=c.get(ProviderConfigHandler),
        ),
    )


def register_infrastructure_handlers(container: Any) -> None:
    """Register the infrastructure handler class."""
    from orb.application.services.provider_registry_service import ProviderRegistryService
    from orb.config.managers.configuration_manager import ConfigurationManager
    from orb.domain.base.ports.console_port import ConsolePort
    from orb.domain.base.ports.provider_discovery_port import ProviderDiscoveryPort
    from orb.interface.infrastructure_command_handler import InfrastructureHandlers
    from orb.interface.provider_resource_release import ProviderInitResourceReleaser

    _register_releaser(container)
    _register(
        container,
        InfrastructureHandlers,
        lambda c: InfrastructureHandlers(
            discovery_provider=lambda: c.get(ProviderDiscoveryPort),
            console_provider=lambda: c.get(ConsolePort),
            registry_service=c.get(ProviderRegistryService),
            releaser=c.get(ProviderInitResourceReleaser),
            config_manager_provider=lambda: c.get(ConfigurationManager),
        ),
    )


def register_init_handlers(container: Any) -> None:
    """Register the ``orb init`` handler class."""
    from orb.domain.base.ports.console_port import ConsolePort
    from orb.domain.base.ports.provider_registry_port import ProviderRegistryPort
    from orb.interface.init_command_handler import InitHandlers
    from orb.interface.provider_resource_release import ProviderInitResourceReleaser

    _register_releaser(container)
    _register(
        container,
        InitHandlers,
        lambda c: InitHandlers(
            console=c.get(ConsolePort),
            registry_provider=lambda: c.get(ProviderRegistryPort),
            releaser=c.get(ProviderInitResourceReleaser),
        ),
    )


def register_auth_handlers(container: Any) -> None:
    """Register the ``orb auth`` handler class; the configuration is resolved at its command."""
    from orb.config.managers.configuration_manager import ConfigurationManager
    from orb.interface.auth_command_handlers import AuthHandlers

    _register(
        container,
        AuthHandlers,
        lambda c: AuthHandlers(config_manager_provider=lambda: c.get(ConfigurationManager)),
    )


def register_server_handlers(container: Any) -> None:
    """Register the ``orb server`` handler class; every collaborator is resolved at its command."""
    from orb.application.services.deadline_release_service import DeadlineReleaseService
    from orb.application.services.provisioning_orchestration_service import (
        ProvisioningOrchestrationService,
    )
    from orb.config.managers.configuration_manager import ConfigurationManager
    from orb.interface.format_selection import FormatSelector
    from orb.interface.server_command_handlers import ServerHandlers

    def _build(c: Any) -> ServerHandlers:
        def application_factory() -> Any:
            """Build an Application over the container's own configuration manager."""
            from orb.bootstrap import Application

            return Application(
                config_manager=c.get(ConfigurationManager), skip_validation=True, container=c
            )

        return ServerHandlers(
            config_manager_provider=lambda: c.get(ConfigurationManager),
            config_provider=lambda: c.get(ConfigLifecyclePort),
            format_selector_provider=lambda: c.get(FormatSelector),
            recovery_provider=lambda: c.get(ProvisioningOrchestrationService),
            release_provider=lambda: c.get_optional(DeadlineReleaseService),
            application_factory=application_factory,
        )

    _register(container, ServerHandlers, _build)


def orchestrators_for(container: Any) -> dict[str, Callable[[], Any]]:
    """Map each MCP-exposed catalog key to a thunk resolving its orchestrator from ``container``."""
    from orb.interface.catalog import OPERATION_CATALOG, Interface

    def _thunk(cls: type) -> Callable[[], Any]:
        return lambda: container.get(cls)

    return {
        key: _thunk(entry.orchestrator)
        for key, entry in OPERATION_CATALOG.items()
        if Interface.MCP in entry.exposed_on
    }


def register_mcp_handlers(container: Any) -> None:
    """Register the ``orb mcp serve`` handler class; every collaborator is resolved at its call."""
    from orb.interface.format_selection import FormatSelector
    from orb.interface.mcp.serve_handlers import McpServeHandlers

    def _build(c: Any) -> McpServeHandlers:
        def application_factory() -> Any:
            """Build an Application with the default config."""
            from orb.bootstrap import Application

            return Application(container=c)

        return McpServeHandlers(
            application_factory=application_factory,
            config_provider=lambda: c.get(ConfigValuePort),
            format_selector_provider=lambda: c.get(FormatSelector),
            orchestrators=orchestrators_for(c),
        )

    _register(container, McpServeHandlers, _build)
