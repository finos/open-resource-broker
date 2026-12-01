"""Focused port for configuration lifecycle operations."""

from abc import ABC
from typing import Any


class ConfigLifecyclePort(ABC):
    """Port for reloading, validating, persisting and overriding configuration."""

    def override_scheduler_strategy(self, strategy: str) -> None:  # pyright: ignore[reportUnusedParameter]
        """Override the scheduler strategy."""

    def restore_scheduler_strategy(self) -> None:
        """Restore the original scheduler strategy."""

    def reload(self) -> None:
        """Reload configuration from sources."""

    def validate_configuration(self) -> list[Any]:
        """Validate configuration and return list of errors."""
        return []

    def save_config(self, path: str | None = None) -> str:
        """Persist in-memory raw config to disk. Returns the written path."""
        raise NotImplementedError
