"""Template files are found next to a config file the user named."""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from orb.config.managers.configuration_manager import ConfigurationManager
from orb.config.platform_dirs import get_config_location


def _config(directory: Path, name: str = "x.json") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(json.dumps({"provider": {"providers": []}}))
    return path


def _touch(path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}")
    return str(path)


@pytest.mark.unit
class TestExplicitConfigDir:
    def test_config_file_names_its_directory(self, tmp_path):
        manager = ConfigurationManager(config_file=str(_config(tmp_path / "d")))

        assert manager.explicit_config_dir() == str(tmp_path / "d")

    def test_a_relative_config_file_gives_an_absolute_directory(self, tmp_path, monkeypatch):
        _config(tmp_path, "x.json")
        monkeypatch.chdir(tmp_path)

        directory = ConfigurationManager(config_file="x.json").explicit_config_dir()

        assert directory == str(tmp_path)
        assert os.path.isabs(directory)

    def test_orb_config_file_names_its_directory(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ORB_CONFIG_FILE", str(_config(tmp_path / "e")))

        assert ConfigurationManager().explicit_config_dir() == str(tmp_path / "e")

    def test_a_missing_orb_config_file_is_not_explicit(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ORB_CONFIG_FILE", str(tmp_path / "gone" / "x.json"))

        assert ConfigurationManager().explicit_config_dir() is None

    def test_default_discovery_is_not_explicit(self):
        assert ConfigurationManager().explicit_config_dir() is None

    def test_in_memory_config_is_not_explicit(self):
        assert ConfigurationManager(config_dict={}).explicit_config_dir() is None


@pytest.mark.unit
class TestTemplatesNextToNamedConfig:
    def test_config_flag_finds_the_adjacent_templates(self, tmp_path):
        named = _config(tmp_path / "d")
        adjacent = _touch(tmp_path / "d" / "k8s_templates.json")

        resolved = ConfigurationManager(config_file=str(named)).resolve_file(
            "template", "k8s_templates.json"
        )

        assert resolved == adjacent

    def test_orb_config_file_finds_the_adjacent_templates(self, tmp_path, monkeypatch):
        named = _config(tmp_path / "d")
        adjacent = _touch(tmp_path / "d" / "templates.json")
        monkeypatch.setenv("ORB_CONFIG_FILE", str(named))

        assert ConfigurationManager().resolve_file("template", "templates.json") == adjacent

    def test_a_relative_config_finds_the_adjacent_templates_from_its_own_directory(
        self, tmp_path, monkeypatch
    ):
        _config(tmp_path / "d")
        adjacent = _touch(tmp_path / "d" / "k8s_templates.json")
        monkeypatch.chdir(tmp_path / "d")
        manager = ConfigurationManager(config_file="x.json")
        monkeypatch.chdir(tmp_path)

        assert manager.resolve_file("template", "k8s_templates.json") == adjacent

    def test_adjacent_beats_orb_config_dir(self, tmp_path, monkeypatch):
        named = _config(tmp_path / "named")
        adjacent = _touch(tmp_path / "named" / "k8s_templates.json")
        _touch(tmp_path / "envdir" / "k8s_templates.json")
        monkeypatch.setenv("ORB_CONFIG_DIR", str(tmp_path / "envdir"))

        resolved = ConfigurationManager(config_file=str(named)).resolve_file(
            "template", "k8s_templates.json"
        )

        assert resolved == adjacent

    def test_hostfactory_config_root_does_not_outrank_the_named_config(self, tmp_path, monkeypatch):
        named = tmp_path / "named" / "x.json"
        named.parent.mkdir()
        named.write_text(
            json.dumps({"scheduler": {"type": "hostfactory", "config_root": "$ORB_CONFIG_DIR"}})
        )
        adjacent = _touch(tmp_path / "named" / "k8s_templates.json")
        _touch(tmp_path / "envdir" / "k8s_templates.json")
        monkeypatch.setenv("ORB_CONFIG_DIR", str(tmp_path / "envdir"))

        resolved = ConfigurationManager(config_file=str(named)).resolve_file(
            "template", "k8s_templates.json"
        )

        assert resolved == adjacent

    def test_templates_only_in_orb_config_dir_are_still_found(self, tmp_path, monkeypatch):
        named = _config(tmp_path / "named")
        fallback = _touch(tmp_path / "envdir" / "k8s_templates.json")
        monkeypatch.setenv("ORB_CONFIG_DIR", str(tmp_path / "envdir"))

        resolved = ConfigurationManager(config_file=str(named)).resolve_file(
            "template", "k8s_templates.json"
        )

        assert resolved == fallback

    def test_legacy_files_follow_the_same_rule(self, tmp_path):
        named = _config(tmp_path / "d")
        adjacent = _touch(tmp_path / "d" / "awsprov_templates.json")

        resolved = ConfigurationManager(config_file=str(named)).resolve_file(
            "legacy", "awsprov_templates.json"
        )

        assert resolved == adjacent

    def test_a_new_templates_file_is_targeted_next_to_the_named_config(self, tmp_path):
        named = _config(tmp_path / "d")

        resolved = ConfigurationManager(config_file=str(named)).resolve_file(
            "template", "k8s_templates.json"
        )

        assert resolved == str(tmp_path / "d" / "k8s_templates.json")

    def test_find_templates_file_uses_the_adjacent_file(self, tmp_path):
        named = _config(tmp_path / "d")
        adjacent = _touch(tmp_path / "d" / "templates.json")

        found = ConfigurationManager(config_file=str(named)).find_templates_file("default")

        assert found == adjacent

    def test_config_files_are_not_looked_up_next_to_the_named_config(self, tmp_path):
        named = _config(tmp_path / "d")
        _touch(tmp_path / "d" / "default_config.json")

        resolved = ConfigurationManager(config_file=str(named)).resolve_file(
            "config", "default_config.json"
        )

        assert resolved == str(get_config_location() / "default_config.json")

    def test_without_a_named_config_the_paths_are_unchanged(self):
        resolved = ConfigurationManager().resolve_file("template", "k8s_templates.json")

        assert resolved == str(get_config_location() / "k8s_templates.json")

    def test_loading_the_config_resolves_only_config_files(self, tmp_path):
        from orb.config.services.path_resolution_service import PathResolutionService

        named = _config(tmp_path / "d")
        _touch(tmp_path / "d" / "k8s_templates.json")
        seen: set[str] = set()
        real = PathResolutionService.resolve_file_path

        def record(self, file_type, filename, explicit_path=None):
            seen.add(file_type)
            return real(self, file_type, filename, explicit_path)

        with patch.object(PathResolutionService, "resolve_file_path", record):
            ConfigurationManager(config_file=str(named)).get_raw_config()

        assert seen <= {"config"}
