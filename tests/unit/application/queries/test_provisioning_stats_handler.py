"""Unit tests for GetProvisioningStatsHandler (completed-only, bounded read)."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from itertools import count
from unittest.mock import MagicMock

import pytest

from orb.application.dto.queries import GetProvisioningStatsQuery
from orb.application.queries import stats_handlers
from orb.application.queries.stats_handlers import GetProvisioningStatsHandler
from orb.domain.request.aggregate import Request
from orb.domain.request.value_objects import RequestId, RequestStatus, RequestType

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]

_NOW = datetime.now(timezone.utc)
_ids = count(1)


def _request(
    seconds: int | None,
    *,
    ago: timedelta = timedelta(minutes=5),
    status: RequestStatus = RequestStatus.COMPLETED,
    provider_name: str | None = "aws-prod",
    template_id: str = "tpl-a",
    completed: bool = True,
) -> Request:
    completed_at = _NOW - ago
    started_at = None if seconds is None else completed_at - timedelta(seconds=seconds)
    return Request(
        request_id=RequestId(value=f"req-{next(_ids):08d}-0000-0000-0000-000000000000"),
        request_type=RequestType.ACQUIRE,
        provider_type="aws",
        provider_name=provider_name,
        template_id=template_id,
        status=status,
        started_at=started_at,
        completed_at=completed_at if completed else None,
    )


class _FakeRequests:
    """Request repository whose only legitimate read is ``find_by_status``."""

    def __init__(self, rows: list[Request]) -> None:
        self._rows = rows
        self.status_calls: list[RequestStatus] = []

    def find_by_status(self, status: RequestStatus) -> list[Request]:
        self.status_calls.append(status)
        return [r for r in self._rows if r.status == status]

    def find_all(self) -> list[Request]:
        raise AssertionError("find_all must not be called")

    def find_by_date_range(self, *a, **kw) -> list[Request]:
        raise AssertionError("find_by_date_range must not be called")


def _handler(rows: list[Request]) -> tuple[GetProvisioningStatsHandler, _FakeRequests]:
    repo = _FakeRequests(rows)
    uow = MagicMock()
    uow.requests = repo

    @contextmanager
    def _create():
        yield uow

    factory = MagicMock()
    factory.create_unit_of_work.side_effect = _create
    handler = GetProvisioningStatsHandler(
        uow_factory=factory, logger=MagicMock(), error_handler=MagicMock()
    )
    return handler, repo


async def _run(rows: list[Request], **query):
    handler, repo = _handler(rows)
    return await handler.execute_query(GetProvisioningStatsQuery(**query)), repo


async def test_exact_count_average_and_percentiles():
    rows = [_request(s) for s in (10, 20, 30, 40, 100)]
    stats, repo = await _run(rows)
    (group,) = stats.groups
    assert group["count"] == 5
    assert group["avg"] == 40.0
    assert group["p50"] == 30
    assert group["p95"] == 100
    assert group["status"] == "complete"
    assert repo.status_calls == [RequestStatus.COMPLETED]


async def test_failed_pending_and_out_of_window_rows_are_excluded():
    rows = [
        _request(10),
        _request(500, status=RequestStatus.FAILED),
        _request(500, status=RequestStatus.PENDING),
        _request(500, ago=timedelta(days=3)),
    ]
    stats, _ = await _run(rows, window="24h")
    assert [g["count"] for g in stats.groups] == [1]
    assert stats.groups[0]["avg"] == 10.0


async def test_rows_without_start_or_completion_are_skipped_and_counted():
    rows = [_request(10), _request(None), _request(10, completed=False)]
    stats, _ = await _run(rows)
    assert stats.groups[0]["count"] == 1
    assert stats.skipped == 1


async def test_groups_by_provider_and_template_with_null_provider_group():
    rows = [
        _request(10),
        _request(20, provider_name=None),
        _request(30, template_id="tpl-b"),
    ]
    stats, _ = await _run(rows)
    keys = {(g["provider_name"], g["template_id"]) for g in stats.groups}
    assert keys == {("aws-prod", "tpl-a"), (None, "tpl-a"), ("aws-prod", "tpl-b")}


async def test_filters_by_provider_and_template():
    rows = [_request(10), _request(20, provider_name="other"), _request(30, template_id="tpl-b")]
    stats, _ = await _run(rows, provider_name="aws-prod", template_id="tpl-a")
    assert [(g["provider_name"], g["template_id"], g["count"]) for g in stats.groups] == [
        ("aws-prod", "tpl-a", 1)
    ]


async def test_cap_keeps_newest_rows_and_flags_truncation(monkeypatch):
    monkeypatch.setattr(stats_handlers, "MAX_REQUESTS", 3)
    # Durations encode age: smaller duration = newer completion.
    rows = [_request(d, ago=timedelta(minutes=d)) for d in (5, 1, 4, 2, 3)]
    stats, _ = await _run(rows)
    assert stats.truncated is True
    assert stats.groups[0]["count"] == 3
    assert stats.groups[0]["avg"] == 2.0  # newest three: 1, 2, 3


async def test_not_truncated_below_cap():
    stats, _ = await _run([_request(10)])
    assert stats.truncated is False


async def test_durations_are_whole_seconds():
    row = _request(10)
    row = row.model_copy(
        update={"started_at": row.completed_at - timedelta(seconds=10, milliseconds=900)}
    )
    stats, _ = await _run([row])
    assert stats.groups[0]["avg"] == 10.0


async def test_empty_result_has_no_groups():
    stats, _ = await _run([])
    assert stats.groups == []
    assert stats.total_count == 0
    assert stats.truncated is False


@pytest.mark.parametrize(
    ("window", "expected"),
    [("1h", "1h"), ("24h", "24h"), ("7d", "7d"), ("30d", "30d"), ("90d", "30d"), ("junk", "24h")],
)
async def test_window_is_clamped_to_thirty_days(window, expected):
    stats, _ = await _run([], window=window)
    assert stats.window == expected
