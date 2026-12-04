"""Drawer history rows: recorded events, the five-point fallback and the state vars."""

from __future__ import annotations

import asyncio

REQUEST = {
    "status": "complete",
    "created_at": "2026-12-01T10:00:00+00:00",
    "started_at": "2026-12-01T10:01:00+00:00",
    "completed_at": "2026-12-01T10:09:00+00:00",
}


def _var(cls, state, name: str):
    """Value of a computed var, whether reflex or the test stub is installed."""
    fget = getattr(getattr(cls, name), "fget", None)
    return fget(state) if fget else getattr(state, name)()


def test_without_recorded_events_the_five_point_strip_is_kept() -> None:
    from orb.ui.components.event_timeline import timeline_rows

    rows = timeline_rows(REQUEST, [], failure_like=False)

    assert [r["label"] for r in rows] == [
        "Created",
        "Provisioning started",
        "First status check",
        "Last status check",
        "Completed",
    ]
    assert [r["present"] for r in rows] == ["1", "1", "0", "0", "1"]
    assert rows[2]["color"] == "gray"


def test_failure_like_request_labels_the_last_point_as_failure() -> None:
    from orb.ui.components.event_timeline import timeline_rows

    assert timeline_rows(REQUEST, [], failure_like=True)[-1]["color"] == "red"


def test_recorded_events_replace_the_strip() -> None:
    from orb.ui.components.event_timeline import timeline_rows

    events = [
        {"ts": "2026-12-01T10:00:00+00:00", "type": "created", "message": "Request created"},
        {
            "ts": "2026-12-01T10:05:00.123456+00:00",
            "type": "failed",
            "message": "no capacity",
        },
    ]

    rows = timeline_rows(REQUEST, events, failure_like=False)

    assert [(r["label"], r["ts"], r["color"], r["present"]) for r in rows] == [
        ("Request created", "2026-12-01T10:00:00", "blue", "1"),
        ("no capacity", "2026-12-01T10:05:00", "red", "1"),
    ]


def test_machine_history_rows_name_the_change_and_its_reason() -> None:
    from orb.ui.components.event_timeline import machine_history_rows

    rows = machine_history_rows(
        [
            {
                "timestamp": "2026-12-01T10:00:00+00:00",
                "oldState": "pending",
                "newState": "running",
            },
            {
                "timestamp": "2026-12-01T11:00:00+00:00",
                "oldState": "running",
                "newState": "shutting-down",
                "details": {"reason": "Termination in progress"},
            },
        ]
    )

    assert [r["label"] for r in rows] == [
        "pending to running",
        "running to shutting-down, Termination in progress",
    ]
    assert rows[0]["color"] == "green"


def test_hundreds_of_events_make_hundreds_of_rows() -> None:
    from orb.ui.components.event_timeline import machine_history_rows, request_history_rows

    events = [
        {"ts": f"2026-12-01T10:{n % 60:02d}:00+00:00", "type": "in_progress", "message": f"m{n}"}
        for n in range(500)
    ]
    transitions = [
        {"timestamp": "2026-12-01T10:00:00+00:00", "oldState": "running", "newState": "pending"}
        for _ in range(60)
    ]

    assert len(request_history_rows(events)) == 500
    assert len(machine_history_rows(transitions)) == 60


def test_no_visible_label_contains_parentheses() -> None:
    from orb.ui.components.event_timeline import machine_history_rows, timeline_rows

    labels = [r["label"] for r in timeline_rows(REQUEST, [], True)]
    labels += [r["label"] for r in timeline_rows(REQUEST, [], False)]
    labels += [r["label"] for r in machine_history_rows([{"oldState": "a", "newState": "b"}])]

    assert not any("(" in label or ")" in label for label in labels)


def test_load_events_returns_the_list_and_swallows_failures() -> None:
    from orb.ui.components.event_timeline import load_events

    async def ok(_id: str) -> dict:
        return {"events": [{"a": 1}]}

    async def broken(_id: str) -> dict:
        raise RuntimeError("down")

    async def odd(_id: str) -> dict:
        return {"events": "nope"}

    assert asyncio.run(load_events(ok, "x")) == [{"a": 1}]
    assert asyncio.run(load_events(broken, "x")) == []
    assert asyncio.run(load_events(odd, "x")) == []


def test_request_state_var_uses_recorded_events_then_falls_back() -> None:
    from orb.ui.pages.requests import RequestsState

    state = RequestsState.__new__(RequestsState)
    state.selected_request = dict(REQUEST)
    state.selected_request_events = []
    assert len(_var(RequestsState, state, "selected_request_timeline")) == 5

    state.selected_request_events = [
        {"ts": "2026-12-01T10:00:00", "type": "created", "message": "Request created"}
    ]
    assert [r["label"] for r in _var(RequestsState, state, "selected_request_timeline")] == [
        "Request created"
    ]


def test_both_machine_states_expose_the_history_the_drawer_reads() -> None:
    from orb.ui.components.machine_quick_view import MachineQuickViewState
    from orb.ui.pages.machines import MachinesState

    for cls in (MachinesState, MachineQuickViewState):
        state = cls.__new__(cls)
        state.selected_machine_events = [
            {"timestamp": "2026-12-01T10:00:00+00:00", "oldState": "pending", "newState": "running"}
        ]
        assert [r["label"] for r in _var(cls, state, "selected_machine_history")] == [
            "pending to running"
        ]
