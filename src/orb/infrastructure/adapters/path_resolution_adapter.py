"""Adapter implementing PathResolutionPort using platform_dirs."""

from pathlib import Path

from orb.domain.base.ports.path_resolution_port import PathResolutionPort


class PathResolutionAdapter(PathResolutionPort):
    """Resolves application directory paths using platform-specific logic."""

    def get_config_dir(self) -> Path:
        """Return the platform configuration directory."""
        from orb.config.platform_dirs import get_config_location

        return Path(get_config_location())

    def get_work_dir(self) -> Path:
        """Return the platform work directory."""
        from orb.config.platform_dirs import get_work_location

        return Path(get_work_location())

    def get_logs_dir(self) -> Path:
        """Return the platform logs directory."""
        from orb.config.platform_dirs import get_logs_location

        return Path(get_logs_location())
