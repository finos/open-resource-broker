"""Persisted lifecycle event log: entry value object and repository port.

The log is diagnostic and best-effort. It records what the application saw
happen to a request or a machine so operators can read the history back; it is
not an audit trail.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal, Optional

SubjectType = Literal["request", "machine"]


@dataclass(frozen=True)
class EventLogEntry:
    """One recorded lifecycle event of a request or a machine."""

    event_id: str
    subject_type: SubjectType
    subject_id: str
    occurred_at: datetime
    event_type: str
    old_status: Optional[str] = None
    new_status: Optional[str] = None
    reason: Optional[str] = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Storage shape: every value is a string, number, null or JSON container."""
        return {
            "event_id": self.event_id,
            "subject_type": self.subject_type,
            "subject_id": self.subject_id,
            "occurred_at": self.occurred_at.astimezone(timezone.utc).isoformat(),
            "event_type": self.event_type,
            "old_status": self.old_status,
            "new_status": self.new_status,
            "reason": self.reason,
            "details": self.details,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EventLogEntry:
        """Rebuild an entry from its storage shape."""
        occurred_at = datetime.fromisoformat(str(data["occurred_at"]).replace("Z", "+00:00"))
        if occurred_at.tzinfo is None:
            occurred_at = occurred_at.replace(tzinfo=timezone.utc)
        return cls(
            event_id=str(data["event_id"]),
            subject_type=data["subject_type"],
            subject_id=str(data["subject_id"]),
            occurred_at=occurred_at,
            event_type=str(data["event_type"]),
            old_status=data.get("old_status"),
            new_status=data.get("new_status"),
            reason=data.get("reason"),
            details=data.get("details") or {},
        )


class EventLogRepository(ABC):
    """Port for the persisted event log."""

    @abstractmethod
    def append(self, entry: EventLogEntry) -> None:
        """Store an entry. Appending an existing ``event_id`` changes nothing."""

    @abstractmethod
    def list_for(
        self, subject_type: SubjectType, subject_id: str, limit: Optional[int] = None
    ) -> list[EventLogEntry]:
        """Entries of one subject, oldest first; with ``limit`` the newest ``limit`` entries."""

    @abstractmethod
    def list_all(self) -> list[EventLogEntry]:
        """Every stored entry, oldest first."""

    @abstractmethod
    def prune(self, older_than: datetime) -> int:
        """Remove entries older than ``older_than`` and return how many went."""
