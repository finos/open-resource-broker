"""The request correlation operation renders the same body on REST, CLI and SDK."""

from __future__ import annotations

import argparse
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from orb.api.dependencies import (
    CurrentUser,
    get_current_user,
    get_request_correlation_orchestrator,
    get_request_formatter,
)
from orb.api.routers.observability import router as observability_router
from orb.application.dto.request_correlation import RequestCorrelationDTO
from orb.application.services.orchestration.dtos import GetRequestCorrelationOutput
from orb.application.services.orchestration.get_request_correlation import (
    GetRequestCorrelationOrchestrator,
)
from orb.interface.catalog import OPERATION_CATALOG, Interface
from orb.interface.mcp.catalog_server import _MCP_TOOL_MIN_ROLE, list_catalog_tools
from orb.interface.request_query_handlers import RequestReadHandlers
from orb.interface.response_formatting_service import ResponseFormattingService

pytestmark = pytest.mark.unit

RID = "req-12345678-0000-0000-0000-000000000000"
_CORRELATION = RequestCorrelationDTO(
    request_id=RID,
    request={"request_id": RID, "status": "complete"},
    logs={"available": True, "reason": None, "items": [{"message": "hello"}]},
    traces={"available": False, "reason": "no backend configured", "items": []},
    metrics={"available": False, "reason": "no backend configured", "items": []},
)
_OUTPUT = GetRequestCorrelationOutput(correlation=_CORRELATION)


def _formatter() -> ResponseFormattingService:
    from orb.infrastructure.scheduler.default.default_strategy import DefaultSchedulerStrategy

    return ResponseFormattingService(DefaultSchedulerStrategy(logger=MagicMock()))


def _client(role: str = "viewer") -> tuple[TestClient, AsyncMock]:
    orchestrator = AsyncMock()
    orchestrator.execute = AsyncMock(return_value=_OUTPUT)
    app = FastAPI()
    app.include_router(observability_router)
    app.dependency_overrides[get_request_correlation_orchestrator] = lambda: orchestrator
    app.dependency_overrides[get_request_formatter] = _formatter
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(username="u", role=role)
    return TestClient(app, raise_server_exceptions=False), orchestrator


def test_catalog_entry_is_exposed_everywhere_with_a_viewer_mcp_role():
    entry = OPERATION_CATALOG["get_request_correlation"]
    assert entry.exposed_on == frozenset(Interface)
    assert _MCP_TOOL_MIN_ROLE["get_request_correlation"] == "viewer"
    assert "get_request_correlation" in {t.name for t in list_catalog_tools()}


def test_rest_body_equals_the_catalog_body():
    client, orchestrator = _client()
    resp = client.get(f"/requests/{RID}/correlation")
    assert resp.status_code == 200
    assert resp.json() == _CORRELATION.to_dict()
    assert orchestrator.execute.call_args[0][0].request_id == RID


def test_rest_returns_404_for_an_unknown_request():
    from orb.domain.base.exceptions import EntityNotFoundError

    client, orchestrator = _client()
    orchestrator.execute.side_effect = EntityNotFoundError("Request", RID)
    assert client.get(f"/requests/{RID}/correlation").status_code == 404


def test_rest_requires_the_viewer_role():
    client, _ = _client(role="no_such_role")
    assert client.get(f"/requests/{RID}/correlation").status_code == 403


@pytest.mark.asyncio
async def test_cli_handler_body_equals_the_rest_body():
    orchestrator = AsyncMock()
    orchestrator.execute = AsyncMock(return_value=_OUTPUT)
    handlers = RequestReadHandlers(
        status_orchestrator=MagicMock(),
        list_requests_orchestrator=MagicMock(),
        list_return_requests_orchestrator=MagicMock(),
        reclaimed_orchestrator=MagicMock(),
        watch_orchestrator=MagicMock(),
        stats_orchestrator=MagicMock(),
        correlation_orchestrator=orchestrator,
        query_bus=MagicMock(),
        formatter=_formatter(),
        scheduler=MagicMock(),
    )
    result = await handlers.get_request_correlation(argparse.Namespace(request_id=RID))
    assert result.data == _CORRELATION.to_dict()


@pytest.mark.asyncio
async def test_sdk_body_equals_the_rest_body():
    from orb.bootstrap.port_registrations import _build_format_selector
    from orb.interface.format_selection import FormatSelector
    from orb.sdk.client import ORBClient

    orchestrator = MagicMock()
    orchestrator.execute = AsyncMock(return_value=_OUTPUT)
    sdk = ORBClient(config={"provider_type": "aws"})
    sdk._initialized = True
    sdk._container = container = MagicMock()
    selector = _build_format_selector(container)
    container.get.side_effect = lambda cls: {
        GetRequestCorrelationOrchestrator: orchestrator,
        ResponseFormattingService: _formatter(),
        FormatSelector: selector,
    }[cls]
    assert await sdk.get_request_correlation(request_id=RID) == _CORRELATION.to_dict()
