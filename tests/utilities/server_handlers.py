"""Run ``ServerHandlers`` in tests over a container supplied through ``args._container``."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

from orb.interface.server_command_handlers import ServerHandlers
from tests.utilities.cli_handlers import build_handler, handler_method

handle_server_start = handler_method(ServerHandlers, "start")
handle_server_stop = handler_method(ServerHandlers, "stop")
handle_server_status = handler_method(ServerHandlers, "status")
handle_server_restart = handler_method(ServerHandlers, "restart")
handle_server_reload = handler_method(ServerHandlers, "reload")
handle_server_logs = handler_method(ServerHandlers, "logs")
handle_server_ui_export = handler_method(ServerHandlers, "ui_export")


def server_handlers(container: Any = None) -> ServerHandlers:
    """Build ``ServerHandlers`` with the real wiring factory over ``container``."""
    return build_handler(ServerHandlers, container or MagicMock())


def resolve_configs(args: Any) -> Any:
    return server_handlers(getattr(args, "_container", None))._resolve_configs(args)


def build_runtime(args: Any) -> Any:
    return server_handlers(getattr(args, "_container", None))._build_runtime(args)


async def initialize_application(container: Any) -> None:
    await server_handlers(container)._initialize_application()


async def run_startup_recovery(container: Any) -> None:
    await server_handlers(container)._run_startup_recovery()


def schedule_startup_recovery(container: Any) -> Any:
    return server_handlers(container)._schedule_startup_recovery()


def api_providers(cm: Any = None, selector: Any = None) -> dict[str, Any]:
    """Keyword providers for ``run_api_foreground`` returning ``cm`` and ``selector``."""
    cm = MagicMock() if cm is None else cm
    selector = MagicMock() if selector is None else selector
    return {
        "config_manager_provider": lambda: cm,
        "format_selector_provider": lambda: selector,
    }
