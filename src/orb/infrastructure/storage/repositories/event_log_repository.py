"""Event log repository over the storage strategy interface.

Works on every backend through ``find_by_criteria``, ``save``, ``find_all`` and
``delete_batch``. Retention is enforced without a scan per append: the age and
per-subject cap prune runs at most once per ``prune_interval`` seconds in each
process, and reads never return more than the per-subject cap.
"""

import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from orb.domain.base.event_log import EventLogEntry, EventLogRepository, SubjectType
from orb.infrastructure.logging.logger import get_logger

_PRUNE_INTERVAL_SECONDS = 60.0


def create_event_log_strategy(storage_type: str, config: dict[str, Any]) -> Any:
    """The storage strategy that holds the event log for the configured backend.

    JSON keeps the log in its own file next to the other JSON files, without
    backups: it is diagnostic data appended to often, and a backup copy per write
    would multiply the cost. Every other backend goes through the storage
    registry for entity ``event_logs``.
    """
    if storage_type != "json":
        from orb.infrastructure.storage.registry import get_storage_registry

        return get_storage_registry().create_strategy(storage_type, config, entity="event_logs")

    from orb.infrastructure.storage.json.strategy import JSONStorageStrategy

    json_cfg = ((config.get("storage") or {}).get("json_strategy")) or {}
    return JSONStorageStrategy(
        file_path=f"{json_cfg.get('base_path') or 'data'}/event_logs.json",
        create_dirs=True,
        entity_type="event_logs",
        backup_enabled=False,
    )


class StorageEventLogRepository(EventLogRepository):
    """Persist event log entries through a storage strategy for entity ``event_logs``."""

    def __init__(
        self,
        strategy: Any,
        max_per_subject: int = 1000,
        retention_days: int = 30,
        prune_interval: float = _PRUNE_INTERVAL_SECONDS,
        monotonic: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        """Wrap ``strategy``; ``max_per_subject`` and ``retention_days`` set the retention."""
        self._strategy = strategy
        self._max_per_subject = max_per_subject
        self._retention = timedelta(days=retention_days)
        self._prune_interval = prune_interval
        self._monotonic = monotonic
        self._now = now
        self._last_prune: Optional[float] = None
        self._logger = get_logger(__name__)

    def append(self, entry: EventLogEntry) -> None:
        """Store ``entry`` unless its ``event_id`` is already stored."""
        if not self._strategy.exists(entry.event_id):
            self._strategy.save(entry.event_id, entry.to_dict())
        self._prune_if_due()

    def list_for(
        self, subject_type: SubjectType, subject_id: str, limit: Optional[int] = None
    ) -> list[EventLogEntry]:
        """Entries of one subject, oldest first, never more than the per-subject cap."""
        rows = self._strategy.find_by_criteria(
            {"subject_type": subject_type, "subject_id": subject_id}
        )
        entries = self._parse(rows)
        cap = min(limit, self._max_per_subject) if limit else self._max_per_subject
        return entries[-cap:]

    def list_all(self) -> list[EventLogEntry]:
        """Every stored entry, oldest first."""
        return self._parse(self._rows())

    def prune(self, older_than: datetime) -> int:
        """Drop entries older than ``older_than`` and entries beyond the per-subject cap."""
        entries = self._parse(self._rows())
        doomed = {e.event_id for e in entries if e.occurred_at < older_than}
        per_subject: dict[tuple[str, str], list[EventLogEntry]] = {}
        for entry in entries:
            if entry.event_id not in doomed:
                per_subject.setdefault((entry.subject_type, entry.subject_id), []).append(entry)
        for group in per_subject.values():
            doomed.update(e.event_id for e in group[: -self._max_per_subject])
        if doomed:
            self._strategy.delete_batch(sorted(doomed))
        return len(doomed)

    def _prune_if_due(self) -> None:
        now = self._monotonic()
        if self._last_prune is not None and now - self._last_prune < self._prune_interval:
            return
        self._last_prune = now
        try:
            self.prune(self._now() - self._retention)
        except Exception as e:
            self._logger.warning("Event log prune failed: %s", e)

    def _rows(self) -> list[dict[str, Any]]:
        found = self._strategy.find_all()
        return list(found.values()) if isinstance(found, dict) else list(found)

    def _parse(self, rows: list[dict[str, Any]]) -> list[EventLogEntry]:
        """Entries oldest first; rows of other entities in a shared table are skipped."""
        entries = []
        for row in rows:
            if "event_id" not in row or "subject_type" not in row:
                continue
            try:
                entries.append(EventLogEntry.from_dict(row))
            except (KeyError, ValueError) as e:
                self._logger.warning("Skipping unreadable event log row: %s", e)
        entries.sort(key=lambda e: (e.occurred_at, e.event_id))
        return entries
