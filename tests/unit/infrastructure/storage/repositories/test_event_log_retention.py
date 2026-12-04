"""Event log retention, throttled pruning and JSON append cost."""

from __future__ import annotations

import multiprocessing
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from orb.domain.base.event_log import EventLogEntry
from orb.infrastructure.storage.json.strategy import JSONStorageStrategy
from orb.infrastructure.storage.repositories.event_log_repository import StorageEventLogRepository

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def _entry(event_id: str, subject: str = "req-1", at: datetime = T0, kind: str = "request"):
    return EventLogEntry(
        event_id=event_id,
        subject_type=kind,  # type: ignore[arg-type]
        subject_id=subject,
        occurred_at=at,
        event_type="RequestStatusChangedEvent",
        new_status="running",
    )


def _json(path: Path) -> JSONStorageStrategy:
    return JSONStorageStrategy(str(path), entity_type="event_logs", backup_enabled=False)


def _worker(path: str, name: str, count: int) -> None:
    repo = StorageEventLogRepository(_json(Path(path)))
    for n in range(count):
        repo.append(_entry(f"{name}-{n}", subject=name))


def test_two_processes_appending_to_one_json_file_lose_nothing(tmp_path: Path) -> None:
    path = tmp_path / "event_logs.json"
    ctx = multiprocessing.get_context("spawn")
    procs = [ctx.Process(target=_worker, args=(str(path), f"p{i}", 15)) for i in range(2)]
    for proc in procs:
        proc.start()
    for proc in procs:
        proc.join(timeout=120)
        assert proc.exitcode == 0

    assert len(StorageEventLogRepository(_json(path)).list_all()) == 30


class _CountingStrategy:
    """Wraps a strategy and counts the full scans a prune makes."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.scans = 0

    def find_all(self) -> Any:
        self.scans += 1
        return self.inner.find_all()

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)


def test_prune_scans_are_throttled_not_per_append(tmp_path: Path) -> None:
    strategy = _CountingStrategy(_json(tmp_path / "e.json"))
    clock = [0.0]
    repo = StorageEventLogRepository(
        strategy, prune_interval=60.0, monotonic=lambda: clock[0], now=lambda: T0
    )

    for n in range(50):
        repo.append(_entry(f"a-{n}", at=T0))
    assert strategy.scans == 1

    clock[0] = 61.0
    repo.append(_entry("late", at=T0))
    assert strategy.scans == 2


def test_age_prune_runs_on_append_and_removes_expired_entries(tmp_path: Path) -> None:
    repo = StorageEventLogRepository(
        _json(tmp_path / "e.json"), retention_days=30, now=lambda: T0 + timedelta(days=31)
    )
    repo.append(_entry("old", at=T0))
    repo.append(_entry("fresh", at=T0 + timedelta(days=30, hours=1)))

    assert [e.event_id for e in repo.list_all()] == ["fresh"]


def test_cap_applies_to_machines_the_same_as_to_requests(tmp_path: Path) -> None:
    strategy = _json(tmp_path / "e.json")
    repo = StorageEventLogRepository(strategy, max_per_subject=3, now=lambda: T0)
    for n in range(10):
        repo.append(
            _entry(f"m-{n}", subject="i-flap", kind="machine", at=T0 + timedelta(seconds=n))
        )
        repo.append(_entry(f"r-{n}", subject="req-1", at=T0 + timedelta(seconds=n)))

    assert [e.event_id for e in repo.list_for("machine", "i-flap")] == ["m-7", "m-8", "m-9"]
    assert [e.event_id for e in repo.list_for("request", "req-1")] == ["r-7", "r-8", "r-9"]


def test_list_for_honours_the_cap_even_before_a_prune(tmp_path: Path) -> None:
    strategy = _json(tmp_path / "e.json")
    strategy.save_batch(
        {f"e-{n}": _entry(f"e-{n}", at=T0 + timedelta(seconds=n)).to_dict() for n in range(20)}
    )
    repo = StorageEventLogRepository(strategy, max_per_subject=5)

    assert len(repo.list_for("request", "req-1")) == 5
    assert len(repo.list_for("request", "req-1", limit=50)) == 5


def test_json_append_to_a_file_with_20k_rows_stays_usable(tmp_path: Path) -> None:
    """Every JSON append rewrites the file; the measured cost is stated in the storage docs."""
    strategy = _json(tmp_path / "e.json")
    strategy.save_batch(
        {
            f"e-{n}": _entry(
                f"e-{n}", subject=f"req-{n % 200}", at=T0 + timedelta(seconds=n)
            ).to_dict()
            for n in range(20_000)
        }
    )
    repo = StorageEventLogRepository(strategy, max_per_subject=1000, now=lambda: T0)

    started = time.perf_counter()
    for n in range(10):
        repo.append(_entry(f"new-{n}", subject="req-new", at=T0 + timedelta(days=1, seconds=n)))
    per_append = (time.perf_counter() - started) / 10

    print(f"json append with 20000 rows: {per_append * 1000:.0f} ms")
    assert per_append < 2.0
    assert len(repo.list_for("request", "req-new")) == 10
