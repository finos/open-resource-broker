"""An explicitly supplied configuration reaches every configuration consumer.

The manager a caller supplies is seeded into the container before it is built, so
no consumer resolves a default-discovery manager first.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from orb.bootstrap import Application
from orb.config.managers.configuration_manager import ConfigurationManager
from orb.domain.base.ports import ConfigurationPort
from orb.infrastructure.di.container import (
    DIContainer,
    configure,
    create_container,
    get_container,
    is_container_ready,
    reset_container,
)

_K8S = {
    "provider": {
        "providers": [
            {
                "name": "k8s-explicit",
                "type": "k8s",
                "enabled": True,
                "config": {"namespace": "default"},
            }
        ]
    }
}


@pytest.fixture
def k8s_file(tmp_path: Path) -> str:
    path = tmp_path / "explicit.json"
    path.write_text(json.dumps(_K8S))
    return str(path)


@pytest.fixture
def broken_file(tmp_path: Path) -> str:
    path = tmp_path / "broken.json"
    path.write_text("{not valid json")
    return str(path)


@pytest.fixture
def constructed(monkeypatch) -> list[dict]:
    """Record every ConfigurationManager built from here on."""
    built: list[dict] = []
    real_init = ConfigurationManager.__init__

    def recording(self, config_file=None, config_dict=None):
        built.append({"config_file": config_file, "config_dict": config_dict})
        real_init(self, config_file=config_file, config_dict=config_dict)

    monkeypatch.setattr(ConfigurationManager, "__init__", recording)
    return built


def _provider_names(container) -> list[str]:
    port = container.get(ConfigurationPort)
    return [p.name for p in port.get_provider_config().get_active_providers()]


def _assert_port_uses(container, manager) -> None:
    assert container.get(ConfigurationManager) is manager
    assert container.get(ConfigurationPort)._config_manager is manager
    assert _provider_names(container) == ["k8s-explicit"]


@pytest.fixture(params=["lazy", "eager"])
def loading_mode(request):
    if request.param == "eager":
        with patch.object(DIContainer, "is_lazy_loading_enabled", return_value=False):
            yield "eager"
    else:
        yield "lazy"


class TestContainerSeeding:
    def test_singleton_container_uses_the_configured_manager(
        self, k8s_file, constructed, loading_mode
    ):
        manager = ConfigurationManager(config_file=k8s_file)
        constructed.clear()

        configure(manager)
        container = get_container()

        _assert_port_uses(container, manager)
        assert constructed == []

    def test_isolated_container_uses_the_given_manager(self, k8s_file, constructed, loading_mode):
        manager = ConfigurationManager(config_file=k8s_file)
        constructed.clear()

        container = create_container(config_manager=manager)

        _assert_port_uses(container, manager)
        assert constructed == []

    def test_isolated_container_leaves_the_pending_slot_alone(self, k8s_file):
        manager = ConfigurationManager(config_file=k8s_file)
        configure(manager)

        isolated = create_container()

        assert isolated.get(ConfigurationManager) is not manager
        assert get_container().get(ConfigurationManager) is manager

    def test_reset_clears_the_pending_slot(self, k8s_file):
        configure(ConfigurationManager(config_file=k8s_file))

        reset_container()

        assert get_container().get(ConfigurationManager).config_file != k8s_file

    def test_late_configure_registers_the_manager_and_warns(self, k8s_file, caplog):
        container = get_container()
        manager = ConfigurationManager(config_file=k8s_file)

        with caplog.at_level("WARNING"):
            configure(manager)

        assert container.get(ConfigurationManager) is manager
        assert any(
            "configure() called after the container was built" in r.message for r in caplog.records
        )

    def test_failed_build_keeps_the_pending_manager_for_a_retry(self, k8s_file):
        from orb.infrastructure.di import container as container_module

        manager = ConfigurationManager(config_file=k8s_file)
        configure(manager)
        real_factory = container_module._container_factory
        calls = {"n": 0}

        def flaky(container):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("boom")
            real_factory(container)

        container_module.set_container_factory(flaky)
        try:
            with pytest.raises(RuntimeError, match="boom"):
                get_container()
            assert not is_container_ready()
            assert get_container().get(ConfigurationManager) is manager
        finally:
            container_module.set_container_factory(real_factory)

    def test_ui_auth_check_reads_the_configured_manager(self, constructed):
        from orb.ui import api_http

        manager = ConfigurationManager(
            config_dict={"server": {"auth": {"enabled": True, "strategy": "bearer_token"}}}
        )
        constructed.clear()
        api_http._auth_enabled_cache.clear()
        configure(manager)

        assert api_http._auth_enabled() is True
        assert constructed == []
        api_http._auth_enabled_cache.clear()


class TestApplicationSeeding:
    @pytest.fixture(params=["otel-present", "otel-absent"])
    def otel(self, request, monkeypatch):
        if request.param == "otel-absent":
            monkeypatch.setitem(sys.modules, "opentelemetry", None)
        return request.param

    @pytest.mark.parametrize("skip_validation", [False, True])
    def test_config_path_reaches_the_port(
        self, k8s_file, constructed, loading_mode, otel, skip_validation
    ):
        app = Application(config_path=k8s_file, skip_validation=skip_validation)
        app._ensure_container()

        assert len(constructed) == 1
        _assert_port_uses(app._container, app._seeded_config_manager)

    def test_supplied_manager_is_used_as_is(self, k8s_file, constructed, otel):
        manager = ConfigurationManager(config_file=k8s_file)
        constructed.clear()

        app = Application(config_manager=manager, skip_validation=True)
        app._ensure_container()

        assert constructed == []
        _assert_port_uses(app._container, manager)

    def test_a_different_manager_in_a_built_container_is_replaced_with_a_warning(
        self, k8s_file, caplog
    ):
        container = create_container()
        manager = ConfigurationManager(config_file=k8s_file)
        app = Application(container=container, config_manager=manager, skip_validation=True)

        with caplog.at_level("WARNING"):
            app._ensure_container()

        assert container.get(ConfigurationManager) is manager
        assert any("registering the supplied one late" in r.message for r in caplog.records)

    def test_reseeding_the_pending_or_built_manager_does_not_warn(self, k8s_file, caplog):
        manager = ConfigurationManager(config_file=k8s_file)
        configure(manager)

        with caplog.at_level("WARNING"):
            Application(config_manager=manager, skip_validation=True)
            get_container()
            Application(config_manager=manager, skip_validation=True)

        assert not any("configure() called after" in r.message for r in caplog.records)

    def test_broken_config_exits_before_any_container_is_built(self, broken_file, capsys):
        with pytest.raises(SystemExit) as exit_info:
            Application(config_path=broken_file)

        assert exit_info.value.code == 1
        captured = capsys.readouterr()
        assert "Invalid JSON in config file" in captured.out + captured.err
        assert not is_container_ready()

    def test_validation_passes_the_scheduler_port_in(self, k8s_file):
        with patch(
            "orb.infrastructure.validation.startup_validator.StartupValidator"
        ) as validator_cls:
            Application(config_path=k8s_file)

        validator = validator_cls.return_value
        validator.validate_critical.assert_called_once_with()
        (scheduler,), _ = validator.validate_important.call_args
        assert scheduler is not None


class TestSdkSeeding:
    def test_client_builds_the_manager_first_and_seeds_it(self, k8s_file):
        from orb.sdk.client import ORBClient

        container = MagicMock()
        container.get_optional.return_value = None
        app = MagicMock()
        app.initialize = MagicMock(return_value=asyncio.sleep(0, result=True))
        app.get_query_bus.return_value = MagicMock()
        app.get_command_bus.return_value = MagicMock()
        discovery = MagicMock()
        discovery.discover_cqrs_methods = MagicMock(return_value=asyncio.sleep(0, result={}))

        with (
            patch("orb.sdk.client.create_container", return_value=container) as create,
            patch("orb.sdk.client.Application", return_value=app) as app_cls,
            patch("orb.sdk.client.SDKMethodDiscovery", return_value=discovery),
        ):
            client = ORBClient(config_path=k8s_file, scheduler="hostfactory")
            asyncio.run(client.initialize())

        manager = create.call_args.kwargs["config_manager"]
        assert manager.config_file == k8s_file
        assert manager.get_scheduler_strategy() == "hostfactory"
        assert app_cls.call_args.kwargs["config_manager"] is manager
        container.register_instance.assert_not_called()


def _run_cli(argv: list[str]) -> None:
    from orb.cli.main import main

    # main() exports environment variables (ORB_ROOT_DIR and others); keep them from
    # leaking into later tests.
    with patch.object(sys, "argv", ["orb", *argv]), patch.dict(os.environ):
        try:
            asyncio.run(main())
        except SystemExit as exc:
            if exc.code not in (0, None):
                raise


class TestCliSeeding:
    def test_config_flag_reaches_providers_list(self, k8s_file, capsys):
        _run_cli(["--config", k8s_file, "providers", "list"])

        out = capsys.readouterr().out
        assert "k8s-explicit" in out
        assert "aws-default" not in out

    def test_scheduler_override_and_restore_act_on_the_seeded_manager(self, k8s_file, constructed):
        seen: dict[str, list] = {"override": [], "restore": [], "app": []}
        real_override = ConfigurationManager.override_scheduler_strategy
        real_restore = ConfigurationManager.restore_scheduler_strategy

        def override(self, name):
            seen["override"].append(self)
            real_override(self, name)

        def restore(self):
            seen["restore"].append(self)
            real_restore(self)

        real_app_init = Application.__init__

        def app_init(self, *args, **kwargs):
            seen["app"].append(kwargs.get("config_manager"))
            real_app_init(self, *args, **kwargs)

        with (
            patch.object(ConfigurationManager, "override_scheduler_strategy", override),
            patch.object(ConfigurationManager, "restore_scheduler_strategy", restore),
            patch.object(Application, "__init__", app_init),
        ):
            _run_cli(["--config", k8s_file, "providers", "list", "--scheduler", "hostfactory"])

        assert len(constructed) == 1
        manager = seen["app"][0]
        assert manager is not None
        assert seen["override"] == [manager]
        assert seen["restore"] == [manager]
        assert manager.config_file == k8s_file

    def test_broken_config_exits_one_and_builds_no_container(self, broken_file, capsys):
        with pytest.raises(SystemExit) as exit_info:
            _run_cli(["--config", broken_file, "providers", "list"])

        captured = capsys.readouterr()
        assert exit_info.value.code == 1
        assert "Invalid JSON in config file" in captured.out + captured.err
        assert not is_container_ready()

    def test_templates_generate_with_a_broken_config_is_a_readable_error(self, broken_file, capsys):
        with pytest.raises(SystemExit) as exit_info:
            _run_cli(["--config", broken_file, "templates", "generate"])

        captured = capsys.readouterr()
        assert exit_info.value.code == 1
        assert "Invalid JSON" in captured.out + captured.err
        assert "Traceback" not in captured.out + captured.err

    @pytest.mark.parametrize("source", ["flag", "env-file", "home"])
    def test_init_neither_reads_nor_builds_a_broken_manager(
        self, tmp_path, monkeypatch, constructed, source
    ):
        broken = tmp_path / "broken.json"
        broken.write_text("{not valid json")
        argv = ["init", "--force", "--non-interactive", "--provider", "aws"]
        argv += ["--scripts-dir", str(tmp_path / "scr")]
        written = tmp_path / "cfg" / "config.json"
        if source == "flag":
            # --config names the file init replaces, so it is the target, not --config-dir.
            written = broken
            argv = ["--config", str(broken), *argv]
        else:
            argv += ["--config-dir", str(tmp_path / "cfg")]
        if source == "env-file":
            monkeypatch.setenv("ORB_CONFIG_FILE", str(broken))
        elif source == "home":
            home_file = Path.home() / ".orb" / "config" / "config.json"
            home_file.parent.mkdir(parents=True)
            home_file.write_text("{not valid json")

        _run_cli(argv)

        assert written.exists() and "{not valid json" not in written.read_text()
        assert constructed
        assert all(c["config_dict"] == {} and c["config_file"] is None for c in constructed)


class TestServerStart:
    """``orb server start`` hands the loaded configuration to its UI child and reuses one manager."""

    @staticmethod
    def _handlers(manager):
        from orb.cli.handler_wiring import register_server_handlers
        from orb.interface.server_command_handlers import ServerHandlers

        configure(manager)
        container = get_container()
        register_server_handlers(container)
        handlers = container.get(ServerHandlers)
        handlers._initialize_application = AsyncMock()
        handlers._schedule_startup_recovery = MagicMock()
        return container, handlers

    @staticmethod
    def _child_env(handlers, chdir_before_run: Path | None = None) -> dict:
        """Run the embedded runtime that ``start`` awaits and return the child's env."""
        from argparse import Namespace

        from orb.config.schemas.server_schema import ServerConfig
        from orb.config.schemas.ui_schema import UIConfig

        envs: list[dict] = []
        proc = AsyncMock()
        proc.pid = 1
        proc.returncode = 0
        proc.wait = AsyncMock(return_value=0)

        async def fake_spawn(*args, **kwargs):
            envs.append(kwargs["env"])
            return proc

        resolved = (ServerConfig(), UIConfig(enabled=True, mode="embedded"))

        with patch.object(handlers, "_resolve_configs", return_value=resolved):
            runtime, _, _ = handlers._build_runtime(Namespace())
        if chdir_before_run is not None:
            os.chdir(chdir_before_run)

        async def run() -> None:
            with (
                patch("shutil.which", return_value="/usr/bin/reflex"),
                patch("asyncio.create_subprocess_exec", side_effect=fake_spawn),
                patch("os.getpgid", side_effect=ProcessLookupError),
                patch.object(asyncio.get_running_loop(), "add_signal_handler", MagicMock()),
            ):
                await runtime()

        asyncio.run(run())
        assert envs, "the UI child was not started"
        return envs[0]

    def test_config_flag_reaches_the_ui_child(self, k8s_file, monkeypatch):
        monkeypatch.delenv("ORB_CONFIG_FILE", raising=False)
        _, handlers = self._handlers(ConfigurationManager(config_file=k8s_file))

        assert self._child_env(handlers)["ORB_CONFIG_FILE"] == k8s_file

    def test_relative_config_flag_reaches_the_ui_child_as_an_absolute_path(
        self, k8s_file, tmp_path, monkeypatch
    ):
        monkeypatch.delenv("ORB_CONFIG_FILE", raising=False)
        monkeypatch.chdir(Path(k8s_file).parent)
        _, handlers = self._handlers(ConfigurationManager(config_file="explicit.json"))
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()

        # The daemon chdir()s into its working directory before awaiting the runtime.
        env = self._child_env(handlers, chdir_before_run=elsewhere)

        assert env["ORB_CONFIG_FILE"] == k8s_file

    def test_config_dir_file_reaches_the_ui_child_over_a_stale_env_file(
        self, k8s_file, tmp_path, monkeypatch
    ):
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        (config_dir / "config.json").write_text(json.dumps(_K8S))
        monkeypatch.setenv("ORB_CONFIG_FILE", str(tmp_path / "missing.json"))
        monkeypatch.setenv("ORB_CONFIG_DIR", str(config_dir))
        _, handlers = self._handlers(ConfigurationManager())

        assert self._child_env(handlers)["ORB_CONFIG_FILE"] == str(config_dir / "config.json")

    def test_env_file_reaches_the_ui_child(self, k8s_file, monkeypatch):
        monkeypatch.setenv("ORB_CONFIG_FILE", k8s_file)
        _, handlers = self._handlers(ConfigurationManager())

        assert self._child_env(handlers)["ORB_CONFIG_FILE"] == k8s_file

    @pytest.mark.parametrize("source", ["config-dict", "missing-flag", "missing-env-file"])
    def test_no_backing_file_leaves_the_environment_untouched(self, tmp_path, monkeypatch, source):
        missing = str(tmp_path / "missing.json")
        monkeypatch.delenv("ORB_CONFIG_FILE", raising=False)
        monkeypatch.setenv("ORB_CONFIG_DIR", str(tmp_path / "no-such-dir"))
        if source == "config-dict":
            manager = ConfigurationManager(config_dict=_K8S)
        elif source == "missing-flag":
            manager = ConfigurationManager(config_file=missing)
        else:
            monkeypatch.setenv("ORB_CONFIG_FILE", missing)
            manager = ConfigurationManager()
        _, handlers = self._handlers(manager)

        env = self._child_env(handlers)

        # Nothing is synthesised: the child inherits exactly what the parent had.
        assert env.get("ORB_CONFIG_FILE") == (missing if source == "missing-env-file" else None)

    def test_application_factory_builds_no_second_manager(self, k8s_file, constructed):
        manager = ConfigurationManager(config_file=k8s_file)
        container, handlers = self._handlers(manager)
        constructed.clear()

        app = handlers._application_factory()
        app._ensure_container()

        assert constructed == []
        assert app._seeded_config_manager is manager
        _assert_port_uses(container, manager)

    def test_sighup_reloads_the_manager_the_ports_hold(self, k8s_file):
        from orb.interface.server_runtime import _reload_config_from_signal

        manager = ConfigurationManager(config_file=k8s_file)
        container, handlers = self._handlers(manager)
        held = handlers._config_manager_provider()
        assert held is manager is container.get(ConfigurationPort)._config_manager
        assert _provider_names(container) == ["k8s-explicit"]

        renamed = json.loads(json.dumps(_K8S))
        renamed["provider"]["providers"][0]["name"] = "k8s-reloaded"
        Path(k8s_file).write_text(json.dumps(renamed))
        _reload_config_from_signal(MagicMock(), held)

        assert _provider_names(container) == ["k8s-reloaded"]


class TestEnvConfigFile:
    """With no ``--config``, ``ORB_CONFIG_FILE`` reaches the handlers' port."""

    def test_application_without_arguments_reads_it(self, k8s_file, monkeypatch):
        monkeypatch.setenv("ORB_CONFIG_FILE", k8s_file)

        app = Application(skip_validation=True)
        app._ensure_container()

        manager = app._container.get(ConfigurationManager)
        assert manager.get_source_config_file() == k8s_file
        assert _provider_names(app._container) == ["k8s-explicit"]

    def test_providers_list_reads_it(self, k8s_file, monkeypatch, capsys):
        monkeypatch.setenv("ORB_CONFIG_FILE", k8s_file)

        _run_cli(["providers", "list"])

        out = capsys.readouterr().out
        assert "k8s-explicit" in out
        assert "aws-default" not in out
