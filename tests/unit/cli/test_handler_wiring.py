"""CLI handler classes are wired through the container and receive no container."""

from __future__ import annotations

import importlib
import inspect
import json
import subprocess
import sys
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from orb.cli import handler_wiring
from orb.infrastructure.di.container import DIContainer, create_container
from orb.interface.catalog import OPERATION_CATALOG, Interface

# Each group registrar and the handler classes it must make resolvable.
GROUPS: dict[Callable[[Any], None], list[tuple[str, str]]] = {
    handler_wiring.register_request_handlers: [
        ("orb.interface.request_command_handlers", "RequestWriteHandlers"),
        ("orb.interface.request_query_handlers", "RequestReadHandlers"),
    ],
    handler_wiring.register_machine_handlers: [
        ("orb.interface.machine_command_handlers", "MachineHandlers"),
    ],
    handler_wiring.register_template_handlers: [
        ("orb.interface.template_command_handlers", "TemplateReadHandlers"),
        ("orb.interface.template_command_handlers", "TemplateWriteHandlers"),
        ("orb.interface.templates_generate_handler", "TemplatesGenerateHandler"),
    ],
    handler_wiring.register_config_handlers: [
        ("orb.interface.config_command_handlers", "ConfigHandlers"),
    ],
    handler_wiring.register_scheduler_handlers: [
        ("orb.interface.scheduler_command_handlers", "SchedulerHandlers"),
    ],
    handler_wiring.register_storage_handlers: [
        ("orb.interface.storage_command_handlers", "StorageHandlers"),
    ],
    handler_wiring.register_system_handlers: [
        ("orb.interface.health_command_handler", "HealthHandlers"),
        ("orb.interface.provider_config_handler", "ProviderConfigHandler"),
        ("orb.interface.provider_resource_release", "ProviderInitResourceReleaser"),
        ("orb.interface.system_command_handlers", "SystemHandlers"),
    ],
    handler_wiring.register_provider_config_handlers: [
        ("orb.interface.provider_config_handler", "ProviderConfigHandler"),
        ("orb.interface.provider_resource_release", "ProviderInitResourceReleaser"),
    ],
    handler_wiring.register_infrastructure_handlers: [
        ("orb.interface.infrastructure_command_handler", "InfrastructureHandlers"),
        ("orb.interface.provider_resource_release", "ProviderInitResourceReleaser"),
    ],
    handler_wiring.register_init_handlers: [
        ("orb.interface.init_command_handler", "InitHandlers"),
        ("orb.interface.provider_resource_release", "ProviderInitResourceReleaser"),
    ],
    handler_wiring.register_server_handlers: [
        ("orb.interface.server_command_handlers", "ServerHandlers"),
    ],
    handler_wiring.register_mcp_handlers: [
        ("orb.interface.mcp.serve_handlers", "McpServeHandlers"),
    ],
    handler_wiring.register_storage_transfer_handlers: [
        ("orb.interface.storage_transfer_handlers", "StorageTransferHandlers"),
    ],
}

HANDLER_CLASSES = [
    getattr(importlib.import_module(module), name)
    for classes in GROUPS.values()
    for module, name in classes
]

# (class, attribute holding the orchestrator, operation catalog key it must match)
ORCHESTRATOR_PARAMETERS = [
    ("RequestWriteHandlers", "_acquire_orchestrator", "request_machines"),
    ("RequestWriteHandlers", "_return_orchestrator", "return_machines"),
    ("RequestWriteHandlers", "_cancel_orchestrator", "cancel_request"),
    ("RequestWriteHandlers", "_confirm_orchestrator", "confirm_terminated"),
    ("RequestReadHandlers", "_status_orchestrator", "get_request_status"),
    ("RequestReadHandlers", "_list_requests_orchestrator", "list_requests"),
    ("RequestReadHandlers", "_list_return_requests_orchestrator", "list_return_requests"),
    ("RequestReadHandlers", "_reclaimed_orchestrator", "list_reclaimed_machines"),
    ("MachineHandlers", "_list_orchestrator", "list_machines"),
    ("MachineHandlers", "_get_orchestrator", "get_machine"),
    ("MachineHandlers", "_stop_orchestrator", "stop_machines"),
    ("MachineHandlers", "_start_orchestrator", "start_machines"),
    ("TemplateReadHandlers", "_list_orchestrator", "list_templates"),
    ("TemplateReadHandlers", "_get_orchestrator", "get_template"),
    ("TemplateReadHandlers", "_validate_orchestrator", "validate_template"),
    ("TemplateWriteHandlers", "_create_orchestrator", "create_template"),
    ("TemplateWriteHandlers", "_update_orchestrator", "update_template"),
    ("TemplateWriteHandlers", "_delete_orchestrator", "delete_template"),
    ("TemplateWriteHandlers", "_refresh_orchestrator", "refresh_templates"),
    ("SystemHandlers", "_provider_health_orchestrator", "get_provider_health"),
    ("SystemHandlers", "_list_providers_orchestrator", "list_providers"),
    ("SystemHandlers", "_provider_config_orchestrator", "get_provider_config"),
    ("SystemHandlers", "_provider_metrics_orchestrator", "get_provider_metrics"),
]


class _Requested:
    """Stands in for a resolved service and remembers which type was asked for."""

    def __init__(self, requested: type) -> None:
        self.requested = requested


class _RecordingContainer:
    """Container double that records registrations and every type it is asked for."""

    def __init__(self) -> None:
        self.factories: dict[type, Any] = {}
        self.resolved: list[type] = []
        self.registrations: list[type] = []
        self._instances: dict[type, Any] = {}

    def is_registered(self, cls: type) -> bool:
        return cls in self.factories

    def register_singleton(self, cls: type, factory: Any) -> None:
        self.registrations.append(cls)
        self.factories[cls] = factory

    def get(self, cls: type) -> Any:
        if cls in self.factories:
            if cls not in self._instances:
                self._instances[cls] = self.factories[cls](self)
            return self._instances[cls]
        self.resolved.append(cls)
        return _Requested(cls)


@pytest.fixture(scope="module")
def bootstrapped_container(tmp_path_factory: pytest.TempPathFactory) -> Iterator[DIContainer]:
    importlib.import_module("orb.bootstrap")  # registers the container factory
    config_dir = tmp_path_factory.mktemp("orb-config")
    mp = pytest.MonkeyPatch()
    mp.setenv("ORB_CONFIG_DIR", str(config_dir))
    mp.setenv("ORB_ROOT_DIR", str(config_dir))
    try:
        yield create_container()
    finally:
        mp.undo()


@pytest.mark.unit
@pytest.mark.cli
@pytest.mark.parametrize("registrar", list(GROUPS), ids=lambda r: r.__name__)
def test_every_handler_resolves_from_a_bootstrapped_container(
    bootstrapped_container: DIContainer, registrar: Callable[[Any], None]
) -> None:
    registrar(bootstrapped_container)

    for module, name in GROUPS[registrar]:
        handler_cls = getattr(importlib.import_module(module), name)
        assert isinstance(bootstrapped_container.get(handler_cls), handler_cls)


@pytest.mark.unit
@pytest.mark.cli
@pytest.mark.parametrize("registrar", list(GROUPS), ids=lambda r: r.__name__)
def test_a_registrar_run_twice_registers_each_class_once(registrar: Callable[[Any], None]) -> None:
    container = _RecordingContainer()

    registrar(container)
    registrar(container)

    expected = [getattr(importlib.import_module(m), n) for m, n in GROUPS[registrar]]
    assert sorted(c.__name__ for c in container.registrations) == sorted(
        c.__name__ for c in expected
    )


@pytest.mark.unit
@pytest.mark.cli
@pytest.mark.parametrize("handler_cls", HANDLER_CLASSES, ids=lambda c: c.__name__)
def test_constructors_take_no_container(handler_cls: type) -> None:
    for name, param in inspect.signature(handler_cls.__init__).parameters.items():
        assert not name.lower().endswith("container"), f"{handler_cls.__name__}.{name}"
        assert "ContainerPort" not in str(param.annotation), f"{handler_cls.__name__}.{name}"


@pytest.mark.unit
@pytest.mark.cli
def test_lazy_providers_are_not_called_while_a_handler_is_built() -> None:
    container = _RecordingContainer()
    handler_wiring.register_storage_handlers(container)
    handler_wiring.register_template_handlers(container)
    template_read = next(c for c in container.factories if c.__name__ == "TemplateReadHandlers")
    storage = next(c for c in container.factories if c.__name__ == "StorageHandlers")
    generate = next(c for c in container.factories if c.__name__ == "TemplatesGenerateHandler")

    container.get(storage)
    container.get(template_read)
    container.get(generate)

    resolved = {c.__name__ for c in container.resolved}
    assert resolved.isdisjoint({"ConfigurationManager", "TemplateGenerationService", "ConsolePort"})


# Handler class and the services it receives as providers: none may be resolved while it is built.
LAZY_SERVICES = [
    (
        "HealthHandlers",
        {
            "SchedulerPort",
            "ConfigPathsPort",
            "ProviderConfigPort",
            "HealthCheckPort",
            "TemplateRepository",
            "ProviderRegistryService",
            "ConsolePort",
        },
    ),
    ("InfrastructureHandlers", {"ProviderDiscoveryPort", "ConsolePort"}),
    ("InitHandlers", {"ProviderRegistryPort"}),
    (
        "ProviderConfigHandler",
        {"ProviderSelectionPort", "ResponseFormattingService", "ProviderRegistryService"},
    ),
    ("ProviderInitResourceReleaser", {"ProviderRegistryPort"}),
    ("SystemHandlers", {"ProviderRegistryService"}),
    (
        "ServerHandlers",
        {
            "ConfigurationManager",
            "ConfigLifecyclePort",
            "FormatSelector",
            "ProvisioningOrchestrationService",
            "DeadlineReleaseService",
        },
    ),
    (
        "McpServeHandlers",
        {"ConfigValuePort", "FormatSelector"}
        | {
            entry.orchestrator.__name__
            for entry in OPERATION_CATALOG.values()
            if Interface.MCP in entry.exposed_on
        },
    ),
]


@pytest.mark.unit
@pytest.mark.cli
@pytest.mark.parametrize(("class_name", "lazy"), LAZY_SERVICES, ids=[n for n, _ in LAZY_SERVICES])
def test_services_reached_inside_guarded_blocks_are_not_resolved_when_a_handler_is_built(
    class_name: str, lazy: set[str]
) -> None:
    container = _RecordingContainer()
    for registrar in GROUPS:
        registrar(container)
    handler_cls = next(c for c in container.factories if c.__name__ == class_name)

    container.get(handler_cls)

    assert {c.__name__ for c in container.resolved}.isdisjoint(lazy)


@pytest.mark.unit
@pytest.mark.cli
@pytest.mark.parametrize(("class_name", "attribute", "key"), ORCHESTRATOR_PARAMETERS)
def test_orchestrator_parameters_match_the_operation_catalog(
    class_name: str, attribute: str, key: str
) -> None:
    container = _RecordingContainer()
    for registrar in GROUPS:
        registrar(container)
    handler_cls = next(c for c in container.factories if c.__name__ == class_name)

    handler = container.get(handler_cls)

    assert getattr(handler, attribute).requested is OPERATION_CATALOG[key].orchestrator


@pytest.mark.unit
@pytest.mark.cli
def test_core_bootstrap_does_not_import_cli_wiring_or_mcp() -> None:
    probe = (
        "import json, os, sys, tempfile\n"
        "d = tempfile.mkdtemp()\n"
        "os.environ['ORB_CONFIG_DIR'] = d\n"
        "os.environ['ORB_ROOT_DIR'] = d\n"
        "import orb.bootstrap\n"
        "from orb.infrastructure.di.container import create_container\n"
        "create_container()\n"
        "print(json.dumps(sorted(m for m in sys.modules if m == 'mcp' or "
        "m.startswith(('mcp.', 'orb.interface.mcp', 'orb.cli.handler_wiring')))))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-I", "-c", probe], capture_output=True, text=True, timeout=180
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout.strip().splitlines()[-1]) == []


@pytest.mark.unit
@pytest.mark.cli
def test_the_generate_early_path_loads_only_the_template_group() -> None:
    probe = (
        "import json, sys\n"
        "from orb.cli.handler_wiring import register_template_handlers\n"
        "from orb.cli.registry import bind\n"
        "from orb.interface.templates_generate_handler import TemplatesGenerateHandler\n"
        "bind(TemplatesGenerateHandler, 'handle', group=register_template_handlers)\n"
        "from orb.infrastructure.di.container import DIContainer\n"
        "c = DIContainer()\n"
        "register_template_handlers(c)\n"
        "other = ('request_command_handlers', 'request_query_handlers', 'machine_command_handlers',"
        " 'config_command_handlers', 'scheduler_command_handlers', 'storage_command_handlers',"
        " 'system_command_handlers', 'init_command_handler', 'server_command_handlers')\n"
        "print(json.dumps(sorted(m for m in sys.modules if m.startswith('orb.interface.') and "
        "m.rsplit('.', 1)[-1] in other or m == 'mcp')))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-I", "-c", probe], capture_output=True, text=True, timeout=180
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout.strip().splitlines()[-1]) == []


@pytest.mark.unit
@pytest.mark.cli
def test_the_init_early_path_loads_only_the_init_group() -> None:
    probe = (
        "import json, sys\n"
        "from orb.cli.handler_wiring import register_init_handlers\n"
        "from orb.cli.registry import bind\n"
        "from orb.interface.init_command_handler import InitHandlers\n"
        "bind(InitHandlers, 'handle', group=register_init_handlers)\n"
        "from orb.infrastructure.di.container import DIContainer\n"
        "c = DIContainer()\n"
        "register_init_handlers(c)\n"
        "other = ('request_command_handlers', 'request_query_handlers', 'machine_command_handlers',"
        " 'config_command_handlers', 'scheduler_command_handlers', 'storage_command_handlers',"
        " 'system_command_handlers', 'health_command_handler', 'provider_config_handler',"
        " 'infrastructure_command_handler', 'template_command_handlers',"
        " 'templates_generate_handler', 'server_command_handlers')\n"
        "print(json.dumps(sorted(m for m in sys.modules if m.startswith('orb.interface.') and "
        "m.rsplit('.', 1)[-1] in other or m == 'mcp')))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-I", "-c", probe], capture_output=True, text=True, timeout=180
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout.strip().splitlines()[-1]) == []


@pytest.mark.unit
@pytest.mark.cli
@pytest.mark.parametrize(
    "class_name", sorted({name for name, _, _ in ORCHESTRATOR_PARAMETERS}), ids=str
)
def test_a_handler_class_resolves_its_orchestrators_when_it_is_built(class_name: str) -> None:
    container = _RecordingContainer()
    for registrar in GROUPS:
        registrar(container)
    handler_cls = next(c for c in container.factories if c.__name__ == class_name)

    container.get(handler_cls)

    expected = {
        OPERATION_CATALOG[key].orchestrator
        for name, _, key in ORCHESTRATOR_PARAMETERS
        if name == class_name
    }
    assert expected <= set(container.resolved)


@pytest.mark.unit
@pytest.mark.cli
def test_templates_generate_with_an_unbuildable_container_reports_one_line(tmp_path) -> None:
    (tmp_path / "config.json").write_text("{not json", encoding="utf-8")
    env = {
        "PATH": "/usr/bin:/bin",
        "ORB_CONFIG_DIR": str(tmp_path),
        "ORB_ROOT_DIR": str(tmp_path),
        "HOME": str(tmp_path),
    }
    proc = subprocess.run(
        [sys.executable, "-c", "from orb.run import cli_main; cli_main()", "templates", "generate"],
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
    )

    assert proc.returncode == 1
    assert proc.stdout == ""
    lines = [line for line in proc.stderr.splitlines() if line.strip()]
    assert len(lines) == 1 and lines[0].startswith("Fatal error:"), proc.stderr


@pytest.mark.unit
@pytest.mark.cli
def test_building_the_registry_does_not_load_the_mcp_stack() -> None:
    probe = (
        "import json, os, sys, tempfile\n"
        "d = tempfile.mkdtemp()\n"
        "os.environ['ORB_CONFIG_DIR'] = d\n"
        "os.environ['ORB_ROOT_DIR'] = d\n"
        "from orb.cli.registry import build_registry\n"
        "build_registry()\n"
        "print(json.dumps(sorted(m for m in sys.modules if m == 'mcp' or "
        "m.startswith('mcp.') or m == 'orb.interface.mcp.catalog_server')))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-I", "-c", probe], capture_output=True, text=True, timeout=180
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout.strip().splitlines()[-1]) == []


@pytest.mark.unit
@pytest.mark.cli
def test_storage_transfer_handlers_resolve_their_logger_and_config_lazily(
    bootstrapped_container: DIContainer,
) -> None:
    from orb.domain.base.ports import ConfigValuePort, LoggingPort
    from orb.interface.storage_transfer_handlers import StorageTransferHandlers

    handler_wiring.register_storage_transfer_handlers(bootstrapped_container)

    handler = bootstrapped_container.get(StorageTransferHandlers)

    assert handler._logger_provider() is bootstrapped_container.get(LoggingPort)
    assert handler._config_provider() is bootstrapped_container.get(ConfigValuePort)
