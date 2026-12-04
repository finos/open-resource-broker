"""Focused port for reading named configuration sections."""

from abc import ABC, abstractmethod
from typing import Any


class ConfigSectionsPort(ABC):
    """Port for reading named configuration sections and strategy names."""

    @abstractmethod
    def get_naming_config(self) -> dict[str, Any]:
        """Get naming configuration."""

    @abstractmethod
    def get_request_config(self) -> dict[str, Any]:
        """Get request configuration."""

    @abstractmethod
    def get_template_config(self) -> dict[str, Any]:
        """Get template configuration."""

    @abstractmethod
    def get_storage_config(self) -> dict[str, Any]:
        """Get storage configuration."""

    @abstractmethod
    def get_package_info(self) -> dict[str, Any]:
        """Get package metadata information."""

    @abstractmethod
    def get_events_config(self) -> dict[str, Any]:
        """Get events configuration."""

    @abstractmethod
    def get_logging_config(self) -> dict[str, Any]:
        """Get logging configuration."""

    def get_native_spec_config(self) -> dict[str, Any]:
        """Get native spec configuration.

        Not a domain concern — provider-specific implementations override this.
        Default returns empty config (native spec disabled).
        """
        return {}

    @abstractmethod
    def get_metrics_config(self) -> dict[str, Any]:
        """Get metrics configuration."""

    @abstractmethod
    def get_resource_prefix(self, resource_type: str) -> str:
        """Get resource naming prefix for the given resource type."""

    def get_scheduler_strategy(self) -> str:
        """Get the configured scheduler strategy."""
        return "default"

    def get_storage_strategy(self) -> str:
        """Get the configured storage strategy."""
        return "default"
