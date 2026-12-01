"""Unit tests for the observability router — machine metrics and request timeline."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from orb.api.dependencies import (
    get_current_user,
    get_event_log_repository,
    get_machine_metrics_orchestrator,
    get_machine_orchestrator,
    get_request_status_orchestrator,
)
from orb.api.routers.observability import router as observability_router
from orb.application.machine.dto import MachineMetricsDTO
from orb.application.services.orchestration.dtos import (
    GetMachineMetricsOutput,
    GetRequestStatusOutput,
)

# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


def _make_app(*, role: str = "viewer") -> FastAPI:
    from fastapi.responses import JSONResponse

    from orb.api.dependencies import CurrentUser
    from orb.infrastructure.error.exception_handler import get_exception_handler

    app = FastAPI()
    app.include_router(observability_router)
    app.dependency_overrides[get_event_log_repository] = lambda: MagicMock(
        list_for=MagicMock(return_value=[])
    )
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        username="test-user", role=role
    )
    exception_handler = get_exception_handler()

    @app.exception_handler(Exception)
    async def global_exception_handler(__request, exc):
        from fastapi import HTTPException

        if isinstance(exc, HTTPException):
            raise exc
        error_response = exception_handler.handle_error_for_http(exc)
        return JSONResponse(
            status_code=error_response.http_status or 500,
            content={"detail": error_response.message},
        )

    return app


def _series(name: str, unit: str, points=None, reason=None):
    points = points or []
    return {
        "name": name,
        "unit": unit,
        "points": points,
        "available": bool(points),
        "reason": None if points else (reason or "no_data"),
    }


def _metrics(machine_id: str = "m-abc", range_: str = "1h", source: str = "cloudwatch"):
    pts = [{"ts": "2026-01-01T00:00:00+00:00", "value": 12.5}]
    return MachineMetricsDTO(
        machine_id=machine_id,
        range=range_,
        source=source,
        series=[
            _series("cpu_percent", "%", pts),
            _series("memory_percent", "%", reason="no_agent"),
            _series("network_in_bytes", "bytes", pts),
            _series("network_out_bytes", "bytes", pts),
        ],
    )


def _make_metrics_orchestrator(metrics=None):
    orc = AsyncMock()
    orc.execute = AsyncMock(return_value=GetMachineMetricsOutput(metrics=metrics))
    return orc


def _make_request_orchestrator(requests: list | None = None):
    orc = AsyncMock()
    orc.execute = AsyncMock(return_value=GetRequestStatusOutput(requests=requests or []))
    return orc


# ---------------------------------------------------------------------------
# Auth guard tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.api
class TestObservabilityAuthGuard:
    def test_metrics_requires_viewer_role(self):
        from orb.api.dependencies import CurrentUser

        app = _make_app()
        # Override with an unknown role (rank 0 < viewer rank 1 → 403)
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(
            username="nobody", role="no_such_role"
        )
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/machines/m-1/metrics")
        assert resp.status_code == 403

    def test_timeline_requires_viewer_role(self):
        from orb.api.dependencies import CurrentUser

        app = _make_app()
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(
            username="nobody", role="no_such_role"
        )
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/requests/req-1/timeline")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Machine metrics tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.api
class TestGetMachineMetrics:
    @staticmethod
    def _client(metrics, orc=None):
        app = _make_app()
        orc = orc or _make_metrics_orchestrator(metrics)
        app.dependency_overrides[get_machine_metrics_orchestrator] = lambda: orc
        return TestClient(app, raise_server_exceptions=False), orc

    def test_returns_200_for_known_machine(self):
        client, _ = self._client(_metrics())
        assert client.get("/machines/m-abc/metrics").status_code == 200

    def test_response_includes_all_four_series(self):
        client, _ = self._client(_metrics())
        body = client.get("/machines/m-abc/metrics").json()
        assert [s["name"] for s in body["series"]] == [
            "cpu_percent",
            "memory_percent",
            "network_in_bytes",
            "network_out_bytes",
        ]

    def test_response_machine_id_matches(self):
        client, _ = self._client(_metrics("m-xyz"))
        assert client.get("/machines/m-xyz/metrics").json()["machine_id"] == "m-xyz"

    def test_unknown_range_normalises_to_1h(self):
        """An unrecognised ?range= value is silently normalised to '1h'."""
        client, orc = self._client(_metrics())
        client.get("/machines/m-1/metrics?range=forever")
        assert orc.execute.await_args.args[0].range == "1h"

    @pytest.mark.parametrize("rng", ["1h", "6h", "24h", "7d"])
    def test_each_valid_range_reaches_the_orchestrator(self, rng):
        client, orc = self._client(_metrics(range_=rng))
        body = client.get(f"/machines/m-1/metrics?range={rng}").json()
        assert orc.execute.await_args.args[0].range == rng
        assert body["range"] == rng

    def test_unknown_machine_id_returns_404(self):
        client, _ = self._client(None)
        assert client.get("/machines/unknown-id/metrics").status_code == 404

    def test_source_is_cloudwatch_with_populated_series(self):
        client, _ = self._client(_metrics())
        body = client.get("/machines/m-1/metrics").json()
        assert body["source"] == "cloudwatch"
        by_name = {s["name"]: s for s in body["series"]}
        for name in ("cpu_percent", "network_in_bytes", "network_out_bytes"):
            assert by_name[name]["available"] is True
            assert by_name[name]["points"] == [{"ts": "2026-01-01T00:00:00+00:00", "value": 12.5}]

    def test_unavailable_series_is_empty_not_zero(self):
        client, _ = self._client(_metrics())
        mem = {s["name"]: s for s in client.get("/machines/m-1/metrics").json()["series"]}[
            "memory_percent"
        ]
        assert mem["available"] is False
        assert mem["points"] == []
        assert mem["reason"] == "no_agent"

    def test_unavailable_source_is_returned_with_200(self):
        client, _ = self._client(_metrics(source="unavailable"))
        resp = client.get("/machines/m-1/metrics")
        assert resp.status_code == 200
        assert resp.json()["source"] == "unavailable"

    def test_openapi_description_no_longer_says_stub(self):
        app = _make_app()
        text = app.openapi()["paths"]["/machines/{machine_id}/metrics"]["get"]["description"]
        assert "stub" not in text.lower()
        assert "wired up" not in text.lower()


# ---------------------------------------------------------------------------
# Request timeline tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.api
class TestGetRequestTimeline:
    def _make_req(self, **kwargs):
        base = {
            "request_id": "req-001",
            "status": "complete",
            "created_at": "2026-01-01T00:00:00+00:00",
            "started_at": "2026-01-01T00:01:00+00:00",
            "first_status_check": None,
            "last_status_check": None,
            "completed_at": "2026-01-01T00:02:00+00:00",
        }
        base.update(kwargs)
        return base

    def test_returns_200_for_known_request(self):
        app = _make_app()
        app.dependency_overrides[get_request_status_orchestrator] = lambda: (
            _make_request_orchestrator([self._make_req()])
        )
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/requests/req-001/timeline")
        assert resp.status_code == 200

    def test_response_contains_request_id(self):
        app = _make_app()
        app.dependency_overrides[get_request_status_orchestrator] = lambda: (
            _make_request_orchestrator([self._make_req()])
        )
        client = TestClient(app, raise_server_exceptions=False)
        body = client.get("/requests/req-001/timeline").json()
        assert body["request_id"] == "req-001"

    def test_events_list_is_present(self):
        app = _make_app()
        app.dependency_overrides[get_request_status_orchestrator] = lambda: (
            _make_request_orchestrator([self._make_req()])
        )
        client = TestClient(app, raise_server_exceptions=False)
        body = client.get("/requests/req-001/timeline").json()
        assert "events" in body
        assert isinstance(body["events"], list)

    def test_events_synthesised_from_request_fields(self):
        app = _make_app()
        req = self._make_req(
            created_at="2026-01-01T00:00:00+00:00",
            started_at="2026-01-01T00:01:00+00:00",
            completed_at="2026-01-01T00:02:00+00:00",
        )
        app.dependency_overrides[get_request_status_orchestrator] = lambda: (
            _make_request_orchestrator([req])
        )
        client = TestClient(app, raise_server_exceptions=False)
        body = client.get("/requests/req-001/timeline").json()
        event_types = {e["type"] for e in body["events"]}
        assert "created" in event_types
        assert "started" in event_types
        assert "completed" in event_types

    def test_none_timestamp_fields_are_omitted(self):
        """Fields with null timestamps must not produce an event entry."""
        app = _make_app()
        req = self._make_req(
            started_at=None,
            first_status_check=None,
            last_status_check=None,
            completed_at=None,
        )
        app.dependency_overrides[get_request_status_orchestrator] = lambda: (
            _make_request_orchestrator([req])
        )
        client = TestClient(app, raise_server_exceptions=False)
        body = client.get("/requests/req-001/timeline").json()
        event_types = {e["type"] for e in body["events"]}
        assert "started" not in event_types
        assert "completed" not in event_types

    def test_unknown_request_returns_404(self):
        app = _make_app()
        # Empty list → 404.
        app.dependency_overrides[get_request_status_orchestrator] = lambda: (
            _make_request_orchestrator([])
        )
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/requests/unknown-req/timeline")
        assert resp.status_code == 404

    def test_error_dict_response_returns_404(self):
        """Orchestrator returning {'error': '...'} signals not-found."""
        app = _make_app()
        app.dependency_overrides[get_request_status_orchestrator] = lambda: (
            _make_request_orchestrator([{"error": "not found"}])
        )
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/requests/req-gone/timeline")
        assert resp.status_code == 404

    def test_failure_event_anchored_to_last_status_check(self):
        """Failed request: failure event ts == last_status_check when present."""
        app = _make_app()
        req = self._make_req(
            status="failed",
            last_status_check="2026-01-01T01:00:00+00:00",
            completed_at=None,
        )
        app.dependency_overrides[get_request_status_orchestrator] = lambda: (
            _make_request_orchestrator([req])
        )
        client = TestClient(app, raise_server_exceptions=False)
        body = client.get("/requests/req-001/timeline").json()
        failure_events = [e for e in body["events"] if e["type"] == "failed"]
        assert len(failure_events) == 1
        assert failure_events[0]["ts"] == "2026-01-01T01:00:00+00:00"

    def test_partial_status_produces_partial_event(self):
        app = _make_app()
        req = self._make_req(
            status="partial",
            last_status_check="2026-01-01T01:00:00+00:00",
        )
        app.dependency_overrides[get_request_status_orchestrator] = lambda: (
            _make_request_orchestrator([req])
        )
        client = TestClient(app, raise_server_exceptions=False)
        body = client.get("/requests/req-001/timeline").json()
        event_types = {e["type"] for e in body["events"]}
        assert "partial" in event_types

    def test_failure_event_falls_back_to_created_at_when_no_other_timestamp(self):
        """Failure anchoring falls back to created_at when last_status_check and
        completed_at are both None."""
        app = _make_app()
        req = self._make_req(
            status="failed",
            last_status_check=None,
            completed_at=None,
            created_at="2026-01-01T00:00:00+00:00",
        )
        app.dependency_overrides[get_request_status_orchestrator] = lambda: (
            _make_request_orchestrator([req])
        )
        client = TestClient(app, raise_server_exceptions=False)
        body = client.get("/requests/req-001/timeline").json()
        failure_events = [e for e in body["events"] if e["type"] == "failed"]
        assert len(failure_events) == 1
        assert failure_events[0]["ts"] == "2026-01-01T00:00:00+00:00"
