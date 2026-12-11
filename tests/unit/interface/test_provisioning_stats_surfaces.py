"""The provisioning statistics operation renders the same body on REST, CLI and SDK."""

from __future__ import annotations

import argparse
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from orb.api.dependencies import (
    CurrentUser,
    get_current_user,
    get_provisioning_stats_orchestrator,
    get_request_formatter,
)
from orb.api.routers.observability import router as observability_router
from orb.application.dto.provisioning_stats import ProvisioningStatsDTO
from orb.application.services.orchestration.dtos import GetProvisioningStatsOutput
from orb.application.services.orchestration.get_provisioning_stats import (
    GetProvisioningStatsOrchestrator,
)
from orb.interface.catalog import OPERATION_CATALOG, Interface
from orb.interface.mcp.catalog_server import _MCP_TOOL_MIN_ROLE, list_catalog_tools
from orb.interface.request_query_handlers import RequestReadHandlers
from orb.interface.response_formatting_service import ResponseFormattingService

pytestmark = pytest.mark.unit

_STATS = ProvisioningStatsDTO(
    window="24h",
    groups=[
        {
            "provider_name": None,
            "template_id": "tpl-a",
            "status": "complete",
            "count": 2,
            "avg": 15.0,
            "p50": 10,
            "p95": 20,
        }
    ],
    total_count=2,
    skipped=0,
    truncated=False,
)
_OUTPUT = GetProvisioningStatsOutput(stats=_STATS)


def _formatter() -> ResponseFormattingService:
    from orb.infrastructure.scheduler.default.default_strategy import DefaultSchedulerStrategy

    return ResponseFormattingService(DefaultSchedulerStrategy(logger=MagicMock()))


def _client(role: str = "viewer") -> tuple[TestClient, AsyncMock]:
    orchestrator = AsyncMock()
    orchestrator.execute = AsyncMock(return_value=_OUTPUT)
    app = FastAPI()
    app.include_router(observability_router)
    app.dependency_overrides[get_provisioning_stats_orchestrator] = lambda: orchestrator
    app.dependency_overrides[get_request_formatter] = _formatter
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(username="u", role=role)
    return TestClient(app, raise_server_exceptions=False), orchestrator


def test_catalog_entry_is_exposed_everywhere_with_a_viewer_mcp_role():
    entry = OPERATION_CATALOG["get_provisioning_stats"]
    assert entry.exposed_on == frozenset(Interface)
    assert _MCP_TOOL_MIN_ROLE["get_provisioning_stats"] == "viewer"
    assert "get_provisioning_stats" in {t.name for t in list_catalog_tools()}


def test_rest_body_equals_the_catalog_body_and_forwards_filters():
    client, orchestrator = _client()
    resp = client.get(
        "/stats/provisioning", params={"window": "7d", "provider_name": "aws", "template_id": "t"}
    )
    assert resp.status_code == 200
    assert resp.json() == _STATS.to_dict()
    sent = orchestrator.execute.call_args[0][0]
    assert (sent.window, sent.provider_name, sent.template_id) == ("7d", "aws", "t")


def test_rest_requires_the_viewer_role():
    client, _ = _client(role="no_such_role")
    assert client.get("/stats/provisioning").status_code == 403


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
        stats_orchestrator=orchestrator,
        correlation_orchestrator=MagicMock(),
        query_bus=MagicMock(),
        formatter=_formatter(),
        scheduler=MagicMock(),
    )
    result = await handlers.get_provisioning_stats(
        argparse.Namespace(window="24h", template_id=None, provider_name=None)
    )
    assert result.data == _STATS.to_dict()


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
        GetProvisioningStatsOrchestrator: orchestrator,
        ResponseFormattingService: _formatter(),
        FormatSelector: selector,
    }[cls]
    assert await sdk.get_provisioning_stats(window="24h") == _STATS.to_dict()
