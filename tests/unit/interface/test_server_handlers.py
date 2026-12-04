"""ServerHandlers resolves nothing at construction and keeps its resolution order."""

from __future__ import annotations

import argparse
import asyncio
import signal
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from orb.application.services.deadline_release_service import DeadlineReleaseService
from orb.application.services.provisioning_orchestration_service import (
    ProvisioningOrchestrationService,
)
from orb.bootstrap.port_registrations import _build_format_selector
from orb.cli import handler_wiring
from orb.config.managers.configuration_manager import ConfigurationManager
from orb.domain.base.ports import (
    ConfigLifecyclePort,
    ConfigPathsPort,
    ConfigSectionsPort,
    ConfigValuePort,
    ProviderConfigPort,
)
from orb.domain.base.ports.configuration_port import ConfigurationPort
from orb.infrastructure.scheduler.factory import SchedulerStrategyFactory
from orb.interface.format_selection import FormatSelector
from orb.interface.response_formatting_service import ResponseFormattingService
from orb.interface.server_command_handlers import ServerHandlers
from tests.utilities.server_handlers import api_providers, server_handlers


class _Container:
    """Recording container: ``get`` logs the type, ``register_singleton`` builds lazily."""

    def __init__(self) -> None:
        self.log: list[str] = []
        self.cm = MagicMock()
        self.cm.get_typed_with_defaults.side_effect = lambda t: t()
        self.config = MagicMock()
        self.config.override_scheduler_strategy.side_effect = lambda s: self.log.append(
            f"override:{s}"
        )
        self.factory = MagicMock()
        self.factory.invalidate.side_effect = lambda: self.log.append("invalidate")
        self.services: dict[Any, Any] = {
            ConfigurationManager: self.cm,
            ConfigurationPort: self.config,
            ProviderConfigPort: self.config,
            ConfigSectionsPort: self.config,
            ConfigPathsPort: self.config,
            ConfigValuePort: self.config,
            ConfigLifecyclePort: self.config,
            SchedulerStrategyFactory: self.factory,
            ProvisioningOrchestrationService: MagicMock(),
            DeadlineReleaseService: None,
        }
        self._singletons: dict[Any, Any] = {}

    def is_registered(self, cls: Any) -> bool:
        return cls in self._singletons

    def register_singleton(self, cls: Any, factory: Any) -> None:
        self._singletons[cls] = factory

    def get(self, key: Any) -> Any:
        self.log.append(getattr(key, "__name__", str(key)))
        if key is FormatSelector:
            return _build_format_selector(self)
        if key in self._singletons:
            return self._singletons[key](self)
        return self.services[key]

    def get_optional(self, key: Any) -> Any:
        return self.get(key)


def _args(**kwargs: Any) -> argparse.Namespace:
    return argparse.Namespace(
        host=None, port=None, workers=None, server_log_level=None, scheduler=None, **kwargs
    )


def test_building_the_handler_resolves_nothing() -> None:
    container = _Container()
    handler_wiring.register_server_handlers(container)
    container.log.clear()

    container.get(ServerHandlers)

    assert container.log == ["ServerHandlers"]


def test_registering_twice_keeps_the_first_registration() -> None:
    container = _Container()
    handler_wiring.register_server_handlers(container)
    first = container._singletons[ServerHandlers]

    handler_wiring.register_server_handlers(container)

    assert container._singletons[ServerHandlers] is first


@pytest.mark.asyncio
async def test_ui_export_never_resolves_the_configuration_manager(tmp_path) -> None:
    container = _Container()
    handlers = server_handlers(container)
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("x")
    args = argparse.Namespace(dest=str(tmp_path / "out"), force=False)

    with patch("orb.interface.server_command_handlers._ui_resolve_static_dir", return_value=static):
        await handlers.ui_export(args)

    assert container.log == []


@pytest.mark.asyncio
async def test_status_resolves_only_the_configuration_manager() -> None:
    container = _Container()
    handlers = server_handlers(container)

    with patch("orb.interface.server_daemon.status", return_value={"running": False}):
        await handlers.status(_args())

    assert container.log == ["ConfigurationManager"]


def test_scheduler_override_orders_manager_override_then_selector_invalidate() -> None:
    container = _Container()
    handlers = server_handlers(container)

    args = _args()
    args.scheduler = "hostfactory"
    handlers._resolve_configs(args)

    assert container.log == [
        "ConfigurationManager",
        "ConfigLifecyclePort",
        "override:hostfactory",
        "FormatSelector",
        "SchedulerStrategyFactory",
        "invalidate",
    ]
    assert "ResponseFormattingService" not in container.log


@pytest.mark.asyncio
async def test_failing_manager_provider_is_reported_once_by_the_command() -> None:
    container = _Container()
    container.services.pop(ConfigurationManager)

    with pytest.raises(Exception, match="Missing required key"):
        await server_handlers(container).stop(_args(timeout=None))


@pytest.mark.asyncio
async def test_recovery_failures_only_warn() -> None:
    container = _Container()
    container.services[
        ProvisioningOrchestrationService
    ].recover_stuck_acquiring_requests.side_effect = RuntimeError("boom")
    release = MagicMock()
    release.scan_and_enqueue = AsyncMock(side_effect=RuntimeError("release boom"))
    container.services[DeadlineReleaseService] = release

    await server_handlers(container)._run_startup_recovery()

    release.scan_and_enqueue.assert_awaited_once()


@pytest.mark.asyncio
async def test_missing_release_service_is_skipped() -> None:
    container = _Container()

    await server_handlers(container)._run_startup_recovery()

    container.services[
        ProvisioningOrchestrationService
    ].recover_stuck_acquiring_requests.assert_called_once()


@pytest.mark.asyncio
async def test_restart_runs_stop_then_start() -> None:
    order: list[str] = []
    handlers = server_handlers(_Container())
    with (
        patch.object(
            ServerHandlers, "stop", AsyncMock(side_effect=lambda a: order.append("stop") or {})
        ),
        patch.object(
            ServerHandlers, "start", AsyncMock(side_effect=lambda a: order.append("start") or {})
        ),
    ):
        await handlers.restart(_args())

    assert order == ["stop", "start"]


def test_application_closure_uses_the_handlers_container() -> None:
    container = _Container()
    handlers = server_handlers(container)

    with patch("orb.bootstrap.Application") as app_cls:
        handlers._application_factory("/tmp/x.json")

    app_cls.assert_called_once_with(
        config_path="/tmp/x.json", skip_validation=True, container=container
    )


# --- SIGHUP wiring in run_api_foreground ------------------------------------------------


async def _run_api(providers: dict[str, Any], installed: dict[int, Any], events: list[str]) -> None:
    from orb.interface.server_runtime import run_api_foreground

    server = MagicMock()
    server.serve = AsyncMock()

    def create_app(_cfg: Any) -> Any:
        events.append("app")
        return MagicMock()

    cfg = MagicMock(host="127.0.0.1", port=1, workers=1, log_level="info")
    with (
        patch("orb.api.server.create_fastapi_app", side_effect=create_app),
        patch("uvicorn.Config", return_value=MagicMock()),
        patch("uvicorn.Server", return_value=server),
        patch("signal.signal", side_effect=lambda s, h: installed.__setitem__(s, h)),
    ):
        await run_api_foreground(cfg, **providers)


@pytest.mark.asyncio
async def test_providers_are_called_after_the_app_is_built_manager_first() -> None:
    events: list[str] = []
    providers = {
        "config_manager_provider": lambda: events.append("cm") or MagicMock(),
        "format_selector_provider": lambda: events.append("selector") or MagicMock(),
    }

    await _run_api(providers, {}, events)

    assert events == ["app", "cm", "selector"]


@pytest.mark.asyncio
async def test_selector_failure_keeps_the_manager_and_reload_without_invalidate() -> None:
    cm = MagicMock()

    def broken() -> Any:
        raise RuntimeError("no selector")

    installed: dict[int, Any] = {}
    await _run_api(
        {"config_manager_provider": lambda: cm, "format_selector_provider": broken}, installed, []
    )
    installed[signal.SIGHUP](signal.SIGHUP, None)

    cm.reload.assert_called_once()


@pytest.mark.asyncio
async def test_sighup_resolves_nothing_and_the_factory_once() -> None:
    container = _Container()
    selector = _build_format_selector(container)
    cm = container.cm
    installed: dict[int, Any] = {}
    boom = MagicMock(side_effect=RuntimeError("signal-time container use"))

    with (
        patch("orb.infrastructure.di.container.get_container", boom),
        patch("orb.interface.server_runtime.get_logger", create=True),
    ):
        await _run_api(api_providers(cm, selector), installed, [])
        container.log.clear()
        installed[signal.SIGHUP](signal.SIGHUP, None)
        installed[signal.SIGHUP](signal.SIGHUP, None)

    assert cm.reload.call_count == 2
    assert container.log == ["invalidate", "invalidate"]
    assert container.factory.invalidate.call_count == 3  # startup + two SIGHUPs
    boom.assert_not_called()


def test_resolving_the_response_formatter_is_not_needed_to_invalidate() -> None:
    container = _Container()

    _build_format_selector(container).invalidate()

    assert ResponseFormattingService.__name__ not in container.log
    assert asyncio.iscoroutinefunction(ServerHandlers.start)
