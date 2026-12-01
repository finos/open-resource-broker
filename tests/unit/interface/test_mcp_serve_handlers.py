"""The MCP serve handler and the per-call collaborators it hands to the server."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest

from orb.application.services.orchestration.dtos import ListMachinesOutput
from orb.cli import handler_wiring
from orb.infrastructure.scheduler.default.default_strategy import DefaultSchedulerStrategy
from orb.interface.catalog import OPERATION_CATALOG, Interface
from orb.interface.mcp import catalog_server
from orb.interface.mcp.serve_handlers import McpServeHandlers
from orb.interface.response_formatting_service import ResponseFormattingService
from tests.unit.cli.test_handler_wiring import _RecordingContainer
from tests.unit.interface.test_mcp_catalog_server import _call_tool

pytestmark = [pytest.mark.unit]


def _exposed() -> dict[str, Any]:
    return {k: e for k, e in OPERATION_CATALOG.items() if Interface.MCP in e.exposed_on}


def _handlers(container: Any) -> McpServeHandlers:
    handler_wiring.register_mcp_handlers(container)
    return container.get(McpServeHandlers)


def test_building_the_handler_resolves_nothing() -> None:
    container = _RecordingContainer()

    _handlers(container)

    assert container.resolved == []


def test_the_orchestrator_map_holds_exactly_the_exposed_catalog_keys() -> None:
    container = _RecordingContainer()

    orchestrators = handler_wiring.orchestrators_for(container)

    assert set(orchestrators) == set(_exposed())
    assert container.resolved == []


def test_an_orchestrator_thunk_resolves_its_class_on_each_call() -> None:
    container = _RecordingContainer()
    orchestrators = handler_wiring.orchestrators_for(container)
    key, entry = next(iter(_exposed().items()))

    orchestrators[key]()
    orchestrators[key]()

    assert container.resolved == [entry.orchestrator, entry.orchestrator]


def test_the_application_factory_builds_the_application_over_the_same_container(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import orb.bootstrap as bootstrap

    seen: list[dict[str, Any]] = []
    monkeypatch.setattr(bootstrap, "Application", lambda **kw: seen.append(kw) or object())
    container = _RecordingContainer()

    _handlers(container)._application_factory()

    assert seen == [{"container": container}]


@pytest.fixture
def served() -> tuple[Any, list[str]]:
    """A server over recording collaborators, and the order they were called in."""
    calls: list[str] = []

    async def execute(dto: Any) -> Any:
        calls.append("execute")
        return ListMachinesOutput(machines=[], count=0, next_cursor=None, total_count=0)

    orchestrator = SimpleNamespace(execute=execute)
    formatter = ResponseFormattingService(DefaultSchedulerStrategy(logger=MagicMock()))

    def orchestrator_thunk() -> Any:
        calls.append("orchestrator")
        return orchestrator

    def select(name: str | None) -> Any:
        calls.append("selector")
        return formatter

    server = catalog_server.build_server(
        {"list_machines": orchestrator_thunk},
        lambda: SimpleNamespace(select=select),  # type: ignore[arg-type,return-value]  # stub
    )
    return server, calls


@pytest.mark.asyncio
async def test_a_tool_call_resolves_the_orchestrator_then_the_selector_then_executes(
    served: tuple[Any, list[str]],
) -> None:
    server, calls = served

    result = await _call_tool(server, "list_machines", {})

    assert result.is_error is False
    assert calls == ["orchestrator", "selector", "execute"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "arguments"),
    [("no_such_tool", {}), ("list_machines", {"limit": "not-a-number"})],
)
async def test_unknown_and_invalid_calls_resolve_nothing(
    served: tuple[Any, list[str]], name: str, arguments: dict[str, Any]
) -> None:
    server, calls = served

    result = await _call_tool(server, name, arguments)

    assert result.is_error is True
    assert calls == []


@pytest.mark.asyncio
async def test_a_failing_orchestrator_or_selector_is_an_error_result_not_a_raise() -> None:
    def boom() -> Any:
        raise RuntimeError("cannot resolve")

    failing_orchestrator = catalog_server.build_server({"list_machines": boom}, lambda: Mock())
    failing_selector = catalog_server.build_server(
        {"list_machines": lambda: AsyncMock()},
        boom,  # type: ignore[arg-type]  # provider that raises
    )

    for server in (failing_orchestrator, failing_selector):
        result = await _call_tool(server, "list_machines", {})
        assert result.is_error is True
        assert "list_machines failed: cannot resolve" in result.content[0].text
