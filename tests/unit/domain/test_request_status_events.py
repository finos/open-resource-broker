"""Every status change of a request queues a RequestStatusChangedEvent; other edits queue none."""

from __future__ import annotations

import pytest

from orb.domain.request.aggregate import Request
from orb.domain.request.request_types import RequestStatus
from orb.domain.request.value_objects import RequestType


def _request() -> Request:
    return Request.create_new_request(RequestType.ACQUIRE, "tmpl", 2, "aws")


def _status_events(request: Request) -> list:
    return [e for e in request.get_domain_events() if e.event_type == "RequestStatusChangedEvent"]


@pytest.mark.unit
class TestStatusChangeEmitsAnEvent:
    def test_update_status_carries_old_new_and_reason(self) -> None:
        updated = _request().update_status(RequestStatus.IN_PROGRESS, "provider accepted")

        (event,) = _status_events(updated)
        assert (event.old_status, event.new_status, event.reason) == (
            "pending",
            "in_progress",
            "provider accepted",
        )

    def test_forced_failure_keeps_the_creation_event_and_adds_a_failure(self) -> None:
        created = _request()

        failed = created.update_status(RequestStatus.FAILED, "System error", force=True)

        kinds = [e.event_type for e in failed.get_domain_events()]
        assert kinds == ["RequestCreatedEvent", "RequestStatusChangedEvent"]

    def test_fail_and_cancel_emit_with_their_message(self) -> None:
        failed = _request().fail("no capacity")
        cancelled = _request().cancel("not needed")

        assert [e.reason for e in _status_events(failed)] == ["no capacity"]
        assert [(e.new_status, e.reason) for e in _status_events(cancelled)] == [
            ("cancelled", "not needed")
        ]

    def test_update_to_the_same_status_emits_nothing(self) -> None:
        request = _request()

        same = request.update_status(RequestStatus.PENDING, "still waiting")

        assert _status_events(same) == []


@pytest.mark.unit
class TestEditsThatKeepTheStatusEmitNothing:
    """The writers that only stamp, tag or attach ids never change the status.

    Their saves therefore have nothing to log, and no event is published for them.
    """

    @pytest.mark.parametrize(
        "edit",
        [
            lambda r: r.update_metadata({"note": "x"}),
            lambda r: r.add_resource_id("fleet-1"),
            lambda r: r.add_machine_ids(["i-1"]),
            lambda r: r.update_machine_ids(["i-1"]),
            lambda r: r.set_provider_data({"k": "v"}),
        ],
    )
    def test_status_stays_and_no_status_event_is_queued(self, edit) -> None:
        request = _request()

        edited = edit(request)

        assert edited.status == request.status
        assert _status_events(edited) == []
