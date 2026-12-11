"""Telemetry lines for the request drawer.

Rows are plain dicts ``{label, text}`` (both str). They summarise the
correlation endpoint: how many log records, trace spans and metric samples were
recorded for the request, or why a source has none to show.
"""

from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

import reflex as rx

NO_BACKEND = "No telemetry backend configured"
UNAVAILABLE = "Telemetry unavailable"
CORRELATION_TIMEOUT_S = 10.0

_SOURCES = (
    ("logs", "Logs", "records"),
    ("traces", "Traces", "spans"),
    ("metrics", "Metrics", "samples"),
)


async def load_correlation(
    fetch: Callable[[str], Awaitable[dict[str, Any]]], request_id: str
) -> dict[str, Any]:
    """The correlation payload; empty when the call fails or times out."""
    try:
        payload = await asyncio.wait_for(fetch(request_id), timeout=CORRELATION_TIMEOUT_S)
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def telemetry_rows(payload: dict[str, Any]) -> list[dict[str, str]]:
    """One row per source; a failed call yields a single "unavailable" row."""
    if not payload:
        return [{"label": "Telemetry", "text": UNAVAILABLE}]
    rows = []
    for key, label, noun in _SOURCES:
        section = payload.get(key)
        if not isinstance(section, dict):
            text = UNAVAILABLE
        elif section.get("available"):
            text = f"{len(section.get('items') or [])} {noun}"
        elif section.get("reason") == "no backend configured":
            text = NO_BACKEND
        else:
            text = f"{UNAVAILABLE}: {section.get('reason') or 'unknown reason'}"
        rows.append({"label": label, "text": text})
    return rows


def telemetry_row(row: dict) -> rx.Component:
    return rx.hstack(
        rx.text(row["label"], size="1", color=rx.color("gray", 11), min_width="120px"),
        rx.text(row["text"], size="1"),
        spacing="2",
        width="100%",
    )


def telemetry_section(rows: rx.Var) -> rx.Component:
    """The list of telemetry lines for ``rows``."""
    return rx.vstack(rx.foreach(rows, telemetry_row), spacing="1", width="100%")
