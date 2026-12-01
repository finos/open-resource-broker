"""Focused port for generic configuration key/value access."""

from abc import ABC, abstractmethod
from typing import Any


class ConfigValuePort(ABC):
    """Port for reading and writing configuration values by key."""

    @abstractmethod
    def get_configuration_sources(self) -> dict[str, Any]:
        """Get configuration source information."""

    @abstractmethod
    def set_configuration_value(self, key: str, value: Any) -> None:
        """Set configuration value."""

    @abstractmethod
    def get_configuration_value(self, key: str, default: Any = None) -> Any:
        """Get configuration value."""

    def get(self, key: str, default: Any = None) -> Any:
        """Get configuration value by key."""
        return self.get_configuration_value(key, default)

    def get_typed(self, key: str, expected_type: type, default: Any = None) -> Any:  # pyright: ignore[reportUnusedParameter]
        """Get typed configuration value."""
        return self.get_configuration_value(key, default)

    def get_typed_with_defaults(self, key: str, expected_type: type, default: Any = None) -> Any:  # pyright: ignore[reportUnusedParameter]
        """Get typed configuration value with defaults."""
        return self.get_configuration_value(key, default)

    def get_raw_config(self) -> dict[str, Any]:
        """Return the raw on-disk configuration dict before Pydantic hydration.

        Concrete adapters should override this to expose the underlying
        config manager's raw dict.  The default returns an empty dict so
        callers that only need the public interface don't break.
        """
        return {}

    @property
    def app_config(self) -> Any:
        """Get the full application configuration."""
        return None
