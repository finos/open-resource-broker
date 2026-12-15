"""Flat command registry for CLI dispatch.

Maps (resource, action) pairs to handler callables.
Replaces the 3-tier dispatch in CLICommandFactoryOrchestrator._route_command.
"""

from __future__ import annotations

import argparse
from typing import Any, Callable, TypeVar

Handler = Callable[[argparse.Namespace], Any]

# Registers a command group's handler classes in a container; idempotent.
GroupRegistrar = Callable[[Any], None]

_H = TypeVar("_H")

# Singular → plural aliases
_ALIASES: dict[str, str] = {
    "template": "templates",
    "request": "requests",
    "machine": "machines",
    "provider": "providers",
    "infra": "infrastructure",
}

_REGISTRY: dict[tuple[str, str], Handler] = {}


def register(resource: str, action: str, handler: Handler) -> None:
    """Register a handler for (resource, action)."""
    _REGISTRY[(resource, action)] = handler


def lookup(resource: str, action: str) -> Handler | None:
    """Resolve aliases and return the handler, or None if not found."""
    resolved = _ALIASES.get(resource, resource)
    return _REGISTRY.get((resolved, action))


def _current_container() -> Any:
    """Return the process-wide container (the single dispatch-time lookup in this module)."""
    from orb.infrastructure.di.container import get_container

    return get_container()


def bind(handler_cls: type[_H], method: str, *, group: GroupRegistrar) -> Handler:
    """Return a CLI handler that runs ``handler_cls.method`` on a container-built instance.

    The handler class is registered through ``group`` on the current container and
    resolved at dispatch time, so importing the registry never builds a container.
    Only the resolution is wrapped by the interface exception decorator; the
    awaited method keeps its own, so a failure is handled once.
    """
    from orb.infrastructure.error.decorators import handle_interface_exceptions

    @handle_interface_exceptions(context=f"{handler_cls.__name__}.{method}", interface_type="cli")
    def _resolve() -> _H:
        container = _current_container()
        group(container)
        return container.get(handler_cls)

    async def _bound(args: argparse.Namespace) -> Any:
        handler = _resolve()
        return await getattr(handler, method)(args)

    _bound.__name__ = f"{handler_cls.__name__}.{method}"
    # Lets tests and tooling see what a registry entry dispatches to.
    _bound.__dict__["target"] = (handler_cls, method)
    return _bound


def _make_bus_handler(factory_method_name: str) -> Handler:
    """Create an async handler that calls the named factory method and dispatches to the bus."""

    async def _handler(args: argparse.Namespace) -> Any:
        import inspect

        from orb.application.dto.base import BaseCommand
        from orb.application.ports.command_bus_port import CommandBusPort
        from orb.application.ports.query_bus_port import QueryBusPort
        from orb.cli.factories.cli_command_factory_orchestrator import CLICommandFactoryOrchestrator

        orchestrator = CLICommandFactoryOrchestrator()

        # Try query first, then command
        factory_fn = getattr(orchestrator, f"create_{factory_method_name}_query", None)
        if factory_fn is None:
            factory_fn = getattr(orchestrator, f"create_{factory_method_name}_command", None)
        if factory_fn is None:
            raise ValueError(f"No factory method for: {factory_method_name}")

        # Build kwargs from args — pass only what the factory method accepts.
        # For each parameter k, check args_dict[k] first (positional), then
        # args_dict['flag_'+k] as fallback (e.g. --machine-id stored as flag_machine_id).
        sig = inspect.signature(factory_fn)
        args_dict = vars(args).copy()
        kwargs = {}
        for k in sig.parameters:
            if k in args_dict and args_dict[k] is not None:
                kwargs[k] = args_dict[k]
            elif f"flag_{k}" in args_dict and args_dict[f"flag_{k}"] is not None:
                kwargs[k] = args_dict[f"flag_{k}"]
        cqrs_obj = factory_fn(**kwargs)

        container = _current_container()
        if isinstance(cqrs_obj, BaseCommand):
            return await container.get(CommandBusPort).execute(cqrs_obj)
        else:
            return await container.get(QueryBusPort).execute(cqrs_obj)

    _handler.__name__ = f"bus_handler_{factory_method_name}"
    return _handler


def build_registry() -> None:
    """Populate _REGISTRY with all (resource, action) → handler pairs."""
    if _REGISTRY:
        return

    # --- init ---
    from orb.cli.handler_wiring import register_init_handlers
    from orb.interface.init_command_handler import InitHandlers

    register("init", "*", bind(InitHandlers, "handle", group=register_init_handlers))

    # --- mcp ---
    # The MCP server needs the optional ``mcp`` extra. Skip registering its
    # commands when the extra is not installed so the rest of the CLI still
    # loads; ``orb mcp`` then reports an unknown command rather than the whole
    # registry failing to build.
    # Handlers are wrapped so the MCP stack is only imported when an ``orb mcp``
    # command actually runs.
    import importlib.util

    if importlib.util.find_spec("mcp") is not None:

        async def _mcp_validate(args: Any) -> Any:
            from orb.interface.mcp.catalog_server import handle_mcp_validate

            return await handle_mcp_validate(args)

        from orb.cli.handler_wiring import register_mcp_handlers
        from orb.interface.mcp.serve_handlers import McpServeHandlers

        register("mcp", "serve", bind(McpServeHandlers, "serve", group=register_mcp_handlers))
        register("mcp", "validate", _mcp_validate)

    # --- infrastructure ---
    from orb.cli.handler_wiring import register_infrastructure_handlers
    from orb.interface.infrastructure_command_handler import InfrastructureHandlers

    def _infrastructure(method: str) -> Handler:
        return bind(InfrastructureHandlers, method, group=register_infrastructure_handlers)

    register("infrastructure", "discover", _infrastructure("discover"))
    register("infrastructure", "show", _infrastructure("show"))
    register("infrastructure", "validate", _infrastructure("validate"))

    # --- providers ---
    from orb.cli.handler_wiring import (
        register_provider_config_handlers,
        register_system_handlers,
    )
    from orb.interface.provider_config_handler import ProviderConfigHandler
    from orb.interface.provider_scaffold_handler import handle_provider_scaffold
    from orb.interface.system_command_handlers import SystemHandlers

    def _provider_config(method: str) -> Handler:
        return bind(ProviderConfigHandler, method, group=register_provider_config_handlers)

    def _system(method: str) -> Handler:
        return bind(SystemHandlers, method, group=register_system_handlers)

    register("providers", "add", _provider_config("add"))
    register("providers", "scaffold", handle_provider_scaffold)
    register("providers", "remove", _provider_config("remove"))
    register("providers", "update", _provider_config("update"))
    register("providers", "set-default", _provider_config("set_default"))
    register("providers", "get-default", _provider_config("get_default"))
    register("providers", "get", _provider_config("get"))
    register("providers", "show", _provider_config("show"))
    register("providers", "list", _system("list_providers"))
    register("providers", "health", _system("provider_health"))
    register("providers", "metrics", _system("provider_metrics"))
    register("providers", "exec", _system("execute_provider_operation"))
    register("providers", "select", _system("select_provider_strategy"))

    # --- system ---
    register("system", "status", _system("system_status"))
    register("system", "health", _system("system_health"))
    register("system", "metrics", _system("system_metrics"))
    register("system", "reload", _system("reload_provider_config"))

    # --- server (process lifecycle) ---
    from orb.cli.handler_wiring import register_server_handlers
    from orb.interface.server_command_handlers import ServerHandlers

    def _server(method: str) -> Handler:
        return bind(ServerHandlers, method, group=register_server_handlers)

    register("server", "start", _server("start"))
    register("server", "stop", _server("stop"))
    register("server", "status", _server("status"))
    register("server", "restart", _server("restart"))
    register("server", "reload", _server("reload"))
    register("server", "logs", _server("logs"))
    register("server", "ui-export", _server("ui_export"))

    # --- auth (local login credential) ---
    from orb.cli.handler_wiring import register_auth_handlers
    from orb.interface.auth_command_handlers import AuthHandlers

    register(
        "auth", "set-password", bind(AuthHandlers, "set_password", group=register_auth_handlers)
    )

    # --- templates ---
    from orb.cli.handler_wiring import register_template_handlers
    from orb.interface.template_command_handlers import (
        TemplateReadHandlers,
        TemplateWriteHandlers,
    )
    from orb.interface.templates_generate_handler import TemplatesGenerateHandler

    def _template_queries(method: str) -> Handler:
        return bind(TemplateReadHandlers, method, group=register_template_handlers)

    def _template_commands(method: str) -> Handler:
        return bind(TemplateWriteHandlers, method, group=register_template_handlers)

    register("templates", "list", _template_queries("list_templates"))
    register("templates", "show", _template_queries("get_template"))
    register("templates", "create", _template_commands("create_template"))
    register("templates", "update", _template_commands("update_template"))
    register("templates", "delete", _template_commands("delete_template"))
    register("templates", "validate", _template_queries("validate_template"))
    register("templates", "refresh", _template_commands("refresh_templates"))
    register(
        "templates",
        "generate",
        bind(TemplatesGenerateHandler, "handle", group=register_template_handlers),
    )
    register("templates", "get-bulk", _template_queries("get_multiple_templates"))

    # --- requests ---
    from orb.cli.handler_wiring import register_request_handlers
    from orb.interface.request_command_handlers import RequestWriteHandlers
    from orb.interface.request_query_handlers import RequestReadHandlers

    def _request_queries(method: str) -> Handler:
        return bind(RequestReadHandlers, method, group=register_request_handlers)

    def _request_commands(method: str) -> Handler:
        return bind(RequestWriteHandlers, method, group=register_request_handlers)

    register("requests", "show", _request_queries("get_request_status"))
    register("requests", "status", _request_queries("get_request_status"))
    register("requests", "list", _request_queries("list_requests"))
    register("requests", "stats", _request_queries("get_provisioning_stats"))
    register("requests", "correlation", _request_queries("get_request_correlation"))
    register("requests", "cancel", _request_commands("cancel_request"))
    register("requests", "confirm-terminated", _request_commands("confirm_terminated"))
    register("requests", "list-returns", _request_queries("get_return_requests"))
    register("requests", "watch", _request_queries("watch_request_status"))
    register("requests", "get-bulk", _request_queries("get_multiple_requests"))

    # --- machines ---
    from orb.cli.handler_wiring import register_machine_handlers
    from orb.interface.machine_command_handlers import MachineHandlers

    def _machines(method: str) -> Handler:
        return bind(MachineHandlers, method, group=register_machine_handlers)

    register("machines", "list", _machines("list_machines"))
    register("machines", "show", _machines("get_machine"))
    register("machines", "status", _machines("get_machine_status"))
    register("machines", "request", _request_commands("request_machines"))
    register("machines", "return", _request_commands("request_return_machines"))
    register("machines", "terminate", _request_commands("request_return_machines"))
    register("machines", "stop", _machines("stop_machines"))
    register("machines", "start", _machines("start_machines"))
    register("machines", "get-bulk", _machines("get_multiple_machines"))

    # --- scheduler ---
    from orb.cli.handler_wiring import register_scheduler_handlers
    from orb.interface.scheduler_command_handlers import SchedulerHandlers

    def _scheduler(method: str) -> Handler:
        return bind(SchedulerHandlers, method, group=register_scheduler_handlers)

    register("scheduler", "list", _scheduler("list_scheduler_strategies"))
    register("scheduler", "show", _scheduler("show_scheduler_config"))
    register("scheduler", "validate", _scheduler("validate_scheduler_config"))

    # --- storage ---
    from orb.cli.handler_wiring import register_storage_handlers
    from orb.interface.storage_command_handlers import StorageHandlers

    def _storage(method: str) -> Handler:
        return bind(StorageHandlers, method, group=register_storage_handlers)

    register("storage", "list", _storage("list_storage_strategies"))
    register("storage", "show", _storage("show_storage_config"))
    register("storage", "health", _storage("storage_health"))
    register("storage", "metrics", _storage("storage_metrics"))
    register("storage", "migrate", _storage("storage_migrate"))
    register("storage", "test", _storage("test_storage"))
    register("storage", "validate", _storage("validate_storage_config"))

    from orb.cli.handler_wiring import register_storage_transfer_handlers
    from orb.interface.storage_transfer_handlers import StorageTransferHandlers

    def _transfer(method: str) -> Handler:
        return bind(StorageTransferHandlers, method, group=register_storage_transfer_handlers)

    register("storage", "export", _transfer("storage_export"))
    register("storage", "import", _transfer("storage_import"))
    register("storage", "backup", _transfer("storage_backup"))
    register("storage", "restore", _transfer("storage_restore"))
    register("storage", "wipe", _transfer("storage_wipe"))
    register("storage", "compact", _transfer("storage_compact"))

    # --- config ---
    from orb.cli.handler_wiring import register_config_handlers
    from orb.interface.config_command_handlers import ConfigHandlers

    def _config(method: str) -> Handler:
        return bind(ConfigHandlers, method, group=register_config_handlers)

    register("config", "show", _config("get_system_config"))
    register("config", "get", _config("get_configuration"))
    register("config", "set", _config("set_configuration"))
    register("config", "validate", _config("validate_provider_config"))
    register("config", "reload", _system("reload_provider_config"))
