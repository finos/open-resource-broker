"""A freshly scaffolded provider passes the conformance suite's structural checks."""

from __future__ import annotations

import importlib
import inspect
import sys
from pathlib import Path

import pytest

import orb.providers
from orb.interface.provider_scaffold_handler import render_scaffold
from orb.providers.base.provider_plugin import ProviderPlugin
from tests.providers.contract.export_checks import (
    check_config_factory,
    check_strategy_class_is_concrete,
    check_strategy_factory,
    check_validator_factory,
)
from tests.providers.contract.fresh_registry import freshly_registered_providers

NAME = "scaffold_demo"


@pytest.fixture
def scaffolded_plugin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ProviderPlugin:
    for relative, content in render_scaffold(NAME).items():
        path = tmp_path / NAME / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    monkeypatch.setattr(orb.providers, "__path__", [*orb.providers.__path__, str(tmp_path)])
    importlib.invalidate_caches()
    try:
        module = importlib.import_module(f"orb.providers.{NAME}.provider_plugin")
        yield module.ScaffoldDemoPlugin()
    finally:
        for loaded in [m for m in sys.modules if m.startswith(f"orb.providers.{NAME}")]:
            del sys.modules[loaded]


def test_plugin_implements_every_abstract_accessor(scaffolded_plugin: ProviderPlugin) -> None:
    assert not inspect.isabstract(type(scaffolded_plugin))
    assert scaffolded_plugin.provider_name == NAME


def test_scaffolded_provider_passes_registration_export_checks(
    scaffolded_plugin: ProviderPlugin,
) -> None:
    with freshly_registered_providers() as registry:
        scaffolded_plugin.register_provider(registry=registry)
        check_config_factory(registry, NAME)
        check_strategy_factory(registry, NAME)
        check_strategy_class_is_concrete(registry, NAME)
        check_validator_factory(registry, NAME)
