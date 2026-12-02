"""Request timeline and machine history built from the persisted event log.

A request with no logged events (created before the log existed, or with events
disabled) keeps the timeline synthesised from the timestamps on the request. A
request whose log lacks the creation entry gets the synthesised points that
precede its first logged event; a complete log is used as it is.
"""

from datetime import datetime, timezone
from typing import Any, Optional

from orb.domain.base.event_log import EventLogEntry
from orb.domain.machine.machine_metadata import MachineHistoryEvent

_FAILURE_STATUSES = {
    "failed",
    "error",
    "cancelled",
    "canceled",
    "partial",
    "partial_failure",
    "partial_success",
}


# Recorded statuses that the synthesised timeline names differently; a consumer
# matching the synthesised type strings sees the same string for either source.
_LEGACY_TYPES = {"in_progress": "started", "complete": "completed"}


def _ts(value: Optional[Any]) -> Optional[str]:
    """Normalise a timestamp value to an ISO-8601 string, or None."""
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value) or None


def _when(ts: str) -> datetime:
    moment = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def synthesise_timeline(req: dict[str, Any]) -> list[dict[str, Any]]:
    """Timeline points derived from the timestamp fields of a request."""
    candidates: list[tuple[Optional[str], str, str]] = [
        (_ts(req.get("created_at")), "created", "Request created"),
        (_ts(req.get("started_at")), "started", "Provisioning started"),
        (_ts(req.get("first_status_check")), "first_status_check", "First provider status check"),
        (_ts(req.get("last_status_check")), "last_status_check", "Last provider status check"),
        (_ts(req.get("completed_at")), "completed", "Request completed"),
    ]
    events = [
        {"ts": ts, "type": kind, "message": message} for ts, kind, message in candidates if ts
    ]

    status = str(req.get("status", "")).lower()
    reason: Optional[str] = req.get("message") or None
    if status in _FAILURE_STATUSES:
        # Anchor the failure event to the last known timestamp.
        failure_ts = (
            _ts(req.get("last_status_check"))
            or _ts(req.get("completed_at"))
            or _ts(req.get("created_at"))
        )
        if failure_ts is not None:
            kind = "partial" if "partial" in status else "failed"
            default = "Partial completion" if kind == "partial" else "Request failed"
            events.append({"ts": failure_ts, "type": kind, "message": reason or default})

    events.sort(key=lambda e: e["ts"])
    return events


def _persisted_point(entry: EventLogEntry) -> Optional[dict[str, Any]]:
    """One timeline point for a log entry; the completion event repeats the status change."""
    if entry.event_type == "RequestCompletedEvent":
        return None
    point: dict[str, Any] = {"ts": entry.occurred_at.isoformat()}
    if entry.event_type == "RequestCreatedEvent":
        point.update(type="created", message="Request created")
    else:
        point.update(
            type=_LEGACY_TYPES.get(entry.new_status or "", entry.new_status or entry.event_type),
            message=entry.reason
            or f"Status changed from {entry.old_status or 'unknown'} to {entry.new_status}",
        )
    for key in ("old_status", "new_status", "reason"):
        if getattr(entry, key):
            point[key] = getattr(entry, key)
    return point


def build_request_timeline(
    req: dict[str, Any], entries: list[EventLogEntry]
) -> list[dict[str, Any]]:
    """The timeline for a request given its logged entries (possibly none)."""
    synthesised = synthesise_timeline(req)
    persisted = [p for p in map(_persisted_point, entries) if p]
    if not persisted:
        return synthesised
    if any(e.event_type == "RequestCreatedEvent" for e in entries):
        return persisted
    first = min(_when(p["ts"]) for p in persisted)
    earlier = [p for p in synthesised if _when(p["ts"]) < first]
    return sorted(earlier + persisted, key=lambda p: _when(p["ts"]))


def machine_history(entries: list[EventLogEntry]) -> list[MachineHistoryEvent]:
    """The machine's logged status changes as history events, oldest first."""
    return [
        MachineHistoryEvent(
            timestamp=e.occurred_at,
            event_type=e.event_type,
            old_state=e.old_status,
            new_state=e.new_status,
            details={"reason": e.reason} if e.reason else None,
        )
        for e in entries
    ]
