"""ORB_CONFIG_FILE selects the configuration file wherever no path is given."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from orb.config.loader import ConfigurationLoader
from orb.config.managers.configuration_manager import ConfigurationManager


def _write(path: Path, provider_name: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "provider": {
                    "providers": [
                        {"name": provider_name, "type": "k8s", "enabled": True, "config": {}}
                    ]
                }
            }
        )
    )
    return path


def _names(manager: ConfigurationManager) -> list[str]:
    return [p.name for p in manager.get_provider_config().get_active_providers()]


@pytest.fixture
def no_platform_config(tmp_path: Path):
    """Point the platform location at an empty directory; HOME is already isolated."""
    with patch("orb.config.platform_dirs.get_config_location", return_value=tmp_path / "none"):
        yield


@pytest.mark.usefixtures("no_platform_config")
class TestOrbConfigFile:
    def test_env_file_is_loaded_when_no_path_is_given(self, tmp_path, monkeypatch):
        env_file = _write(tmp_path / "env" / "custom-name.json", "from-env-file")
        monkeypatch.setenv("ORB_CONFIG_FILE", str(env_file))

        manager = ConfigurationManager()

        assert manager.get_source_config_file() == str(env_file)
        assert _names(manager) == ["from-env-file"]

    def test_env_file_beats_env_dir(self, tmp_path, monkeypatch):
        env_file = _write(tmp_path / "a" / "x.json", "from-env-file")
        _write(tmp_path / "dir" / "config.json", "from-env-dir")
        monkeypatch.setenv("ORB_CONFIG_FILE", str(env_file))
        monkeypatch.setenv("ORB_CONFIG_DIR", str(tmp_path / "dir"))

        assert _names(ConfigurationManager()) == ["from-env-file"]

    def test_env_dir_beats_the_home_fallback(self, tmp_path, monkeypatch):
        _write(tmp_path / "dir" / "config.json", "from-env-dir")
        _write(Path.home() / ".orb" / "config" / "config.json", "from-home")
        monkeypatch.setenv("ORB_CONFIG_DIR", str(tmp_path / "dir"))

        assert _names(ConfigurationManager()) == ["from-env-dir"]

    def test_home_fallback_is_used_last(self):
        home_file = _write(Path.home() / ".orb" / "config" / "config.json", "from-home")

        manager = ConfigurationManager()

        assert manager.get_source_config_file() == str(home_file)
        assert _names(manager) == ["from-home"]

    def test_explicit_path_beats_env_file(self, tmp_path, monkeypatch):
        explicit = _write(tmp_path / "explicit.json", "from-flag")
        monkeypatch.setenv("ORB_CONFIG_FILE", str(_write(tmp_path / "e.json", "from-env-file")))

        assert _names(ConfigurationManager(config_file=str(explicit))) == ["from-flag"]

    def test_config_dict_beats_env_file(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ORB_CONFIG_FILE", str(_write(tmp_path / "e.json", "from-env-file")))
        config = {
            "provider": {
                "providers": [{"name": "from-dict", "type": "k8s", "enabled": True, "config": {}}]
            }
        }

        assert _names(ConfigurationManager(config_dict=config)) == ["from-dict"]

    def test_no_file_anywhere_has_no_source(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ORB_CONFIG_DIR", str(tmp_path / "empty"))

        assert ConfigurationManager().get_source_config_file() is None

    def test_loader_without_a_path_honours_env_file(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ORB_CONFIG_FILE", str(_write(tmp_path / "e.json", "from-env-file")))

        raw = ConfigurationLoader.load(None)

        assert [p["name"] for p in raw["provider"]["providers"]] == ["from-env-file"]
