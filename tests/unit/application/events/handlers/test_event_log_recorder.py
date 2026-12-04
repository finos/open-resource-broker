"""The event log recorder: what it records, how it is wired and that it never disturbs others."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from orb.application.events.bus.event_bus import EventBus
from orb.application.events.handlers.event_log_recorder import (
    RECORDED_EVENT_TYPES,
    EventLogRecorder,
    entry_from_event,
)
from orb.bootstrap.core_services import register_core_services
from orb.domain.base.event_log import EventLogEntry, EventLogRepository
from orb.domain.base.events.domain_events import (
    MachineStatusChangedEvent,
    RequestCompletedEvent,
    RequestCreatedEvent,
    RequestStatusChangedEvent,
)
from orb.domain.base.ports import EventPublisherPort, LoggingPort
from orb.infrastructure.di.container import DIContainer
from orb.infrastructure.events.publisher import ConfigurableEventPublisher


class _MemoryRepository(EventLogRepository):
    def __init__(self) -> None:
        self.entries: list[EventLogEntry] = []

    def append(self, entry: EventLogEntry) -> None:
        if all(e.event_id != entry.event_id for e in self.entries):
            self.entries.append(entry)

    def list_for(self, subject_type, subject_id, limit=None):
        return [
            e for e in self.entries if (e.subject_type, e.subject_id) == (subject_type, subject_id)
        ]

    def list_all(self):
        return list(self.entries)

    def prune(self, older_than: datetime) -> int:
        return 0


def _live_events() -> list:
    common = {"aggregate_type": "Request", "request_id": "req-1", "request_type": "acquire"}
    return [
        RequestCreatedEvent(
            aggregate_id="req-1", template_id="t", machine_count=3, tags={"k": "v"}, **common
        ),
        RequestStatusChangedEvent(
            aggregate_id="req-1", old_status="pending", new_status="in_progress", **common
        ),
        RequestCompletedEvent(
            aggregate_id="req-1", completion_status="completed", machine_ids=["i-1"], **common
        ),
        MachineStatusChangedEvent(
            aggregate_id="i-1",
            aggregate_type="Machine",
            machine_id="i-1",
            old_status="pending",
            new_status="running",
            reason="launched",
        ),
    ]


def test_recorded_types_are_the_four_events_the_application_publishes() -> None:
    assert {type(e).__name__ for e in _live_events()} == set(RECORDED_EVENT_TYPES)


def test_each_live_event_becomes_one_entry() -> None:
    entries = [entry_from_event(e) for e in _live_events()]

    assert [(e.subject_type, e.subject_id, e.event_type) for e in entries] == [
        ("request", "req-1", "RequestCreatedEvent"),
        ("request", "req-1", "RequestStatusChangedEvent"),
        ("request", "req-1", "RequestCompletedEvent"),
        ("machine", "i-1", "MachineStatusChangedEvent"),
    ]
    assert entries[1].old_status == "pending" and entries[1].new_status == "in_progress"
    assert entries[2].new_status == "completed"
    assert entries[3].reason == "launched"
    assert entries[0].details == {"request_type": "acquire", "template_id": "t", "machine_count": 3}


@pytest.mark.asyncio
async def test_replayed_event_id_is_stored_once() -> None:
    repo = _MemoryRepository()
    recorder = EventLogRecorder(repo)
    event = _live_events()[1]

    await recorder.handle(event)
    await recorder.handle(event)

    assert len(repo.entries) == 1


@pytest.mark.asyncio
async def test_a_failing_write_is_logged_and_never_raised() -> None:
    repo = MagicMock(spec=EventLogRepository)
    repo.append.side_effect = RuntimeError("disk full")
    logger = MagicMock()

    await EventLogRecorder(repo, logger).handle(_live_events()[0])

    assert "disk full" in logger.warning.call_args.args[-1].__str__()


@pytest.mark.asyncio
async def test_the_append_runs_off_the_event_loop_thread() -> None:
    import threading

    seen: list[int] = []
    repo = MagicMock(spec=EventLogRepository)
    repo.append.side_effect = lambda entry: seen.append(threading.get_ident())

    await EventLogRecorder(repo).handle(_live_events()[0])

    assert seen and seen[0] != threading.get_ident()


@pytest.mark.asyncio
async def test_200_appends_do_not_block_the_loop() -> None:
    """A slow store (5 ms per append) leaves the loop free: a ticker keeps running."""
    import time

    repo = MagicMock(spec=EventLogRepository)
    repo.append.side_effect = lambda entry: time.sleep(0.005)
    recorder = EventLogRecorder(repo)
    ticks: list[float] = []

    async def ticker() -> None:
        while True:
            ticks.append(time.perf_counter())
            await asyncio.sleep(0.005)

    task = asyncio.create_task(ticker())
    for _ in range(200):
        await recorder.handle(_live_events()[0])
    task.cancel()

    gaps = [b - a for a, b in zip(ticks, ticks[1:])]
    assert len(ticks) > 50
    assert max(gaps) < 0.1


@pytest.mark.asyncio
async def test_recorder_and_a_sibling_handler_do_not_stop_each_other() -> None:
    repo = _MemoryRepository()
    bus = EventBus(logger=MagicMock())
    seen: list[str] = []

    class _Raising:
        async def handle(self, event) -> None:
            raise RuntimeError("sibling failed")

    class _Counting:
        async def handle(self, event) -> None:
            seen.append(event.event_id)

    bus.register_handler("RequestStatusChangedEvent", _Raising())  # type: ignore[arg-type]
    bus.register_handler("RequestStatusChangedEvent", EventLogRecorder(repo))
    bus.register_handler("RequestStatusChangedEvent", _Counting())  # type: ignore[arg-type]

    await bus.publish(_live_events()[1])

    assert len(repo.entries) == 1 and len(seen) == 1


def test_events_dropped_under_publisher_backpressure_are_not_logged() -> None:
    """With the pending cap reached the publisher drops the event, so the recorder never sees it."""
    repo = _MemoryRepository()
    bus = EventBus(logger=MagicMock())
    bus.register_handler("RequestStatusChangedEvent", EventLogRecorder(repo))
    publisher = ConfigurableEventPublisher(mode="logging", event_bus=bus, max_pending=2)

    async def run() -> None:
        for event in [
            _live_events()[1].model_copy(update={"event_id": f"e-{n}"}) for n in range(5)
        ]:
            publisher.publish(event)
        await publisher.drain()

    asyncio.run(run())

    assert publisher.dropped_events == 3
    assert len(repo.entries) == 2


@pytest.fixture
def container() -> DIContainer:
    c = DIContainer()
    c.register_instance(LoggingPort, MagicMock())
    return c


def _recorders(bus: EventBus, event_type: str) -> list:
    return [h for h in bus.get_handlers_for_event(event_type) if isinstance(h, EventLogRecorder)]


def test_every_recorded_type_has_exactly_one_recorder_after_auto_registration(
    container: DIContainer,
) -> None:
    register_core_services(container)
    container.register_instance(EventLogRepository, _MemoryRepository())
    bus = container.get(EventBus)

    for event_type in RECORDED_EVENT_TYPES:
        assert len(_recorders(bus, event_type)) == 1
    # the handlers that were already there are still there
    assert len(bus.get_handlers_for_event("MachineStatusChangedEvent")) >= 2


def test_recorder_is_not_registered_when_events_are_disabled(container: DIContainer) -> None:
    from orb.config.managers.configuration_manager import ConfigurationManager

    manager = MagicMock()
    manager.app_config.events.enabled = False
    container.register_instance(ConfigurationManager, manager)
    register_core_services(container)
    container.register_instance(EventLogRepository, _MemoryRepository())

    bus = container.get(EventBus)

    assert all(not _recorders(bus, t) for t in RECORDED_EVENT_TYPES)


def test_a_backend_that_cannot_hold_the_log_does_not_stop_startup(container: DIContainer) -> None:
    register_core_services(container)

    def broken(_c):
        raise RuntimeError("no table")

    container.register_singleton(EventLogRepository, broken)

    bus = container.get(EventBus)

    assert all(not _recorders(bus, t) for t in RECORDED_EVENT_TYPES)
    assert container.get(EventPublisherPort) is not None


def test_entry_timestamps_are_utc() -> None:
    entry = entry_from_event(_live_events()[0])

    assert entry.occurred_at.tzinfo is not None
    assert entry.occurred_at.utcoffset() == timezone.utc.utcoffset(None)
