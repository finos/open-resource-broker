"""The event log repository behaves the same on JSON, SQL and DynamoDB (moto)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Iterator

import pytest

from orb.domain.base.event_log import EventLogEntry
from orb.infrastructure.storage.repositories.event_log_repository import StorageEventLogRepository

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def _entry(n: int, subject: str = "req-1", kind: str = "request", **kw) -> EventLogEntry:
    return EventLogEntry(
        event_id=kw.pop("event_id", f"{subject}-{n}"),
        subject_type=kind,  # type: ignore[arg-type]
        subject_id=subject,
        occurred_at=kw.pop("occurred_at", T0 + timedelta(seconds=n)),
        event_type="RequestStatusChangedEvent",
        old_status="pending",
        new_status="in_progress",
        reason=f"reason {n}",
        details={"n": n, "nested": {"k": "v"}},
        **kw,
    )


@pytest.fixture(params=["json", "sql", "dynamodb"])
def strategy(request, tmp_path) -> Iterator:
    if request.param == "json":
        from orb.infrastructure.storage.repositories.event_log_repository import (
            create_event_log_strategy,
        )

        yield create_event_log_strategy(
            "json", {"storage": {"json_strategy": {"base_path": str(tmp_path)}}}
        )
    elif request.param == "sql":
        from orb.infrastructure.storage.sql.registration import create_sql_entity_strategy

        config = {
            "storage": {
                "strategy": "sql",
                "sql_strategy": {"type": "sqlite", "name": str(tmp_path / "orb.db")},
            }
        }
        yield create_sql_entity_strategy(config, "event_logs")
    else:
        moto = pytest.importorskip("moto")
        from orb.infrastructure.adapters.logging_adapter import LoggingAdapter
        from orb.providers.aws.storage.strategy import DynamoDBStorageStrategy

        with moto.mock_aws():
            yield DynamoDBStorageStrategy(
                logger=LoggingAdapter("test.event_log"),
                aws_client=None,
                region="us-east-1",
                table_name="orb-generic",
            )


@pytest.fixture
def repo(strategy) -> StorageEventLogRepository:
    return StorageEventLogRepository(strategy, max_per_subject=1000, retention_days=30)


def test_append_and_list_round_trip(repo) -> None:
    repo.append(_entry(1))
    repo.append(_entry(2))
    repo.append(_entry(1, subject="m-1", kind="machine"))

    got = repo.list_for("request", "req-1")

    assert [e.event_id for e in got] == ["req-1-1", "req-1-2"]
    assert got[0] == _entry(1)
    assert [e.subject_id for e in repo.list_for("machine", "m-1")] == ["m-1"]
    assert repo.list_for("request", "missing") == []


def test_append_is_idempotent_on_event_id(repo) -> None:
    repo.append(_entry(1))
    repo.append(replace(_entry(1), reason="changed"))

    got = repo.list_for("request", "req-1")

    assert len(got) == 1
    assert got[0].reason == "reason 1"


def test_list_for_limit_keeps_newest_in_order(repo) -> None:
    for n in range(5):
        repo.append(_entry(n))

    assert [e.event_id for e in repo.list_for("request", "req-1", limit=2)] == [
        "req-1-3",
        "req-1-4",
    ]


def test_prune_drops_entries_older_than_cutoff(repo) -> None:
    for n in range(4):
        repo.append(_entry(n))

    removed = repo.prune(T0 + timedelta(seconds=2))

    assert removed == 2
    assert [e.event_id for e in repo.list_all()] == ["req-1-2", "req-1-3"]


def test_list_for_never_returns_more_than_the_cap_and_scales_to_it(strategy) -> None:
    """At the per-subject cap the log stays readable on every backend (DynamoDB scans)."""
    cap = 1000
    strategy.save_batch({f"e-{n}": _entry(n, event_id=f"e-{n}").to_dict() for n in range(cap + 5)})
    repo = StorageEventLogRepository(strategy, max_per_subject=cap)

    got = repo.list_for("request", "req-1")

    assert len(got) == cap
    assert got[-1].event_id == f"e-{cap + 4}"
    assert got[0].event_id == "e-5"


def test_prune_enforces_the_per_subject_cap(strategy) -> None:
    repo = StorageEventLogRepository(strategy, max_per_subject=3)
    strategy.save_batch({f"e-{n}": _entry(n, event_id=f"e-{n}").to_dict() for n in range(6)})
    strategy.save_batch({"o-1": _entry(1, subject="other", event_id="o-1").to_dict()})

    removed = repo.prune(T0 - timedelta(days=1))

    assert removed == 3
    assert [e.event_id for e in repo.list_all() if e.subject_id == "req-1"] == ["e-3", "e-4", "e-5"]
    assert [e.event_id for e in repo.list_for("request", "other")] == ["o-1"]
