"""Event handlers run with the event's identifiers bound, in every task they spawn."""

from __future__ import annotations

import asyncio
import logging
from unittest.mock import MagicMock

import pytest

from orb.application.events.base.event_handler import EventHandler
from orb.application.events.bus.event_bus import EventBus
from orb.application.events.handlers.event_log_recorder import entry_from_event
from orb.domain.base.correlation import current_correlation
from orb.domain.base.events.domain_events import RequestCreatedEvent

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


def _event(provider_type: str | None = "aws") -> RequestCreatedEvent:
    return RequestCreatedEvent(
        aggregate_id="req-1",
        aggregate_type="Request",
        request_id="req-1",
        request_type="acquire",
        provider_type=provider_type,
        template_id="t",
        machine_count=1,
    )


class _Probe(EventHandler):
    def __init__(self, fail: bool = False) -> None:
        super().__init__(MagicMock())
        self.retry_count = 1
        self.fail = fail
        self.seen: dict[str, dict[str, str]] = {}

    async def process_event(self, event) -> None:
        self.seen["handler"] = current_correlation()
        self.seen["thread"] = await asyncio.to_thread(current_correlation)
        if self.fail:
            raise RuntimeError("boom")


async def test_bus_task_and_worker_thread_see_the_ids_and_the_caller_is_left_clean():
    probe = _Probe()
    bus = EventBus()
    bus.register_handler("RequestCreatedEvent", probe)

    await bus.publish(_event())

    expected = {"request_id": "req-1", "provider_type": "aws", "request_type": "acquire"}
    assert probe.seen["handler"] == expected
    assert probe.seen["thread"] == expected
    assert current_correlation() == {}


async def test_ids_are_released_when_the_handler_raises():
    probe = _Probe(fail=True)
    with pytest.raises(RuntimeError):
        await probe.handle(_event())
    assert current_correlation() == {}


async def test_missing_provider_type_is_left_unbound():
    probe = _Probe()
    await probe.handle(_event(provider_type=None))
    assert "provider_type" not in probe.seen["handler"]


async def test_log_from_a_child_logger_inside_a_handler_carries_the_request_id():
    from orb.infrastructure.logging.log_filter import (
        install_correlation_record_factory,
        restore_record_factory,
    )

    records: list[logging.LogRecord] = []

    class _Capture(logging.Handler):
        def emit(self, record):
            records.append(record)

    class _Logging(_Probe):
        async def process_event(self, event) -> None:
            logging.getLogger("orb.x.y").warning("inside")

    root = logging.getLogger()
    handler = _Capture()
    root.addHandler(handler)
    previous = install_correlation_record_factory()
    try:
        await _Logging().handle(_event())
    finally:
        restore_record_factory(previous)
        root.removeHandler(handler)
    (record,) = [r for r in records if r.getMessage() == "inside"]
    assert record._orb_correlation["request_id"] == "req-1"


def test_event_log_entries_do_not_persist_the_provider_type():
    entry = entry_from_event(_event())
    assert "provider_type" not in entry.details
