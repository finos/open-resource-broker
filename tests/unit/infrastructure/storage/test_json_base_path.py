"""JSON repositories resolve their files from storage.json_strategy."""

import os
from unittest.mock import MagicMock

import pytest

from orb.config.schemas.app_schema import AppConfig
from orb.config.schemas.storage_schema import JsonStrategyConfig, StorageConfig
from orb.infrastructure.storage.json.registration import (
    _json_settings,
    create_json_entity_strategy,
    create_json_strategy,
    register_json_storage,
)
from orb.infrastructure.storage.registry import get_storage_registry


def _app(tmp_path, **json_kwargs) -> AppConfig:
    json_kwargs.setdefault("base_path", str(tmp_path / "store"))
    return AppConfig(
        version="2.0.0",
        provider={"providers": []},
        storage=StorageConfig(json_strategy=JsonStrategyConfig(**json_kwargs)),
    )


def _app_dump(tmp_path, **json_kwargs) -> dict:
    return _app(tmp_path, **json_kwargs).model_dump()


def _path(strategy) -> str:
    return str(strategy.file_manager.file_path)


@pytest.fixture(autouse=True)
def _json_registered():
    register_json_storage()


@pytest.mark.unit
class TestRegistryEntityStrategies:
    def test_single_file_repositories_use_base_path(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        cfg = _app_dump(tmp_path)
        registry = get_storage_registry()
        for entity in ("requests", "machines", "templates"):
            strategy = registry.create_strategy("json", cfg, entity=entity)
            assert _path(strategy) == str(tmp_path / "store" / "request_database.json")
        assert not (tmp_path / "data").exists()

    def test_split_files_use_per_entity_files(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        cfg = _app_dump(tmp_path, storage_type="split_files")
        registry = get_storage_registry()
        for entity in ("requests", "machines", "templates"):
            strategy = registry.create_strategy("json", cfg, entity=entity)
            assert _path(strategy) == str(tmp_path / "store" / f"{entity}.json")

    def test_strategies_match_unit_of_work(self, tmp_path):
        absolute_template = str(tmp_path / "elsewhere" / "tpl.json")
        cfg = _app_dump(
            tmp_path,
            storage_type="split_files",
            filenames={
                "single_file": "request_database.json",
                "split_files": {
                    "requests": "r.json",
                    "machines": "m.json",
                    "templates": absolute_template,
                },
            },
        )
        registry = get_storage_registry()
        assert _path(registry.create_strategy("json", cfg, entity="requests")) == str(
            tmp_path / "store" / "r.json"
        )
        assert _path(registry.create_strategy("json", cfg, entity="machines")) == str(
            tmp_path / "store" / "m.json"
        )
        assert _path(registry.create_strategy("json", cfg, entity="templates")) == absolute_template

    def test_unknown_entity_falls_back_to_entity_file(self, tmp_path):
        split = _app_dump(tmp_path, storage_type="split_files")
        single = _app_dump(tmp_path)
        assert _path(create_json_entity_strategy(split, "event_logs")) == str(
            tmp_path / "store" / "event_logs.json"
        )
        assert _path(create_json_entity_strategy(single, "event_logs")) == str(
            tmp_path / "store" / "request_database.json"
        )

    def test_generic_strategy_reads_dict(self, tmp_path):
        assert _path(create_json_strategy(_app_dump(tmp_path))) == str(
            tmp_path / "store" / "request_database.json"
        )


@pytest.mark.unit
class TestJsonSettingsShapes:
    def test_json_strategy_object(self):
        js = JsonStrategyConfig(base_path="/a")
        assert _json_settings(StorageConfig(json_strategy=js)).base_path == "/a"

    def test_app_config_object(self, tmp_path):
        assert _json_settings(_app(tmp_path, base_path="/b")).base_path == "/b"

    def test_get_typed_manager(self):
        manager = MagicMock(spec=["get_typed"])
        manager.get_typed.return_value = StorageConfig(
            json_strategy=JsonStrategyConfig(base_path="/c")
        )
        assert _json_settings(manager).base_path == "/c"

    def test_nested_dict(self):
        assert _json_settings({"storage": {"json_strategy": {"base_path": "/d"}}}).base_path == "/d"

    def test_bare_dict(self):
        assert _json_settings({"json_strategy": {"base_path": "/e"}}).base_path == "/e"

    @pytest.mark.parametrize("cfg", [None, {}, object()])
    def test_unreadable_gives_defaults(self, cfg):
        assert _json_settings(cfg).base_path == "data"

    def test_magic_mock_gives_defaults(self):
        assert _json_settings(MagicMock()).base_path == "data"
        assert _path(create_json_strategy(MagicMock())) == os.path.join(
            "data", "request_database.json"
        )


@pytest.mark.unit
class TestRepositoryFactoryUsesBasePath:
    def test_repository_file_equals_unit_of_work_file(self, tmp_path, monkeypatch):
        from orb.infrastructure.utilities.factories.repository_factory import RepositoryFactory

        monkeypatch.chdir(tmp_path)
        app = _app(tmp_path)
        manager = MagicMock()
        manager.get_storage_strategy.return_value = "json"
        manager.app_config = app
        factory = RepositoryFactory(config_manager=manager, logger=MagicMock())

        repo = factory.create_request_repository()
        assert _path(repo.storage_strategy) == str(tmp_path / "store" / "request_database.json")
        assert not (tmp_path / "data").exists()
