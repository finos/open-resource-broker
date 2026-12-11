from __future__ import annotations

from orb.domain.base.clock import Clock
from orb.domain.base.ports import ProviderConfigPort
from orb.domain.base.ports.logging_port import LoggingPort
from orb.domain.base.ports.provider_selection_port import ProviderSelectionPort
from orb.infrastructure.di.buses import CommandBus, QueryBus
from orb.infrastructure.di.container import DIContainer


def register_orchestrators(container: DIContainer) -> None:
    """Register all orchestrators with the DI container."""
    from orb.application.services.orchestration.acquire_machines import AcquireMachinesOrchestrator
    from orb.application.services.orchestration.cancel_request import CancelRequestOrchestrator
    from orb.application.services.orchestration.confirm_terminated import (
        ConfirmTerminatedOrchestrator,
    )
    from orb.application.services.orchestration.create_template import CreateTemplateOrchestrator
    from orb.application.services.orchestration.delete_template import DeleteTemplateOrchestrator
    from orb.application.services.orchestration.get_machine import GetMachineOrchestrator
    from orb.application.services.orchestration.get_machine_metrics import (
        GetMachineMetricsOrchestrator,
    )
    from orb.application.services.orchestration.get_provider_config import (
        GetProviderConfigOrchestrator,
    )
    from orb.application.services.orchestration.get_provider_health import (
        GetProviderHealthOrchestrator,
    )
    from orb.application.services.orchestration.get_provider_metrics import (
        GetProviderMetricsOrchestrator,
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
    from orb.application.services.orchestration.get_scheduler_config import (
        GetSchedulerConfigOrchestrator,
    )
    from orb.application.services.orchestration.get_storage_config import (
        GetStorageConfigOrchestrator,
    )
    from orb.application.services.orchestration.get_template import GetTemplateOrchestrator
    from orb.application.services.orchestration.list_machines import ListMachinesOrchestrator
    from orb.application.services.orchestration.list_providers import ListProvidersOrchestrator
    from orb.application.services.orchestration.list_reclaimed_machines import (
        ListReclaimedMachinesOrchestrator,
    )
    from orb.application.services.orchestration.list_requests import ListRequestsOrchestrator
    from orb.application.services.orchestration.list_return_requests import (
        ListReturnRequestsOrchestrator,
    )
    from orb.application.services.orchestration.list_scheduler_strategies import (
        ListSchedulerStrategiesOrchestrator,
    )
    from orb.application.services.orchestration.list_storage_strategies import (
        ListStorageStrategiesOrchestrator,
    )
    from orb.application.services.orchestration.list_templates import ListTemplatesOrchestrator
    from orb.application.services.orchestration.refresh_templates import (
        RefreshTemplatesOrchestrator,
    )
    from orb.application.services.orchestration.return_machines import ReturnMachinesOrchestrator
    from orb.application.services.orchestration.start_machines import StartMachinesOrchestrator
    from orb.application.services.orchestration.stop_machines import StopMachinesOrchestrator
    from orb.application.services.orchestration.sync_machine import SyncMachineOrchestrator
    from orb.application.services.orchestration.update_template import UpdateTemplateOrchestrator
    from orb.application.services.orchestration.validate_template import (
        ValidateTemplateOrchestrator,
    )
    from orb.application.services.orchestration.watch_request_status import (
        WatchRequestStatusOrchestrator,
    )

    if not container.is_registered(AcquireMachinesOrchestrator):
        container.register_singleton(
            AcquireMachinesOrchestrator,
            lambda c: AcquireMachinesOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
                clock=c.get_optional(Clock),
            ),
        )
    if not container.is_registered(GetRequestStatusOrchestrator):
        container.register_singleton(
            GetRequestStatusOrchestrator,
            lambda c: GetRequestStatusOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
                clock=c.get_optional(Clock),
            ),
        )
    if not container.is_registered(ListRequestsOrchestrator):
        container.register_singleton(
            ListRequestsOrchestrator,
            lambda c: ListRequestsOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(ReturnMachinesOrchestrator):
        container.register_singleton(
            ReturnMachinesOrchestrator,
            lambda c: ReturnMachinesOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
                clock=c.get_optional(Clock),
            ),
        )
    if not container.is_registered(CancelRequestOrchestrator):
        container.register_singleton(
            CancelRequestOrchestrator,
            lambda c: CancelRequestOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                return_orchestrator=c.get(ReturnMachinesOrchestrator),
                logger=c.get(LoggingPort),
                provider_selection_port=c.get(ProviderSelectionPort),
            ),
        )
    if not container.is_registered(ConfirmTerminatedOrchestrator):
        from orb.application.services.provider_registry_service import ProviderRegistryService
        from orb.domain.base import UnitOfWorkFactory

        container.register_singleton(
            ConfirmTerminatedOrchestrator,
            lambda c: ConfirmTerminatedOrchestrator(
                command_bus=c.get(CommandBus),
                uow_factory=c.get(UnitOfWorkFactory),
                provider_registry_service=c.get(ProviderRegistryService),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(ListMachinesOrchestrator):
        container.register_singleton(
            ListMachinesOrchestrator,
            lambda c: ListMachinesOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(GetMachineOrchestrator):
        container.register_singleton(
            GetMachineOrchestrator,
            lambda c: GetMachineOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(GetMachineMetricsOrchestrator):
        container.register_singleton(
            GetMachineMetricsOrchestrator,
            lambda c: GetMachineMetricsOrchestrator(
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(GetProvisioningStatsOrchestrator):
        container.register_singleton(
            GetProvisioningStatsOrchestrator,
            lambda c: GetProvisioningStatsOrchestrator(
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(GetRequestCorrelationOrchestrator):
        container.register_singleton(
            GetRequestCorrelationOrchestrator,
            lambda c: GetRequestCorrelationOrchestrator(
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(SyncMachineOrchestrator):
        from orb.application.services.machine_sync_service import MachineSyncService
        from orb.domain.base import UnitOfWorkFactory

        container.register_singleton(
            SyncMachineOrchestrator,
            lambda c: SyncMachineOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                uow_factory=c.get(UnitOfWorkFactory),
                machine_sync_service=c.get(MachineSyncService),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(ListTemplatesOrchestrator):
        container.register_singleton(
            ListTemplatesOrchestrator,
            lambda c: ListTemplatesOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(ListReturnRequestsOrchestrator):
        container.register_singleton(
            ListReturnRequestsOrchestrator,
            lambda c: ListReturnRequestsOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(ListReclaimedMachinesOrchestrator):
        container.register_singleton(
            ListReclaimedMachinesOrchestrator,
            lambda c: ListReclaimedMachinesOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(GetTemplateOrchestrator):
        container.register_singleton(
            GetTemplateOrchestrator,
            lambda c: GetTemplateOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(CreateTemplateOrchestrator):
        container.register_singleton(
            CreateTemplateOrchestrator,
            lambda c: CreateTemplateOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(UpdateTemplateOrchestrator):
        container.register_singleton(
            UpdateTemplateOrchestrator,
            lambda c: UpdateTemplateOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(DeleteTemplateOrchestrator):
        container.register_singleton(
            DeleteTemplateOrchestrator,
            lambda c: DeleteTemplateOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(ValidateTemplateOrchestrator):
        container.register_singleton(
            ValidateTemplateOrchestrator,
            lambda c: ValidateTemplateOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(RefreshTemplatesOrchestrator):
        container.register_singleton(
            RefreshTemplatesOrchestrator,
            lambda c: RefreshTemplatesOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(StopMachinesOrchestrator):
        from orb.application.services.provider_registry_service import ProviderRegistryService

        container.register_singleton(
            StopMachinesOrchestrator,
            lambda c: StopMachinesOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
                provider_registry_service=c.get(ProviderRegistryService),
            ),
        )
    if not container.is_registered(StartMachinesOrchestrator):
        from orb.application.services.provider_registry_service import ProviderRegistryService

        container.register_singleton(
            StartMachinesOrchestrator,
            lambda c: StartMachinesOrchestrator(
                command_bus=c.get(CommandBus),
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
                provider_registry_service=c.get(ProviderRegistryService),
            ),
        )
    if not container.is_registered(GetProviderHealthOrchestrator):
        container.register_singleton(
            GetProviderHealthOrchestrator,
            lambda c: GetProviderHealthOrchestrator(
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(ListProvidersOrchestrator):
        container.register_singleton(
            ListProvidersOrchestrator,
            lambda c: ListProvidersOrchestrator(
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(GetProviderConfigOrchestrator):
        container.register_singleton(
            GetProviderConfigOrchestrator,
            lambda c: GetProviderConfigOrchestrator(
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(GetProviderMetricsOrchestrator):
        container.register_singleton(
            GetProviderMetricsOrchestrator,
            lambda c: GetProviderMetricsOrchestrator(
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(ListSchedulerStrategiesOrchestrator):
        container.register_singleton(
            ListSchedulerStrategiesOrchestrator,
            lambda c: ListSchedulerStrategiesOrchestrator(
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(GetSchedulerConfigOrchestrator):
        container.register_singleton(
            GetSchedulerConfigOrchestrator,
            lambda c: GetSchedulerConfigOrchestrator(
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(ListStorageStrategiesOrchestrator):
        container.register_singleton(
            ListStorageStrategiesOrchestrator,
            lambda c: ListStorageStrategiesOrchestrator(
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(GetStorageConfigOrchestrator):
        container.register_singleton(
            GetStorageConfigOrchestrator,
            lambda c: GetStorageConfigOrchestrator(
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )
    if not container.is_registered(WatchRequestStatusOrchestrator):
        container.register_singleton(
            WatchRequestStatusOrchestrator,
            lambda c: WatchRequestStatusOrchestrator(
                query_bus=c.get(QueryBus),
                logger=c.get(LoggingPort),
            ),
        )

    from orb.application.services.admin.cleanup_database import CleanupDatabaseService
    from orb.application.services.orchestration.dashboard_summary import (
        DashboardSummaryOrchestrator,
    )
    from orb.domain.base import UnitOfWorkFactory
    from orb.domain.base.ports.provider_registry_port import ProviderRegistryPort

    if not container.is_registered(CleanupDatabaseService):
        container.register_singleton(
            CleanupDatabaseService,
            lambda c: CleanupDatabaseService(
                uow_factory=c.get(UnitOfWorkFactory),
                configuration_port=c.get(ProviderConfigPort),
                provider_registry=c.get(ProviderRegistryPort),
                logger=c.get(LoggingPort),
            ),
        )

    if not container.is_registered(DashboardSummaryOrchestrator):
        container.register_singleton(
            DashboardSummaryOrchestrator,
            lambda c: DashboardSummaryOrchestrator(
                uow_factory=c.get(UnitOfWorkFactory),
                logger=c.get(LoggingPort),
                provider_registry=c.get(ProviderRegistryPort),
            ),
        )
