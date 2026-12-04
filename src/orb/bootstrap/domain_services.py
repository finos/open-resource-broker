"""Domain services registration for dependency injection container."""

from orb.application.ports.scheduler_port import SchedulerPort
from orb.application.services.deadline_release_service import DeadlineReleaseService
from orb.application.services.deprovisioning_orchestrator import DeprovisioningOrchestrator
from orb.application.services.machine_grouping_service import MachineGroupingService
from orb.application.services.provider_validation_service import ProviderValidationService
from orb.application.services.request_status_service import RequestStatusService
from orb.domain.base import UnitOfWorkFactory
from orb.domain.base.configuration_service import DomainConfigurationService
from orb.domain.base.ports import ConfigSectionsPort, ProviderConfigPort
from orb.domain.base.ports.event_publisher_port import EventPublisherPort
from orb.domain.base.ports.logging_port import LoggingPort
from orb.domain.base.ports.provider_selection_port import ProviderSelectionPort
from orb.domain.services.filter_service import FilterService
from orb.domain.services.generic_filter_service import GenericFilterService
from orb.domain.services.template_validation_domain_service import TemplateValidationDomainService
from orb.domain.services.timestamp_service import TimestampService
from orb.infrastructure.di.container import DIContainer
from orb.infrastructure.services.iso_timestamp_service import ISOTimestampService
from orb.infrastructure.services.machine_filter_service import MachineFilterService


def register_domain_services(container: DIContainer) -> None:
    """Register domain services in the DI container."""

    # Template validation domain service - lazy initialization
    def create_template_validation_service(c):
        service = TemplateValidationDomainService()
        # Inject dependencies after creation
        config = c.get(ProviderConfigPort)
        logger = c.get(LoggingPort)
        service.inject_dependencies(config, logger)
        return service

    container.register_singleton(
        TemplateValidationDomainService, create_template_validation_service
    )

    # Timestamp service
    container.register_singleton(TimestampService, lambda c: ISOTimestampService())

    # Filter service
    container.register_singleton(FilterService, lambda c: MachineFilterService())

    # Generic filter service
    container.register_singleton(GenericFilterService, lambda c: GenericFilterService())

    # Machine grouping service (SRP refactoring)
    def create_machine_grouping_service(c):
        return MachineGroupingService(
            uow_factory=c.get(UnitOfWorkFactory),
            logger=c.get(LoggingPort),
            provider_selection_port=c.get(ProviderSelectionPort),
        )

    container.register_singleton(MachineGroupingService, create_machine_grouping_service)

    # Deprovisioning orchestrator (SRP refactoring)
    def create_deprovisioning_orchestrator(c):
        from orb.infrastructure.di.buses import QueryBus

        return DeprovisioningOrchestrator(
            uow_factory=c.get(UnitOfWorkFactory),
            logger=c.get(LoggingPort),
            query_bus=c.get(QueryBus),
            provider_selection_port=c.get(ProviderSelectionPort),
            scheduler=c.get(SchedulerPort),
            config_manager=c.get(ProviderConfigPort),
        )

    container.register_singleton(DeprovisioningOrchestrator, create_deprovisioning_orchestrator)

    # Request status service (shared by the sync command handler)
    def create_request_status_service(c):
        from orb.domain.request.fulfilment_state_machine import FulfilmentStateMachine

        return RequestStatusService(
            uow_factory=c.get(UnitOfWorkFactory),
            logger=c.get(LoggingPort),
            state_machine=c.get(FulfilmentStateMachine),
            event_publisher=c.get(EventPublisherPort),
            deadline_release=c.get_optional(DeadlineReleaseService),
        )

    container.register_singleton(RequestStatusService, create_request_status_service)

    # Provider validation service
    # Per-request validation is delegated to ProviderSelectionPort.validate_template_requirements,
    # which is already provider-agnostic.  A static validator is not wired at boot time so that
    # any registered provider can supply its own validator when selected.
    def create_provider_validation_service(c):
        return ProviderValidationService(
            logger=c.get(LoggingPort),
            provider_selection_port=c.get(ProviderSelectionPort),
        )

    container.register_singleton(ProviderValidationService, create_provider_validation_service)

    # Domain configuration service — translates raw config dicts into typed domain values
    container.register_singleton(
        DomainConfigurationService,
        lambda c: DomainConfigurationService(c.get(ConfigSectionsPort)),
    )
