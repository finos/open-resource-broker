"""The embedded Reflex backend applies ``--scheduler`` and uses the container's manager."""

from __future__ import annotations

import ast
import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from orb.config.managers.configuration_manager import ConfigurationManager
from orb.domain.base.ports import ConfigLifecyclePort
from orb.interface.format_selection import FormatSelector

_APP_PY = Path(__file__).parent.parent.parent / "src" / "orb" / "ui" / "app.py"
_FUNCTIONS = ("_apply_scheduler_override", "_initialize_orb_application_sync")


@pytest.fixture
def ui_app():
    """The two bootstrap functions of ``orb.ui.app``, loaded without its module-level ``rx.App``.

    The Reflex stub in conftest cannot satisfy that module's import-time calls, so
    the functions are compiled from source (as test_app_static_resolver does).
    """
    source = _APP_PY.read_text()
    nodes = [
        n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name in _FUNCTIONS
    ]
    namespace: dict = {"os": os}
    module = ast.Module(body=nodes, type_ignores=[])
    exec(compile(module, str(_APP_PY), "exec"), namespace)
    return MagicMock(**{name: namespace[name] for name in _FUNCTIONS})


def _container(log: list[str]) -> MagicMock:
    lifecycle = MagicMock()
    lifecycle.override_scheduler_strategy.side_effect = lambda s: log.append(f"override:{s}")
    selector = MagicMock()
    selector.invalidate.side_effect = lambda: log.append("invalidate")
    manager = MagicMock()
    services = {
        ConfigLifecyclePort: lifecycle,
        FormatSelector: selector,
        ConfigurationManager: manager,
    }
    container = MagicMock()
    container.manager = manager

    def get(port):
        log.append(f"get:{getattr(port, '__name__', port)}")
        return services[port]

    container.get.side_effect = get
    return container


def test_scheduler_override_reaches_the_config_before_the_selector_is_dropped(ui_app, monkeypatch):
    monkeypatch.setenv("ORB_SCHEDULER_OVERRIDE", "my-sched")
    log: list[str] = []

    ui_app._apply_scheduler_override(_container(log))

    assert log == [
        "get:ConfigLifecyclePort",
        "override:my-sched",
        "get:FormatSelector",
        "invalidate",
    ]


def test_no_scheduler_override_touches_nothing(ui_app, monkeypatch):
    monkeypatch.delenv("ORB_SCHEDULER_OVERRIDE", raising=False)
    log: list[str] = []

    ui_app._apply_scheduler_override(_container(log))

    assert log == []


def test_bootstrap_applies_the_override_first_and_reuses_the_container_manager(ui_app, monkeypatch):
    monkeypatch.setenv("ORB_SCHEDULER_OVERRIDE", "my-sched")
    log: list[str] = []
    container = _container(log)
    app_instance = MagicMock()
    app_instance.initialize = AsyncMock(side_effect=lambda: log.append("initialize") or True)

    with (
        patch("orb.infrastructure.di.container.get_container", return_value=container),
        patch("orb.bootstrap.Application", return_value=app_instance) as app_cls,
    ):
        assert ui_app._initialize_orb_application_sync() is True

    app_cls.assert_called_once_with(
        config_manager=container.manager, skip_validation=True, container=container
    )
    assert log.index("override:my-sched") < log.index("initialize")
