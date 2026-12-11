"""Metrics emitted by MetricsEventHandler carry only allowlisted attributes."""

from __future__ import annotations

import ast
import inspect

import pytest

from orb.application.events.handlers import metrics_event_handler
from orb.application.events.handlers.metrics_event_handler import MetricsEventHandler
from orb.domain.base.correlation import METRIC_ATTRS
from orb.domain.base.events.domain_events import (
    RequestCompletedEvent,
    RequestCreatedEvent,
    RequestFailedEvent,
    RequestStatusChangedEvent,
)

pytestmark = pytest.mark.unit

_COMMON = dict(
    aggregate_id="req-1",
    aggregate_type="Request",
    request_id="req-1",
    request_type="acquire",
    provider_type="aws",
)


class _Instrument:
    def __init__(self, sink: list[dict]) -> None:
        self._sink = sink

    def add(self, value, attributes=None, **kw):
        self._sink.append(dict(attributes or {}))

    def record(self, value, attributes=None, **kw):
        self._sink.append(dict(attributes or {}))


class _Meter:
    def __init__(self) -> None:
        self.emitted: list[dict] = []

    def _make(self, *a, **kw):
        return _Instrument(self.emitted)

    create_counter = create_up_down_counter = create_histogram = _make


def _events():
    created = RequestCreatedEvent(**_COMMON, template_id="t", machine_count=1)
    return (
        [
            created,
            RequestCompletedEvent(**_COMMON, completion_status="complete", machine_ids=["m-1"]),
        ],
        [
            created,
            RequestFailedEvent(**_COMMON, error_message="x", failure_reason="y"),
        ],
        [
            created,
            RequestStatusChangedEvent(**_COMMON, old_status="pending", new_status="timeout"),
        ],
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("sequence", range(3))
async def test_every_attribute_key_is_on_the_metric_allowlist(monkeypatch, sequence):
    meter = _Meter()
    monkeypatch.setattr(metrics_event_handler, "_get_meter", lambda: meter)
    handler = MetricsEventHandler()
    for event in _events()[sequence]:
        await handler.handle(event)
    assert meter.emitted
    for attrs in meter.emitted:
        assert set(attrs) <= METRIC_ATTRS


def test_every_attributes_argument_is_built_by_the_allowlist_helper():
    tree = ast.parse(inspect.getsource(metrics_event_handler))
    calls = [
        kw.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        for kw in node.keywords
        if kw.arg == "attributes"
    ]
    assert calls
    for value in calls:
        assert isinstance(value, ast.Call)
        assert getattr(value.func, "id", None) in {"metric_attributes", "_attrs"}

    helper = next(
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_attrs"
    )
    (ret,) = [n for n in ast.walk(helper) if isinstance(n, ast.Return)]
    assert isinstance(ret.value, ast.Call) and ret.value.func.id == "metric_attributes"  # type: ignore[attr-defined]  # asserted to be a Name call on the line above
