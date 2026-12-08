"""``providers`` and ``infrastructure`` commands use the configuration file the run loaded."""

from __future__ import annotations

import json
from argparse import Namespace
from pathlib import Path

import pytest

from orb.config.managers.configuration_manager import ConfigurationManager
from orb.interface.infrastructure_command_handler import InfrastructureHandlers
from orb.interface.provider_config_handler import ProviderConfigHandler
from tests.utilities.cli_handlers import make_handler


def _provider(name: str) -> dict:
    return {"name": name, "type": "k8s", "enabled": True, "config": {"namespace": "default"}}


def _write(path: Path, *names: str) -> Path:
    path.write_text(json.dumps({"provider": {"providers": [_provider(n) for n in names]}}))
    return path


def _providers(path: Path) -> list[str]:
    return [p["name"] for p in json.loads(path.read_text())["provider"]["providers"]]


def _handler(cls, manager: ConfigurationManager):
    return make_handler(cls, config_manager_provider=lambda: manager)


def _tree(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


@pytest.mark.unit
class TestProviderCommandsUseTheLoadedFile:
    @pytest.mark.asyncio
    async def test_remove_edits_the_file_named_with_config(self, tmp_path):
        named = _write(tmp_path / "named.json", "k8s-explicit", "k8s-other")
        handler = _handler(ProviderConfigHandler, ConfigurationManager(config_file=str(named)))

        result = await handler.remove(Namespace(provider_name="k8s-explicit"))

        assert result.get("message") == "Provider removed"
        assert _providers(named) == ["k8s-other"]

    @pytest.mark.asyncio
    async def test_remove_edits_the_file_named_by_orb_config_file(self, tmp_path, monkeypatch):
        named = _write(tmp_path / "env.json", "k8s-explicit", "k8s-other")
        monkeypatch.setenv("ORB_CONFIG_FILE", str(named))
        handler = _handler(ProviderConfigHandler, ConfigurationManager())

        result = await handler.remove(Namespace(provider_name="k8s-explicit"))

        assert result.get("message") == "Provider removed"
        assert _providers(named) == ["k8s-other"]

    @pytest.mark.asyncio
    async def test_remove_edits_the_home_fallback_file_when_it_is_the_only_one(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("HOME", str(tmp_path))
        (tmp_path / ".orb" / "config").mkdir(parents=True)
        fallback = _write(tmp_path / ".orb" / "config" / "config.json", "k8s-a", "k8s-b")
        monkeypatch.setenv("ORB_CONFIG_DIR", str(tmp_path / "empty"))
        handler = _handler(ProviderConfigHandler, ConfigurationManager())

        await handler.remove(Namespace(provider_name="k8s-a"))

        assert _providers(fallback) == ["k8s-b"]

    @pytest.mark.asyncio
    async def test_a_missing_config_file_is_an_error_and_writes_nothing(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("HOME", str(tmp_path / "home"))
        (tmp_path / "home").mkdir()
        _write(tmp_path / "other.json", "k8s-a", "k8s-b")
        before = _tree(tmp_path)
        handler = _handler(
            ProviderConfigHandler, ConfigurationManager(config_file=str(tmp_path / "nope.json"))
        )

        result = await handler.remove(Namespace(provider_name="k8s-a"))

        assert result["error"] is True and result["exit_code"] == 1
        assert _tree(tmp_path) == before


@pytest.mark.unit
class TestInfrastructureUsesTheLoadedFile:
    def test_active_providers_come_from_the_named_file(self, tmp_path):
        named = _write(tmp_path / "named.json", "k8s-explicit")
        handler = _handler(InfrastructureHandlers, ConfigurationManager(config_file=str(named)))

        assert [p["name"] for p in handler._get_active_providers()] == ["k8s-explicit"]

    def test_without_a_file_it_keeps_the_default_provider(self, tmp_path):
        handler = make_handler(
            InfrastructureHandlers,
            config_manager_provider=lambda: ConfigurationManager(
                config_file=str(tmp_path / "nope.json")
            ),
        )
        handler._registry_service.get_registered_provider_types.return_value = ["aws"]

        assert handler._get_active_providers() == [{"name": "default", "type": "aws"}]
