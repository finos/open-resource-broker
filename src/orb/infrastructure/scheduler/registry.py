"""Scheduler Registry - Registry pattern for scheduler strategy factories."""

from typing import Any, Callable, ClassVar

from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.logging.logger import get_logger
from orb.infrastructure.registry.base_registry import BaseRegistration, BaseRegistry, RegistryMode

logger = get_logger(__name__)


class UnsupportedSchedulerError(Exception):
    """Exception raised when an unsupported scheduler type is requested."""


class SchedulerRegistration(BaseRegistration):
    """Scheduler registration container."""

    def __init__(
        self,
        scheduler_type: str,
        strategy_factory: Callable,
        config_factory: Callable,
        strategy_class: type | None = None,
    ) -> None:
        """Initialize the instance."""
        super().__init__(scheduler_type, strategy_factory, config_factory)
        self.scheduler_type = scheduler_type
        self.strategy_class = strategy_class


class SchedulerRegistry(BaseRegistry):
    """
    Registry for scheduler strategy factories.

    Uses SINGLE_CHOICE mode - only one scheduler strategy at a time.
    Thread-safe singleton implementation using integrated BaseRegistry.
    """

    _SCHEDULER_METADATA: ClassVar[dict[str, dict[str, str]]] = {
        "default": {"display_name": "Default", "description": "Standalone usage"},
        "hostfactory": {
            "display_name": "IBM Spectrum Symphony (host factory)",
            "description": "IBM Spectrum Symphony integration",
        },
        "slurm": {
            "display_name": "Slurm Workload Manager",
            "description": "SLURM workload manager integration",
        },
    }

    _SCHEDULER_EXTRA_CONFIG: ClassVar[dict[str, dict[str, str]]] = {
        "hostfactory": {"config_root": "$ORB_CONFIG_DIR"},
        "slurm": {"config_root": "$SLURM_ORB_CONFIG_DIR"},
    }

    # Grid schedulers that consume ORB through the default scheduler's native
    # API rather than a dedicated scheduler strategy of their own. Declared
    # here, on the scheduler they integrate through, so anything that needs
    # the full list of integrations ORB supports (docs, issue templates) can
    # read it instead of hardcoding it.
    _SCHEDULER_INTEGRATIONS: ClassVar[dict[str, tuple[str, ...]]] = {
        "default": ("HTC-Grid", "OpenGRIS Scaler"),
    }

    def __init__(self) -> None:
        # Scheduler is SINGLE_CHOICE - only one scheduler strategy at a time
        super().__init__(mode=RegistryMode.SINGLE_CHOICE)

    def get_display_metadata(self, scheduler_type: str) -> dict[str, str]:
        """Return display_name and description for a registered scheduler type.

        Falls back to type name as display_name if not in metadata map.
        """
        return self._SCHEDULER_METADATA.get(
            scheduler_type,
            {"display_name": scheduler_type, "description": f"{scheduler_type} scheduler"},
        )

    def get_integrations(self, scheduler_type: str) -> tuple[str, ...]:
        """Return the names of third-party integrations that use *scheduler_type*.

        Empty tuple when the scheduler type has no declared integrations
        (the common case).
        """
        return self._SCHEDULER_INTEGRATIONS.get(scheduler_type, ())

    def get_extra_config_for_type(self, scheduler_type: str) -> dict[str, str]:
        """Return extra config keys to inject under scheduler config for this type.

        Returns empty dict for types with no extra config (e.g. 'default').
        """
        return self._SCHEDULER_EXTRA_CONFIG.get(scheduler_type, {})

    def register(
        self,
        type_name: str,
        strategy_factory: Callable,
        config_factory: Callable,
        **kwargs,
    ) -> None:
        """Register scheduler strategy factory - implements abstract method."""
        try:
            self.register_type(type_name, strategy_factory, config_factory, **kwargs)
        except ValueError as e:
            raise ConfigurationError(str(e))

    def create_strategy(self, type_name: str, config: Any) -> Any:
        """Create scheduler strategy - implements abstract method."""
        try:
            return self.create_strategy_by_type(type_name, config)
        except ValueError as e:
            raise UnsupportedSchedulerError(str(e))

    def ensure_type_registered(self, scheduler_type: str) -> None:
        """Ensure scheduler type is registered."""
        if not self.is_registered(scheduler_type):
            raise ValueError(f"Scheduler type '{scheduler_type}' not registered")

    def get_strategy_class(self, scheduler_type: str) -> type:
        """Get strategy class without instantiating it.

        Useful for calling classmethods before app initialization.
        """
        registration = self._get_type_registration(scheduler_type)
        assert isinstance(  # noqa: S101  # type-narrowing only; _get_type_registration always returns this type
            registration, SchedulerRegistration
        )
        if registration.strategy_class is None:
            raise ValueError(f"No strategy class registered for scheduler type: {scheduler_type}")
        return registration.strategy_class

    def _create_registration(
        self,
        type_name: str,
        strategy_factory: Callable,
        config_factory: Callable,
        **additional_factories,
    ) -> BaseRegistration:
        """Create scheduler-specific registration."""
        strategy_class = additional_factories.pop("strategy_class", None)
        return SchedulerRegistration(
            type_name, strategy_factory, config_factory, strategy_class=strategy_class
        )

    @staticmethod
    def _deep_merge(base: dict, update: dict) -> None:
        """Recursively merge update into base; arrays are replaced wholesale."""
        for key, value in update.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                SchedulerRegistry._deep_merge(base[key], value)
            else:
                base[key] = value

    def collect_defaults(self) -> dict:
        """Collect and merge defaults contributed by all registered scheduler strategies."""
        merged: dict = {}
        for reg in self._type_registrations.values():
            if isinstance(reg, SchedulerRegistration) and reg.strategy_class is not None:
                try:
                    defaults = reg.strategy_class.get_defaults_config()
                    if defaults:
                        self._deep_merge(merged, defaults)
                except Exception as exc:
                    # One strategy's defaults loader is allowed to fail
                    # without breaking the merge for the others. Log so
                    # the bad strategy is observable.
                    logger.warning(
                        "Skipped defaults from %s: %s",
                        getattr(reg.strategy_class, "__name__", reg),
                        exc,
                    )
        return merged


# Global singleton instance
_scheduler_registry_instance: SchedulerRegistry | None = None


def get_scheduler_registry() -> SchedulerRegistry:
    """Get the singleton scheduler registry instance."""
    global _scheduler_registry_instance
    if _scheduler_registry_instance is None:
        _scheduler_registry_instance = SchedulerRegistry()  # type: ignore[assignment]  # assigns BaseRegistry to a name declared SchedulerRegistry | None
    return _scheduler_registry_instance  # type: ignore[return-value]  # returns SchedulerRegistry | None where the declared type is SchedulerRegistry
