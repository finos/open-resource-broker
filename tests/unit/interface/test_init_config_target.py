"""``orb init`` writes the configuration file named by ``--config`` or ``ORB_CONFIG_FILE``."""

from __future__ import annotations

from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import orb.interface.init_command_handler as _mod
from orb.domain.base.ports.console_port import ConsolePort
from orb.domain.base.ports.provider_registry_port import ProviderRegistryPort
from tests.utilities.cli_handlers import handler_method

_handle_init = handler_method(_mod.InitHandlers, "handle")

_CONFIG = {
    "scheduler_type": "default",
    "providers": [{"type": "aws", "config": {}, "infrastructure_defaults": {}, "is_default": True}],
}


def _container() -> MagicMock:
    console = MagicMock(spec=ConsolePort)
    dispatch = {ConsolePort: console, ProviderRegistryPort: MagicMock(spec=ProviderRegistryPort)}
    container = MagicMock()
    container.get.side_effect = lambda t: dispatch.get(t, MagicMock())
    return container


def _args(**overrides) -> Namespace:
    values = {
        "config_dir": None,
        "force": False,
        "non_interactive": True,
        "scripts_dir": None,
        "provider_type": "aws",
        "scheduler": "default",
    }
    values.update(overrides)
    return Namespace(**values)


async def _init(args: Namespace, container: MagicMock | None = None) -> int:
    container = container or _container()
    with (
        patch.object(_mod, "_get_default_config", return_value=_CONFIG),
        patch.object(_mod, "_copy_scripts"),
    ):
        return await _handle_init(args, container)


def _platform_file() -> Path:
    from orb.config.platform_dirs import get_config_location

    return get_config_location() / "config.json"


@pytest.fixture
def platform_file() -> Path:
    path = _platform_file()
    existed = path.exists()
    yield path
    if not existed and path.exists():
        path.unlink()


@pytest.mark.unit
class TestInitConfigTarget:
    @pytest.mark.asyncio
    async def test_config_flag_names_the_file_written(self, tmp_path, platform_file):
        target = tmp_path / "mine" / "named.json"

        assert await _init(_args(config=str(target))) == 0

        assert target.exists()
        assert not platform_file.exists()

    @pytest.mark.asyncio
    async def test_orb_config_file_names_the_file_written(
        self, tmp_path, monkeypatch, platform_file
    ):
        target = tmp_path / "env.json"
        monkeypatch.setenv("ORB_CONFIG_FILE", str(target))

        assert await _init(_args()) == 0

        assert target.exists()
        assert not platform_file.exists()

    @pytest.mark.asyncio
    async def test_config_flag_beats_orb_config_file(self, tmp_path, monkeypatch):
        flag, env = tmp_path / "flag.json", tmp_path / "env.json"
        monkeypatch.setenv("ORB_CONFIG_FILE", str(env))

        assert await _init(_args(config=str(flag))) == 0

        assert flag.exists() and not env.exists()

    @pytest.mark.asyncio
    async def test_config_dir_beats_orb_config_file(self, tmp_path, monkeypatch):
        env = tmp_path / "env.json"
        monkeypatch.setenv("ORB_CONFIG_FILE", str(env))

        assert await _init(_args(config_dir=str(tmp_path / "cfg"))) == 0

        assert (tmp_path / "cfg" / "config.json").exists() and not env.exists()

    @pytest.mark.asyncio
    async def test_existing_file_is_kept_without_force_and_named_in_the_message(self, tmp_path):
        target = tmp_path / "named.json"
        target.write_text("{}")
        container = _container()

        assert await _init(_args(config=str(target)), container) == 1

        assert target.read_text() == "{}"
        message = container.get(ConsolePort).error.call_args[0][0]
        assert str(target) in message

    @pytest.mark.asyncio
    async def test_force_replaces_the_existing_file(self, tmp_path):
        target = tmp_path / "named.json"
        target.write_text("{}")

        assert await _init(_args(config=str(target), force=True)) == 0

        assert target.read_text() != "{}"

    @pytest.mark.asyncio
    async def test_orb_config_file_on_an_existing_file_exits_1_without_force(
        self, tmp_path, monkeypatch
    ):
        target = tmp_path / "env.json"
        target.write_text("{}")
        monkeypatch.setenv("ORB_CONFIG_FILE", str(target))
        container = _container()

        assert await _init(_args(), container) == 1
        assert target.read_text() == "{}"
        assert str(target) in container.get(ConsolePort).error.call_args[0][0]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("source", ["flag", "env"])
    async def test_a_directory_is_rejected(self, tmp_path, monkeypatch, source, platform_file):
        if source == "env":
            monkeypatch.setenv("ORB_CONFIG_FILE", str(tmp_path))
            args = _args()
        else:
            args = _args(config=str(tmp_path))

        assert await _init(args) == 1
        assert not platform_file.exists()

    @pytest.mark.asyncio
    async def test_config_with_config_dir_is_rejected(self, tmp_path):
        target = tmp_path / "named.json"

        assert await _init(_args(config=str(target), config_dir=str(tmp_path / "cfg"))) == 1
        assert not target.exists()

    @pytest.mark.asyncio
    async def test_a_non_string_config_is_ignored(self, tmp_path):
        args = _args(config=MagicMock(), config_dir=str(tmp_path / "cfg"))

        assert await _init(args) == 0
        assert (tmp_path / "cfg" / "config.json").exists()
