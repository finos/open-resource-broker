"""Timeline and machine history endpoints read the persisted event log."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from orb.api.dependencies import (
    get_event_log_repository,
    get_machine_orchestrator,
    get_request_status_orchestrator,
)
from orb.application.services.orchestration.dtos import GetMachineOutput, GetRequestStatusOutput
from orb.domain.base.event_log import EventLogEntry
from tests.unit.api.test_observability_router import _make_app

T0 = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
REQUEST = {
    "request_id": "req-1",
    "status": "completed",
    "created_at": T0.isoformat(),
    "started_at": (T0 + timedelta(minutes=1)).isoformat(),
    "first_status_check": None,
    "last_status_check": None,
    "completed_at": (T0 + timedelta(minutes=9)).isoformat(),
}


def _entry(n: int, kind: str = "RequestStatusChangedEvent", **kw) -> EventLogEntry:
    base = {
        "event_id": f"e-{n}",
        "subject_type": "request",
        "subject_id": "req-1",
        "occurred_at": T0 + timedelta(minutes=n),
        "event_type": kind,
        "old_status": "pending",
        "new_status": "in_progress",
    }
    base.update(kw)
    return EventLogEntry(**base)


def _client(entries: list[EventLogEntry], machine=None) -> TestClient:
    app = _make_app()
    app.dependency_overrides[get_request_status_orchestrator] = lambda: AsyncMock(
        execute=AsyncMock(return_value=GetRequestStatusOutput(requests=[REQUEST]))
    )
    app.dependency_overrides[get_machine_orchestrator] = lambda: AsyncMock(
        execute=AsyncMock(return_value=GetMachineOutput(machine=machine))
    )
    repo = MagicMock()
    repo.list_for.side_effect = lambda kind, subject_id, limit=None: sorted(
        (e for e in entries if e.subject_type == kind and e.subject_id == subject_id),
        key=lambda e: e.occurred_at,
    )
    app.dependency_overrides[get_event_log_repository] = lambda: repo
    return TestClient(app, raise_server_exceptions=False)


def _timeline(entries: list[EventLogEntry]) -> list[dict]:
    return _client(entries).get("/requests/req-1/timeline").json()["events"]


@pytest.mark.unit
@pytest.mark.api
class TestRequestTimeline:
    def test_no_entries_keeps_the_synthesised_timeline(self) -> None:
        events = _timeline([])

        assert [e["type"] for e in events] == ["created", "started", "completed"]

    def test_full_entries_replace_the_synthesis(self) -> None:
        events = _timeline(
            [
                _entry(0, "RequestCreatedEvent", old_status=None, new_status=None),
                _entry(2, reason="provider accepted"),
                _entry(5, new_status="completed", old_status="in_progress"),
                _entry(5, "RequestCompletedEvent", new_status="completed"),
            ]
        )

        assert [e["type"] for e in events] == ["created", "started", "completed"]
        assert events[1]["reason"] == "provider accepted"
        assert events[1]["message"] == "provider accepted"
        assert events[2]["message"] == "Status changed from in_progress to completed"
        assert {"ts", "type", "message"} <= set(events[0])
        assert events[1]["new_status"] == "in_progress"

    def test_partial_entries_gain_the_earlier_synthesised_points_only(self) -> None:
        events = _timeline([_entry(5, new_status="completed", old_status="in_progress")])

        # created at +0 and started at +1 precede the first entry at +5; the
        # synthesised completion at +9 follows it and is not added
        assert [e["type"] for e in events] == ["created", "started", "completed"]
        assert events[2]["ts"] == (T0 + timedelta(minutes=5)).isoformat()

    def test_unreadable_log_falls_back_to_the_synthesis(self) -> None:
        client = _client([])
        repo = MagicMock()
        repo.list_for.side_effect = RuntimeError("log unreadable")
        client.app.dependency_overrides[get_event_log_repository] = lambda: repo  # type: ignore[attr-defined]

        body = client.get("/requests/req-1/timeline").json()

        assert [e["type"] for e in body["events"]] == ["created", "started", "completed"]


@pytest.mark.unit
@pytest.mark.api
class TestMachineHistory:
    def _machine_entry(self, n: int, old: str, new: str, reason=None) -> EventLogEntry:
        return _entry(
            n,
            "MachineStatusChangedEvent",
            subject_type="machine",
            subject_id="i-1",
            old_status=old,
            new_status=new,
            reason=reason,
        )

    def test_returns_recorded_changes_oldest_first(self) -> None:
        entries = [
            self._machine_entry(2, "running", "terminated", "Terminated"),
            self._machine_entry(1, "pending", "running"),
        ]

        body = _client(entries, machine=MagicMock()).get("/machines/i-1/history").json()

        assert [(e["oldState"], e["newState"]) for e in body["events"]] == [
            ("pending", "running"),
            ("running", "terminated"),
        ]
        assert body["machine_id"] == "i-1"

    def test_empty_list_when_nothing_was_recorded(self) -> None:
        resp = _client([], machine=MagicMock()).get("/machines/i-1/history")

        assert resp.status_code == 200
        assert resp.json()["events"] == []

    def test_unknown_machine_is_404(self) -> None:
        assert _client([], machine=None).get("/machines/i-9/history").status_code == 404

    def test_viewer_role_is_enough_and_reasons_are_kept(self) -> None:
        entries = [self._machine_entry(1, "pending", "running", "launched")]

        body = _client(entries, machine=MagicMock()).get("/machines/i-1/history").json()

        assert body["events"][0]["details"] == {"reason": "launched"}
