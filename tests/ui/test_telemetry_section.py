"""The request drawer's telemetry lines and how they degrade."""

from __future__ import annotations

import asyncio

SECTION = {"available": True, "reason": None, "items": [{}, {}, {}]}
NO_BACKEND = {"available": False, "reason": "no backend configured", "items": []}


def test_available_sources_show_their_counts() -> None:
    from orb.ui.components.telemetry_section import telemetry_rows

    rows = telemetry_rows({"logs": SECTION, "traces": SECTION, "metrics": SECTION})

    assert rows == [
        {"label": "Logs", "text": "3 records"},
        {"label": "Traces", "text": "3 spans"},
        {"label": "Metrics", "text": "3 samples"},
    ]


def test_no_backend_is_said_plainly() -> None:
    from orb.ui.components.telemetry_section import telemetry_rows

    rows = telemetry_rows({"logs": NO_BACKEND, "traces": NO_BACKEND, "metrics": NO_BACKEND})

    assert {r["text"] for r in rows} == {"No telemetry backend configured"}


def test_a_failing_source_names_its_reason_and_leaves_the_others() -> None:
    from orb.ui.components.telemetry_section import telemetry_rows

    failed = {"available": False, "reason": "traces read failed: TimeoutError", "items": []}
    rows = telemetry_rows({"logs": SECTION, "traces": failed, "metrics": SECTION})

    assert rows[0]["text"] == "3 records"
    assert rows[1]["text"] == "Telemetry unavailable: traces read failed: TimeoutError"
    assert rows[2]["text"] == "3 samples"


def test_a_failed_call_degrades_to_one_unavailable_row() -> None:
    from orb.ui.components.telemetry_section import load_correlation, telemetry_rows

    async def boom(_rid: str) -> dict:
        raise RuntimeError("down")

    payload = asyncio.run(load_correlation(boom, "req-1"))

    assert payload == {}
    assert telemetry_rows(payload) == [{"label": "Telemetry", "text": "Telemetry unavailable"}]


def test_load_correlation_returns_the_payload() -> None:
    from orb.ui.components.telemetry_section import load_correlation

    async def ok(rid: str) -> dict:
        return {"request_id": rid}

    assert asyncio.run(load_correlation(ok, "req-1")) == {"request_id": "req-1"}


def test_http_client_calls_the_correlation_route() -> None:
    from unittest.mock import AsyncMock, patch

    from orb.ui import api_http

    with patch.object(api_http, "_get", AsyncMock(return_value={})) as get:
        asyncio.run(api_http.get_request_correlation("req-1"))

    get.assert_awaited_once_with("/requests/req-1/correlation", session_token=None)


def test_ui_api_facade_exports_the_call() -> None:
    from orb.ui import api

    assert "get_request_correlation" in api.__all__


def test_slow_correlation_call_times_out_to_empty(monkeypatch) -> None:
    from orb.ui.components import telemetry_section

    monkeypatch.setattr(telemetry_section, "CORRELATION_TIMEOUT_S", 0.05)

    async def hang(_rid: str) -> dict:
        await asyncio.sleep(5)
        return {"request_id": "req-1"}

    assert asyncio.run(telemetry_section.load_correlation(hang, "req-1")) == {}
