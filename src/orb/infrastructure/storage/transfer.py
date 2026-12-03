"""Export and import of the stored requests, machines, templates and event log.

The export is one JSON document written with each repository's own serializer,
so it has the same shape on every storage backend. Import validates the whole
document before it writes anything and never overwrites a stored record that is
newer than the one in the file.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from orb.domain.base.event_log import EventLogEntry, EventLogRepository

FORMAT = "orb-storage-export"
FORMAT_VERSION = 1
COLLECTIONS = ("requests", "machines", "templates", "event_logs")
# Collections stored with a version that guards against overwriting newer data
_VERSIONED = ("requests", "machines")


class TransferError(Exception):
    """The export file cannot be imported; nothing was written."""


@dataclass
class ImportPlan:
    """What an import would do, built before any write."""

    parsed: dict[str, list[tuple[str, Any]]]
    conflicts: dict[str, list[str]] = field(default_factory=dict)
    stale: dict[str, list[str]] = field(default_factory=dict)

    @property
    def counts(self) -> dict[str, int]:
        """Number of records read per collection."""
        return {name: len(items) for name, items in self.parsed.items()}


def _repos(uow: Any) -> dict[str, Any]:
    return {"requests": uow.requests, "machines": uow.machines, "templates": uow.templates}


def _id_of(collection: str, aggregate: Any) -> str:
    attr = {"requests": "request_id", "machines": "machine_id", "templates": "template_id"}
    value = getattr(aggregate, attr[collection])
    return str(getattr(value, "value", value))


def _lookup(collection: str, repo: Any, record_id: str) -> Any:
    if collection == "templates":
        from orb.domain.template.value_objects import TemplateId

        return repo.get_by_id(TemplateId(value=record_id))
    return repo.get_by_id(record_id) if collection == "machines" else repo.find_by_id(record_id)


def write_private(path: str, text: str) -> None:
    """Write ``text`` owner-readable only, narrowing a file that already exists."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(path, 0o600)


def warn_user_data(document: dict[str, Any], what: str) -> None:
    """Warn on stderr when the templates in ``document`` carry user_data."""
    count = sum(1 for t in document["collections"]["templates"] if t.get("user_data"))
    if count:
        sys.stderr.write(
            f"Warning: {count} template(s) carry user_data, which may hold credentials. "
            f"The {what} is not redacted; keep the file private.\n"
        )


def stored_counts(uow_factory: Any, event_log: EventLogRepository) -> dict[str, int]:
    """Number of stored records per collection."""
    with uow_factory.create_unit_of_work() as uow:
        counts = {name: len(repo.find_all()) for name, repo in _repos(uow).items()}
    counts["event_logs"] = len(event_log.list_all())
    return counts


def build_export(uow_factory: Any, event_log: EventLogRepository) -> dict[str, Any]:
    """The export document for everything currently stored."""
    collections: dict[str, list[dict[str, Any]]] = {}
    with uow_factory.create_unit_of_work() as uow:
        for name, repo in _repos(uow).items():
            collections[name] = [repo.serializer.to_dict(a) for a in repo.find_all()]
    collections["event_logs"] = [e.to_dict() for e in event_log.list_all()]
    return {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "collections": collections,
    }


def read_envelope(text: str) -> dict[str, list[dict[str, Any]]]:
    """The collections of an export document; anything else is refused."""
    try:
        doc = json.loads(text)
    except ValueError as e:
        raise TransferError(f"The file is not valid JSON: {e}") from None
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        raise TransferError(f"The file is not an ORB storage export (format must be {FORMAT}).")
    if doc.get("format_version") != FORMAT_VERSION:
        raise TransferError(
            f"Unsupported export format_version {doc.get('format_version')!r}; "
            f"this ORB reads version {FORMAT_VERSION}."
        )
    collections = doc.get("collections")
    if not isinstance(collections, dict):
        raise TransferError("The export has no collections.")
    for name in COLLECTIONS:
        records = collections.get(name, [])
        if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
            raise TransferError(f"Collection {name} must be a list of records.")
    return {name: collections.get(name, []) for name in COLLECTIONS}


def plan_import(
    collections: dict[str, list[dict[str, Any]]], uow_factory: Any, event_log: EventLogRepository
) -> ImportPlan:
    """Parse every record and find the ids that already exist; writes nothing."""
    parsed: dict[str, list[tuple[str, Any]]] = {name: [] for name in COLLECTIONS}
    plan = ImportPlan(parsed=parsed)
    with uow_factory.create_unit_of_work() as uow:
        repos = _repos(uow)
        for name, repo in repos.items():
            for index, record in enumerate(collections[name]):
                try:
                    aggregate = repo.serializer.from_dict(record)
                except Exception as e:
                    raise TransferError(f"Record {index} of {name} cannot be read: {e}") from None
                parsed[name].append((_id_of(name, aggregate), aggregate))
            for record_id, aggregate in parsed[name]:
                stored = _lookup(name, repo, record_id)
                if stored is None:
                    continue
                plan.conflicts.setdefault(name, []).append(record_id)
                if name in _VERSIONED and stored.version > aggregate.version:
                    plan.stale.setdefault(name, []).append(record_id)
    for index, record in enumerate(collections["event_logs"]):
        try:
            entry = EventLogEntry.from_dict(record)
        except Exception as e:
            raise TransferError(f"Record {index} of event_logs cannot be read: {e}") from None
        parsed["event_logs"].append((entry.event_id, entry))
    return plan


def apply_import(
    plan: ImportPlan, uow_factory: Any, event_log: EventLogRepository
) -> dict[str, Any]:
    """Write the planned records; stale records are refused, event log ids kept as stored."""
    written: dict[str, int] = dict.fromkeys(COLLECTIONS, 0)
    with uow_factory.create_unit_of_work() as uow:
        for name, repo in _repos(uow).items():
            for record_id, aggregate in plan.parsed[name]:
                if record_id in plan.stale.get(name, []):
                    continue
                stored = _lookup(name, repo, record_id)
                if name in _VERSIONED:
                    # The versioned save is told which stored version this write replaces
                    # (none for a new record), whatever version the file was exported at
                    if stored is None:
                        aggregate.persisted_revision.value = None
                    else:
                        aggregate.persisted_revision.mark_loaded(stored.version)
                repo.save(aggregate)
                written[name] += 1
    existing = {e.event_id for e in event_log.list_all()}
    for event_id, entry in plan.parsed["event_logs"]:
        if event_id not in existing:
            event_log.append(entry)
            written["event_logs"] += 1
    return {
        "written": written,
        "refused_stored_newer": plan.stale,
        "skipped_event_log_entries": len(plan.parsed["event_logs"]) - written["event_logs"],
    }
