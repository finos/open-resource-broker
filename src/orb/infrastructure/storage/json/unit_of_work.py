"""JSON Unit of Work implementation using simplified repositories."""

import os
from pathlib import Path
from typing import Optional

from orb.infrastructure.logging.logger import get_logger
from orb.infrastructure.storage.base.unit_of_work import BaseUnitOfWork

# Import JSON storage strategy
from orb.infrastructure.storage.json.strategy import JSONStorageStrategy
from orb.infrastructure.storage.json.transaction_scope import JSONTransactionScope

# Import new simplified repositories
from orb.infrastructure.storage.repositories.machine_repository import (
    StorageMachineRepository as MachineRepository,
)
from orb.infrastructure.storage.repositories.request_repository import (
    StorageRequestRepository as RequestRepository,
)
from orb.infrastructure.storage.repositories.template_repository import (
    StorageTemplateRepository as TemplateRepository,
)


class JSONUnitOfWork(BaseUnitOfWork):
    """JSON-based unit of work implementation using simplified repositories.

    Writes made between ``begin`` and ``commit`` are buffered by the three
    strategies and reads inside the unit of work see them. ``rollback`` discards
    them without touching the files; ``commit`` validates every version-checked
    write and then writes, so a conflict writes nothing (see
    ``JSONTransactionScope`` for locking and the residual cross-file risk).
    """

    def __init__(
        self,
        data_dir: str,
        machine_file: str = "machines.json",
        request_file: str = "requests.json",
        template_file: str = "templates.json",
        legacy_template_file: Optional[str] = None,
        create_dirs: bool = True,
        backup_count: int = 5,
        backup_enabled: bool = True,
    ) -> None:
        """
        Initialize JSON unit of work with simplified repositories.

        Args:
            data_dir: Directory for JSON files
            machine_file: Machine data file name
            request_file: Request data file name
            template_file: Template data file name
            legacy_template_file: Legacy template file (optional)
            create_dirs: Whether to create directories
            backup_count: Number of backup files to keep
            backup_enabled: Whether to create backups
        """
        super().__init__()

        self.logger = get_logger(__name__)

        # Ensure data directory exists
        data_path = Path(data_dir)
        if create_dirs and not data_path.exists():
            data_path.mkdir(parents=True, exist_ok=True)
            self.logger.info("Created data directory: %s", data_dir)

        # Try to inject metrics collector from DI container
        metrics = None
        # Don't try to get container during initialization - causes circular dependency
        # Metrics will be injected later if needed

        # Create storage strategies for each repository
        machine_strategy = JSONStorageStrategy(
            file_path=os.path.join(data_dir, machine_file),
            create_dirs=create_dirs,
            entity_type="machines",
            metrics=metrics,
            backup_count=backup_count,
            backup_enabled=backup_enabled,
        )

        request_strategy = JSONStorageStrategy(
            file_path=os.path.join(data_dir, request_file),
            create_dirs=create_dirs,
            entity_type="requests",
            metrics=metrics,
            backup_count=backup_count,
            backup_enabled=backup_enabled,
        )

        template_path = (
            template_file if os.path.isabs(template_file) else os.path.join(data_dir, template_file)
        )
        template_strategy = JSONStorageStrategy(
            file_path=template_path,
            create_dirs=create_dirs,
            entity_type="templates",
            metrics=metrics,
            backup_count=backup_count,
            backup_enabled=backup_enabled,
        )

        # One commit scope for all three strategies
        self._scope = JSONTransactionScope()
        for strategy in (machine_strategy, request_strategy, template_strategy):
            strategy.join_scope(self._scope)

        # Create repositories using simplified implementations
        self.machine_repository = MachineRepository(machine_strategy)
        self.request_repository = RequestRepository(request_strategy)
        self.template_repository = TemplateRepository(template_strategy)

        self.logger.debug(
            "Initialized JSONUnitOfWork with simplified repositories in: %s", data_dir
        )

    @property
    def machines(self):
        """Get machine repository."""
        return self.machine_repository

    @property
    def requests(self):
        """Get request repository."""
        return self.request_repository

    @property
    def templates(self):
        """Get template repository."""
        return self.template_repository

    def _begin_transaction(self) -> None:
        """Start buffering writes on all storage strategies."""
        try:
            self._scope.begin()
            self.logger.debug("Transaction begun on all repositories")
        except Exception as e:
            self.logger.error("Failed to begin transaction: %s", e)
            raise

    def _commit_transaction(self) -> None:
        """Write the buffered changes of all storage strategies."""
        try:
            self._scope.commit()
            self.logger.debug("Transaction committed on all repositories")
        except Exception as e:
            self.logger.error("Failed to commit transaction: %s", e)
            raise

    def _rollback_transaction(self) -> None:
        """Discard the buffered changes of all storage strategies."""
        try:
            self._scope.rollback()
            self.logger.debug("Transaction rolled back on all repositories")
        except Exception as e:
            self.logger.error("Failed to rollback transaction: %s", e)
            raise
