"""Timestamp and uptime formatting for the machine views."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def fmt_unix_ts(ts: int | str | None) -> str:
    """Format a unix-seconds int (or ISO string) into a human-readable UTC datetime."""
    if ts is None:
        return "—"
    try:
        if isinstance(ts, str):
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        else:
            # Distinguish seconds vs milliseconds — same heuristic as the React PoC
            ms = ts if ts >= 1e12 else ts * 1000
            dt = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        return str(ts)


def fmt_uptime(uptime_seconds: int | None, launch_time: Any) -> str:
    """Format uptime as a human-readable string like '3h 42m' or '5d 12h'.

    Prefers ``uptime_seconds`` from the API response when available.
    Falls back to computing from ``launch_time`` and now().
    """
    seconds: int | None = None
    if uptime_seconds is not None:
        try:
            seconds = int(uptime_seconds)
        except (ValueError, TypeError):
            seconds = None

    if seconds is None and launch_time is not None:
        try:
            if isinstance(launch_time, str):
                dt = datetime.fromisoformat(launch_time.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
            else:
                ms = launch_time if launch_time >= 1e12 else launch_time * 1000
                dt = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
            seconds = max(0, int((datetime.now(tz=timezone.utc) - dt).total_seconds()))
        except Exception:
            seconds = None

    if seconds is None:
        return "—"

    days = seconds // 86400
    hours = (seconds % 86400) // 3600
    minutes = (seconds % 3600) // 60

    if days > 0:
        return f"{days}d {hours}h"
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"
