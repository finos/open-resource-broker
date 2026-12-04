"""Event timeline shared by the request and machine drawers.

Rows are plain dicts ``{label, ts, color, present}`` (all str, ``present`` is
"1" or "0") so one Reflex Var schema serves both drawers. The rows come from the
recorded events the API serves; a request with none recorded keeps the strip of
five lifecycle points derived from its timestamp fields.
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable

import reflex as rx

_TYPE_COLORS = {
    "created": "blue",
    "started": "amber",
    "in_progress": "amber",
    "pending": "amber",
    "first_status_check": "violet",
    "last_status_check": "violet",
    "complete": "green",
    "completed": "green",
    "running": "green",
    "failed": "red",
    "partial": "red",
    "timeout": "red",
    "cancelled": "red",
    "error": "red",
}


def _display_ts(raw: Any) -> str:
    """Trim an ISO timestamp to YYYY-MM-DDTHH:MM:SS for compact display."""
    ts = str(raw or "")
    return ts[:19]


def _row(label: str, raw_ts: Any, color: str) -> dict[str, str]:
    ts = _display_ts(raw_ts)
    return {
        "label": label,
        "ts": ts,
        "color": color if ts else "gray",
        "present": "1" if ts else "0",
    }


def synthesised_rows(request: dict[str, Any], failure_like: bool) -> list[dict[str, str]]:
    """The five lifecycle points of a request, grayed out when a timestamp is absent."""
    last = ("Failed or partial", "red") if failure_like else ("Completed", "green")
    points = [
        ("created_at", "Created", "blue"),
        ("started_at", "Provisioning started", "amber"),
        ("first_status_check", "First status check", "violet"),
        ("last_status_check", "Last status check", "violet"),
        ("completed_at", *last),
    ]
    return [_row(label, request.get(field), color) for field, label, color in points]


def request_history_rows(events: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Rows for the events the timeline endpoint returned."""
    return [
        _row(str(e.get("message") or e.get("type") or ""), e.get("ts"), _color(e.get("type")))
        for e in events
    ]


def machine_history_rows(events: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Rows for the status changes the machine history endpoint returned."""
    rows = []
    for e in events:
        old, new = e.get("oldState") or "unknown", e.get("newState") or "unknown"
        reason = (e.get("details") or {}).get("reason")
        label = f"{old} to {new}" + (f", {reason}" if reason else "")
        rows.append(_row(label, e.get("timestamp"), _color(new)))
    return rows


def timeline_rows(
    request: dict[str, Any], events: list[dict[str, Any]], failure_like: bool
) -> list[dict[str, str]]:
    """Recorded events when there are any, otherwise the five-point strip."""
    return request_history_rows(events) if events else synthesised_rows(request, failure_like)


def _color(kind: Any) -> str:
    return _TYPE_COLORS.get(str(kind or "").replace("-", "_").lower(), "gray")


async def load_events(
    fetch: Callable[[str], Awaitable[dict[str, Any]]], subject_id: str
) -> list[dict[str, Any]]:
    """The ``events`` list of an endpoint response; empty when the call fails."""
    try:
        payload = await fetch(subject_id)
    except Exception:
        return []
    events = payload.get("events") if isinstance(payload, dict) else None
    return events if isinstance(events, list) else []


def timeline_event_row(event: dict) -> rx.Component:
    """Single timeline row: colored circle + label + timestamp.

    ``event`` has keys: label (str), ts (str), color (str), present (str "1"/"0").
    """
    circle_bg = rx.match(
        event["color"],
        ("blue", rx.color("blue", 9)),
        ("amber", rx.color("amber", 9)),
        ("violet", rx.color("violet", 9)),
        ("green", rx.color("green", 9)),
        ("red", rx.color("red", 9)),
        rx.color("gray", 6),
    )
    return rx.hstack(
        rx.box(
            width="10px",
            height="10px",
            border_radius="50%",
            background=circle_bg,
            flex_shrink="0",
        ),
        rx.text(
            event["label"],
            size="1",
            color=rx.cond(event["present"] == "1", rx.color("gray", 12), rx.color("gray", 9)),
            min_width="160px",
        ),
        rx.cond(
            event["present"] == "1",
            rx.code(event["ts"], size="1"),
            rx.text("—", size="1", color=rx.color("gray", 8)),
        ),
        spacing="2",
        align="center",
        width="100%",
        padding_y="2px",
    )


def event_timeline(rows: rx.Var) -> rx.Component:
    """The scrollable list of timeline rows for ``rows``."""
    return rx.vstack(
        rx.foreach(rows, timeline_event_row),
        spacing="1",
        width="100%",
        max_height="24rem",
        overflow_y="auto",
    )
