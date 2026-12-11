"""GetRequestCorrelationHandler: one request joined with its logs, traces and metrics."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from orb.application.dto.queries import GetRequestCorrelationQuery
from orb.application.queries.correlation_handlers import GetRequestCorrelationHandler
from orb.domain.base.exceptions import EntityNotFoundError
from orb.domain.base.ports.telemetry_read_ports import (
    TelemetryReadResult,
)
from orb.domain.request.aggregate import Request
from orb.domain.request.value_objects import RequestId, RequestStatus, RequestType

pytestmark = pytest.mark.unit

RID = "req-12345678-0000-0000-0000-000000000000"
CREATED = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
DONE = CREATED + timedelta(minutes=5)


def _request(completed: bool = True) -> Request:
    return Request(
        request_id=RequestId(value=RID),
        request_type=RequestType.ACQUIRE,
        provider_type="aws",
        provider_name="aws-prod",
        template_id="tpl-a",
        status=RequestStatus.COMPLETED if completed else RequestStatus.IN_PROGRESS,
        machine_ids=["i-1", "i-2"],
        created_at=CREATED,
        completed_at=DONE if completed else None,
    )


class _Reader:
    def __init__(self, result=None, error: Exception | None = None) -> None:
        self.result = result or TelemetryReadResult(items=[{"k": "v"}])
        self.error = error
        self.calls: list[tuple[str, datetime, datetime]] = []

    async def _read(self, request_id, start, end):
        self.calls.append((request_id, start, end))
        if self.error:
            raise self.error
        return self.result

    read_logs = read_traces = read_metrics = _read


def _handler(request, logs=None, traces=None, metrics=None):
    uow = MagicMock()
    uow.requests.get_by_id.return_value = request

    @contextmanager
    def _create():
        yield uow

    factory = MagicMock()
    factory.create_unit_of_work.side_effect = _create
    return GetRequestCorrelationHandler(
        uow_factory=factory,
        logs=logs or _Reader(),
        traces=traces or _Reader(),
        metrics=metrics or _Reader(),
        logger=MagicMock(),
        error_handler=MagicMock(),
    )


@pytest.mark.asyncio
async def test_joins_request_with_each_telemetry_source():
    dto = await _handler(_request()).execute_query(GetRequestCorrelationQuery(request_id=RID))
    assert dto.request_id == RID
    assert dto.request["status"] == "complete"
    assert dto.request["machine_ids"] == ["i-1", "i-2"]
    for section in (dto.logs, dto.traces, dto.metrics):
        assert section == {"available": True, "reason": None, "items": [{"k": "v"}]}


@pytest.mark.asyncio
async def test_window_is_request_lifetime_plus_one_minute_each_side():
    logs = _Reader()
    await _handler(_request(), logs=logs).execute_query(GetRequestCorrelationQuery(request_id=RID))
    (_, start, end) = logs.calls[0]
    assert start == CREATED - timedelta(minutes=1)
    assert end == DONE + timedelta(minutes=1)


@pytest.mark.asyncio
async def test_open_ended_request_reads_until_now():
    logs = _Reader()
    before = datetime.now(timezone.utc)
    await _handler(_request(completed=False), logs=logs).execute_query(
        GetRequestCorrelationQuery(request_id=RID)
    )
    assert logs.calls[0][2] >= before


@pytest.mark.asyncio
async def test_one_failing_source_does_not_hide_the_others():
    dto = await _handler(_request(), traces=_Reader(error=RuntimeError("boom"))).execute_query(
        GetRequestCorrelationQuery(request_id=RID)
    )
    assert dto.traces["available"] is False
    assert "RuntimeError" in dto.traces["reason"]
    assert dto.logs["available"] is True
    assert dto.metrics["available"] is True


@pytest.mark.asyncio
async def test_no_backend_is_reported_per_source():
    from orb.infrastructure.observability.null_read_adapters import (
        NullLogReadAdapter,
        NullMetricsReadAdapter,
        NullTraceReadAdapter,
    )

    handler = _handler(
        _request(),
        logs=NullLogReadAdapter(),
        traces=NullTraceReadAdapter(),
        metrics=NullMetricsReadAdapter(),
    )
    dto = await handler.execute_query(GetRequestCorrelationQuery(request_id=RID))
    for section in (dto.logs, dto.traces, dto.metrics):
        assert section == {"available": False, "reason": "no backend configured", "items": []}
    assert dto.request["request_id"] == RID


@pytest.mark.asyncio
async def test_unknown_request_raises_not_found():
    with pytest.raises(EntityNotFoundError):
        await _handler(None).execute_query(GetRequestCorrelationQuery(request_id=RID))


@pytest.mark.asyncio
async def test_orchestrator_sends_the_query_and_wraps_the_result():
    from unittest.mock import AsyncMock

    from orb.application.services.orchestration.dtos import GetRequestCorrelationInput
    from orb.application.services.orchestration.get_request_correlation import (
        GetRequestCorrelationOrchestrator,
    )

    bus = MagicMock()
    bus.execute = AsyncMock(return_value="dto")
    out = await GetRequestCorrelationOrchestrator(bus, MagicMock()).execute(
        GetRequestCorrelationInput(request_id=RID)
    )
    assert out.correlation == "dto"
    assert bus.execute.call_args.args[0] == GetRequestCorrelationQuery(request_id=RID)


def test_input_requires_a_request_id():
    from orb.application.services.orchestration.dtos import GetRequestCorrelationInput
    from orb.domain.request.exceptions import RequestValidationError

    with pytest.raises(RequestValidationError):
        GetRequestCorrelationInput(request_id="")
