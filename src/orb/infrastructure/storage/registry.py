"""Storage Registry - Registry pattern for storage strategy factories."""

from abc import ABC, abstractmethod
from typing import Any, Callable, Optional

from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.logging.logger import get_logger
from orb.infrastructure.registry.base_registry import BaseRegistration, BaseRegistry, RegistryMode

_logger = get_logger(__name__)


class UnsupportedStorageError(Exception):
    """Exception raised when an unsupported storage type is requested."""


class StorageFactoryBase(ABC):
    """Interface for storage factory functions."""

    @abstractmethod
    def create_strategy(self, config: Any) -> Any:
        """Create a storage strategy."""

    @abstractmethod
    def create_config(self, data: dict[str, Any]) -> Any:
        """Create a storage configuration."""


class StorageRegistration(BaseRegistration):
    """Storage-specific registration with unit_of_work_factory."""

    def __init__(
        self,
        type_name: str,
        strategy_factory: Callable,
        config_factory: Callable,
        unit_of_work_factory: Optional[Callable] = None,
        display_name: Optional[str] = None,
        entity_strategy_factory: Optional[Callable] = None,
        migration_url_factory: Optional[Callable] = None,
    ) -> None:
        """Initialize the instance."""
        super().__init__(
            type_name,
            strategy_factory,
            config_factory,
            unit_of_work_factory=unit_of_work_factory,
            entity_strategy_factory=entity_strategy_factory,
            migration_url_factory=migration_url_factory,
        )
        self.unit_of_work_factory = unit_of_work_factory
        self.display_name = display_name


class StorageRegistry(BaseRegistry):
    """
    Registry for storage strategy factories.

    Uses SINGLE_CHOICE mode - only one storage strategy at a time.
    Thread-safe singleton implementation using integrated BaseRegistry.
    """

    def __init__(self) -> None:
        # Storage is SINGLE_CHOICE - only one storage strategy at a time
        super().__init__(mode=RegistryMode.SINGLE_CHOICE)

    def register(
        self,
        storage_type: str,
        strategy_factory: Callable,
        config_factory: Callable,
        unit_of_work_factory: Optional[Callable] = None,
        display_name: Optional[str] = None,
        entity_strategy_factory: Optional[Callable] = None,
        migration_url_factory: Optional[Callable] = None,
    ) -> None:
        """Register storage strategy factory - implements abstract method."""
        self.register_type(
            storage_type,
            strategy_factory,
            config_factory,
            unit_of_work_factory=unit_of_work_factory,
            display_name=display_name,
            entity_strategy_factory=entity_strategy_factory,
            migration_url_factory=migration_url_factory,
        )

    def register_storage(
        self,
        storage_type: str,
        strategy_factory: Callable,
        config_factory: Callable,
        unit_of_work_factory: Optional[Callable] = None,
        display_name: Optional[str] = None,
        entity_strategy_factory: Optional[Callable] = None,
        migration_url_factory: Optional[Callable] = None,
    ) -> None:
        """
        Register a storage type with its factories - backward compatibility method.

        Args:
            storage_type: Type identifier for the storage (e.g., 'json', 'sql', 'dynamodb')
            strategy_factory: Factory function to create storage strategy
            config_factory: Factory function to create storage configuration
            unit_of_work_factory: Optional factory function to create unit of work
            display_name: Optional human-readable name for this storage backend
            entity_strategy_factory: Optional ``(config, entity) -> strategy`` factory for
                backends that store each entity in its own table. Backends without it
                use ``strategy_factory`` for every entity.
            migration_url_factory: Optional ``(config) -> sqlalchemy URL`` factory naming
                the database whose schema ``orb storage migrate`` manages. Only backends
                with an Alembic-managed SQL schema register one.

        Raises:
            ConfigurationError: If storage type is already registered
        """
        if self.is_registered(storage_type):
            _logger.warning(
                "Storage type '%s' is already registered; skipping re-registration.",
                storage_type,
            )
            return
        try:
            self.register(
                storage_type,
                strategy_factory,
                config_factory,
                unit_of_work_factory=unit_of_work_factory,
                display_name=display_name,
                entity_strategy_factory=entity_strategy_factory,
                migration_url_factory=migration_url_factory,
            )
        except ValueError as e:
            raise ConfigurationError(str(e))

    def create_strategy(self, storage_type: str, config: Any, entity: Optional[str] = None) -> Any:
        """
        Create a storage strategy for the given type and configuration - implements abstract method.

        Args:
            storage_type: Type of storage to create
            config: Configuration for the storage strategy
            entity: Entity the strategy will store ("requests", "machines", "templates").
                Used only by backends that registered an ``entity_strategy_factory``;
                every other backend ignores it.

        Returns:
            Storage strategy instance

        Raises:
            UnsupportedStorageError: If storage type is not registered
        """
        try:
            # Ensure type is registered before creating strategy
            self.ensure_type_registered(storage_type)
            if entity is not None:
                entity_factory = self._get_type_registration(storage_type).get_factory(
                    "entity_strategy_factory"
                )
                if entity_factory is not None:
                    return entity_factory(config, entity)
            return self.create_strategy_by_type(storage_type, config)
        except ValueError as e:
            raise UnsupportedStorageError(str(e))

    def create_config(self, storage_type: str, data: dict[str, Any]) -> Any:
        """
        Create a storage configuration for the given type and data.

        Args:
            storage_type: Type of storage
            data: Configuration data dictionary

        Returns:
            Storage configuration instance

        Raises:
            UnsupportedStorageError: If storage type is not registered
        """
        try:
            registration = self._get_type_registration(storage_type)
            config = registration.config_factory(data)
            return config
        except ValueError as e:
            raise UnsupportedStorageError(str(e))
        except Exception as e:
            error_msg = f"Failed to create config for storage type '{storage_type}': {e!s}"
            raise ConfigurationError(error_msg)

    def create_unit_of_work(self, storage_type: str, config: Any) -> Optional[Any]:
        """
        Create a unit of work for the given storage type.

        Args:
            storage_type: Type of storage
            config: Configuration for the unit of work

        Returns:
            Unit of work instance or None if not available
        """
        registration = self._get_type_registration(storage_type)
        uow_factory = getattr(registration, "unit_of_work_factory", None)
        if uow_factory:
            return uow_factory(config)
        return None

    def has_migrations(self, storage_type: str) -> bool:
        """True when *storage_type* is registered with an Alembic-managed SQL schema."""
        if not self.is_registered(storage_type):
            return False
        registration = self._get_type_registration(storage_type)
        return registration.get_factory("migration_url_factory") is not None

    def get_migration_url(self, storage_type: str, config: Any) -> Any:
        """The SQLAlchemy URL of the database *storage_type* stores its data in.

        Args:
            storage_type: A type for which ``has_migrations`` is True
            config: Configuration source passed to the backend's factory

        Raises:
            UnsupportedStorageError: If the type has no migratable SQL schema
        """
        if not self.has_migrations(storage_type):
            raise UnsupportedStorageError(
                f"Storage type '{storage_type}' has no SQL schema to migrate"
            )
        factory = self._get_type_registration(storage_type).get_factory("migration_url_factory")
        return factory(config)  # type: ignore[misc]  # name is bound to None when the optional import fails; guarded before use

    def get_display_name(self, storage_type: str) -> str:
        """Return the human-readable display name for *storage_type*.

        Falls back to the raw type identifier when the backend did not
        register one.
        """
        try:
            registration = self._get_type_registration(storage_type)
        except ValueError:
            _logger.debug(
                "No display name registered for storage type %r; "
                "falling back to the raw identifier.",
                storage_type,
            )
            return storage_type
        if isinstance(registration, StorageRegistration) and registration.display_name:
            return registration.display_name
        return storage_type

    def get_registered_storage_types(self) -> list[str]:
        """Get list of registered storage types - backward compatibility method."""
        return self.get_registered_types()

    def is_storage_registered(self, storage_type: str) -> bool:
        """Check if storage type is registered - backward compatibility method."""
        return self.is_registered(storage_type)

    def ensure_type_registered(self, storage_type: str) -> None:
        """Ensure storage type is registered."""
        if not self.is_registered(storage_type):
            raise UnsupportedStorageError(f"Storage type '{storage_type}' not registered")

    def _create_registration(
        self,
        type_name: str,
        strategy_factory: Callable,
        config_factory: Callable,
        **additional_factories,
    ) -> BaseRegistration:
        """Create storage-specific registration."""
        return StorageRegistration(
            type_name,
            strategy_factory,
            config_factory,
            additional_factories.get("unit_of_work_factory"),
            display_name=additional_factories.get("display_name"),
            entity_strategy_factory=additional_factories.get("entity_strategy_factory"),
            migration_url_factory=additional_factories.get("migration_url_factory"),
        )


def get_storage_registry() -> "StorageRegistry":
    """Get the singleton storage registry instance."""
    return StorageRegistry()  # type: ignore[return-value]  # returns BaseRegistry where the declared type is StorageRegistry


def reset_storage_registry() -> None:
    """Reset the storage registry for testing purposes."""
    registry = get_storage_registry()
    registry.clear_registrations()
