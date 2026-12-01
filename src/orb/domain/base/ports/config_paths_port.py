"""Focused port for configuration-derived file and directory paths."""

from abc import ABC, abstractmethod


class ConfigPathsPort(ABC):
    """Port for paths derived from the loaded configuration.

    Distinct from PathResolutionPort, which resolves platform directories
    without a loaded configuration.
    """

    @abstractmethod
    def get_cache_dir(self) -> str:
        """Get cache directory path."""

    @abstractmethod
    def get_work_dir(self) -> str:
        """Get work directory path."""

    @abstractmethod
    def get_config_dir(self) -> str:
        """Get configuration directory path."""

    @abstractmethod
    def get_log_dir(self) -> str:
        """Get log directory path."""

    @abstractmethod
    def get_config_file_path(self) -> str:
        """Get the config file path."""

    def resolve_file(self, path: str, filename: str = "", explicit_path: str | None = None) -> str:
        """Resolve a file path relative to configuration."""
        return path

    def get_loaded_config_file(self) -> str | None:
        """Get the path of the loaded configuration file, or None if not loaded from a file."""
        return None

    def get_root_dir(self) -> str:
        """Get the root directory path."""
        return ""

    def get_scripts_dir(self) -> str:
        """Get the scripts directory path."""
        return ""
