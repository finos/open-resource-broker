"""Records lifecycle events of requests and machines in the persisted event log."""

import asyncio
from typing import Optional

from orb.application.events.base.event_handler import EventHandler
from orb.domain.base.event_log import EventLogEntry, EventLogRepository
from orb.domain.base.events import DomainEvent
from orb.domain.base.ports import LoggingPort

# Event types the application publishes today. Failure and timeout arrive as a
# status change that carries a reason.
RECORDED_EVENT_TYPES: tuple[str, ...] = (
    "RequestCreatedEvent",
    "RequestStatusChangedEvent",
    "RequestCompletedEvent",
    "MachineStatusChangedEvent",
)

_DETAIL_FIELDS = ("request_type", "template_id", "machine_count", "machine_ids")


def entry_from_event(event: DomainEvent) -> EventLogEntry:
    """The log entry describing ``event``."""
    is_machine = event.aggregate_type == "Machine"
    details = {k: getattr(event, k) for k in _DETAIL_FIELDS if getattr(event, k, None) is not None}
    return EventLogEntry(
        event_id=event.event_id,
        subject_type="machine" if is_machine else "request",
        subject_id=event.aggregate_id,
        occurred_at=event.occurred_at,
        event_type=event.event_type,
        old_status=getattr(event, "old_status", None),
        new_status=getattr(event, "new_status", None) or getattr(event, "completion_status", None),
        reason=getattr(event, "reason", None),
        details=details,
    )


class EventLogRecorder(EventHandler):
    """Appends each event it receives to the event log.

    Storage is synchronous, so the append runs in a worker thread and never
    blocks the loop. A failed write is logged and dropped: the log is diagnostic
    and must not disturb the operation that raised the event.
    """

    def __init__(self, repository: EventLogRepository, logger: Optional[LoggingPort] = None):
        super().__init__(logger)
        self._repository = repository

    async def process_event(self, event: DomainEvent) -> None:
        await asyncio.to_thread(self._repository.append, entry_from_event(event))

    async def handle(self, event: DomainEvent) -> None:
        """Record ``event``; a failure is logged and never raised."""
        try:
            await self.process_event(event)
        except Exception as e:
            if self.logger:
                self.logger.warning("Event log write failed for %s: %s", event.event_type, e)
