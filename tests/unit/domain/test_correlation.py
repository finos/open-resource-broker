"""Correlation identifiers: binding, allowlists and the provider type on request events."""

from __future__ import annotations

import pytest

from orb.domain.base import correlation
from orb.domain.base.correlation import (
    LOG_FIELDS,
    METRIC_ATTRS,
    bind_correlation,
    current_correlation,
    metric_attributes,
)
from orb.domain.request.aggregate import Request
from orb.domain.request.request_types import RequestStatus
from orb.domain.request.value_objects import RequestType

pytestmark = pytest.mark.unit


def test_metric_labels_are_a_small_enumeration_without_ids():
    assert METRIC_ATTRS == {"provider_type", "request_type"}
    assert METRIC_ATTRS < LOG_FIELDS
    assert "request_id" not in METRIC_ATTRS
    assert "machine_id" not in METRIC_ATTRS


def test_metric_attributes_drops_unknown_and_unset_keys():
    out = metric_attributes(
        provider_type="aws", request_type=None, request_id="req-1", status="complete"
    )
    assert out == {"provider_type": "aws"}


def test_bind_sets_and_restores_values_and_ignores_unknown_names():
    with bind_correlation(request_id="req-1", bogus="x", machine_id=None):
        assert current_correlation() == {"request_id": "req-1"}
        with bind_correlation(machine_id="m-1"):
            assert current_correlation() == {"request_id": "req-1", "machine_id": "m-1"}
        assert current_correlation() == {"request_id": "req-1"}
    assert current_correlation() == {}


def test_bind_resets_when_the_block_raises():
    def fail_inside_bind():
        with bind_correlation(request_id="req-1"):
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        fail_inside_bind()
    assert current_correlation() == {}


def test_listeners_see_the_bound_values_and_cannot_break_the_caller():
    seen: list[dict] = []

    def good(values):
        seen.append(dict(values))

    def bad(values):
        raise RuntimeError("listener failed")

    correlation.add_listener(bad)
    correlation.add_listener(good)
    try:
        with bind_correlation(request_id="req-1"):
            assert current_correlation() == {"request_id": "req-1"}
    finally:
        correlation.remove_listener(bad)
        correlation.remove_listener(good)
    assert seen == [{"request_id": "req-1"}]
    assert correlation._listeners == []


def test_request_events_carry_the_provider_type():
    created = Request.create_new_request(RequestType.ACQUIRE, "tmpl", 2, "aws")
    (event,) = created.get_domain_events()
    assert event.provider_type == "aws"

    returned = Request.create_return_request(["m-1"], "aws", None, None)
    assert [e.provider_type for e in returned.get_domain_events()] == ["aws"]

    progressed = created.update_status(RequestStatus.IN_PROGRESS)
    assert {e.provider_type for e in progressed.get_domain_events()} == {"aws"}

    completed = progressed.complete()
    kinds = {e.event_type: e.provider_type for e in completed.get_domain_events()}
    assert kinds["RequestCompletedEvent"] == "aws"
    assert kinds["RequestStatusChangedEvent"] == "aws"


def test_events_built_without_a_provider_type_stay_valid():
    from orb.domain.base.events.domain_events import RequestCreatedEvent

    event = RequestCreatedEvent(
        aggregate_id="req-1",
        aggregate_type="Request",
        request_id="req-1",
        request_type="acquire",
        template_id="t",
        machine_count=1,
    )
    assert event.provider_type is None
