"""poll_drawer_progress fills the telemetry lines for a request that is already finished."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from tests.ui.test_state_load_more import _make_testable_subclass


def _make_state(request_id: str):
    from orb.ui.pages.requests import RequestsState

    testable = _make_testable_subclass(RequestsState)
    state = testable.__new__(testable)
    state.drawer_open = True
    state.live_poll_enabled = "true"
    state.selected_request = {"request_id": request_id, "status": "running"}
    state.selected_request_events = []
    state.selected_request_telemetry = []
    return state


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["complete", "failed", "partial"])
async def test_terminal_request_gets_telemetry_before_the_poll_returns(status):
    state = _make_state("req-1")
    correlation = {
        "logs": {"available": True, "items": [1, 2, 3]},
        "metrics": {"available": False, "reason": "no backend configured"},
        "traces": {"available": True, "items": [1]},
    }

    with patch("orb.ui.pages.requests.api") as mock_api:
        mock_api.get_request = AsyncMock(
            return_value={"requests": [{"request_id": "req-1", "status": status}]}
        )
        mock_api.get_request_timeline = AsyncMock(return_value={"events": []})
        mock_api.get_request_correlation = AsyncMock(return_value=correlation)
        await state.poll_drawer_progress()

    assert state.selected_request_telemetry == [
        {"label": "Logs", "text": "3 records"},
        {"label": "Traces", "text": "1 spans"},
        {"label": "Metrics", "text": "No telemetry backend configured"},
    ]
