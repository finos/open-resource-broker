"""Repository factory using storage registry pattern.

This factory creates repositories using the storage registry pattern,
maintaining clean separation of concerns:
- Storage Registry: Handles storage strategies only
- Repository Factory: Creates repositories + injects strategies
- Clean Architecture: No repository knowledge in storage layer
"""

from typing import Optional

from orb.application.events.bus.event_bus import EventBus
from orb.config.manager import ConfigurationManager
from orb.domain.base import UnitOfWorkFactory as AbstractUnitOfWorkFactory
from orb.domain.base.domain_interfaces import UnitOfWork
from orb.domain.base.ports import LoggingPort

# Import repository interfaces
from orb.domain.machine.repository import MachineRepository
from orb.domain.request.repository import RequestRepository
from orb.domain.template.repository import TemplateRepository
from orb.infrastructure.di.injectable import injectable
from orb.infrastructure.storage.registry import get_storage_registry


@injectable
class RepositoryFactory:
    """Factory for creating repositories using storage registry pattern."""

    def __init__(
        self,
        config_manager: ConfigurationManager,
        logger: LoggingPort,
        event_bus: Optional[EventBus] = None,
    ) -> None:
        """Initialize factory with configuration."""
        self.config_manager = config_manager
        self.logger = logger
        self.event_bus = event_bus
        self._storage_registry = None

    @property
    def storage_registry(self):
        """Lazy load storage registry."""
        if self._storage_registry is None:
            self._storage_registry = get_storage_registry()
        return self._storage_registry

    def create_machine_repository(self) -> MachineRepository:
        """Create machine repository with injected storage strategy."""
        from orb.infrastructure.storage.repositories.machine_repository import (
            StorageMachineRepository,
        )

        try:
            storage_type = self.config_manager.get_storage_strategy()
            config = self.config_manager.app_config.model_dump()
            storage_strategy = self.storage_registry.create_strategy(
                storage_type, config, entity="machines"
            )
            return StorageMachineRepository(storage_strategy)

        except Exception as e:
            self.logger.error("Failed to create machine repository: %s", e)
            raise

    def create_request_repository(self) -> RequestRepository:
        """Create request repository with injected storage strategy."""
        from orb.infrastructure.storage.repositories.request_repository import (
            StorageRequestRepository,
        )

        try:
            storage_type = self.config_manager.get_storage_strategy()
            config = self.config_manager.app_config.model_dump()
            storage_strategy = self.storage_registry.create_strategy(
                storage_type, config, entity="requests"
            )
            return StorageRequestRepository(storage_strategy, event_publisher=self.event_bus)

        except Exception as e:
            self.logger.error("Failed to create request repository: %s", e)
            raise

    def create_template_repository(self) -> TemplateRepository:
        """Create template repository with injected storage strategy."""
        from orb.infrastructure.storage.repositories.template_repository import (
            StorageTemplateRepository,
        )

        storage_type = self.config_manager.get_storage_strategy()
        config = self.config_manager.app_config.model_dump()
        storage_strategy = self.storage_registry.create_strategy(
            storage_type, config, entity="templates"
        )

        try:
            # Create repository with strategy injection
            return StorageTemplateRepository(storage_strategy)

        except Exception as e:
            self.logger.error("Failed to create template repository: %s", e)
            raise

    def create_unit_of_work(self) -> UnitOfWork:
        """Create unit of work using storage registry."""
        storage_type = self.config_manager.get_storage_strategy()

        try:
            # Use storage registry to create unit of work with config
            return self.storage_registry.create_unit_of_work(storage_type, self.config_manager)  # type: ignore[return-value]  # returns Any | None where the declared type is UnitOfWork

        except Exception as e:
            self.logger.error("Failed to create unit of work: %s", e)
            raise


@injectable
class UnitOfWorkFactory(AbstractUnitOfWorkFactory):
    """Factory for creating unit of work instances."""

    def __init__(self, config_manager: ConfigurationManager, logger: LoggingPort) -> None:
        """Initialize factory with configuration."""
        self.config_manager = config_manager
        self.logger = logger

    @property
    def repository_factory(self):
        """Get repository factory instance."""
        return RepositoryFactory(self.config_manager, self.logger)

    def create(self) -> UnitOfWork:
        """Create unit of work instance."""
        repository_factory = RepositoryFactory(self.config_manager, self.logger)
        return repository_factory.create_unit_of_work()

    def create_unit_of_work(self) -> UnitOfWork:
        """Create unit of work instance (abstract interface implementation)."""
        return self.create()
