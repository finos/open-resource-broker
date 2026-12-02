"""PathResolutionAdapter returns Path objects for every directory."""

from pathlib import Path

from orb.infrastructure.adapters.path_resolution_adapter import PathResolutionAdapter


def test_directories_are_paths() -> None:
    adapter = PathResolutionAdapter()
    for directory in (adapter.get_config_dir(), adapter.get_work_dir(), adapter.get_logs_dir()):
        assert isinstance(directory, Path)
