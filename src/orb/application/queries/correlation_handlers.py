"""Query handler that joins a request with its telemetry."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from orb.application.base.handlers import BaseQueryHandler
from orb.application.decorators import query_handler
from orb.application.dto.queries import GetRequestCorrelationQuery
from orb.application.dto.request_correlation import RequestCorrelationDTO
from orb.domain.base import UnitOfWorkFactory
from orb.domain.base.exceptions import EntityNotFoundError
from orb.domain.base.ports import ErrorHandlingPort, LoggingPort
from orb.domain.base.ports.telemetry_read_ports import (
    LogReadPort,
    MetricsReadPort,
    TelemetryReadResult,
    TraceReadPort,
)
from orb.domain.request.aggregate import Request
from orb.domain.request.value_objects import RequestId

# Telemetry is stamped by the backend, whose clock can differ a little from ours.
_WINDOW_MARGIN = timedelta(minutes=1)


def _request_summary(request: Request) -> dict[str, Any]:
    def stamp(value: datetime | None) -> str | None:
        return value.isoformat() if value else None

    return {
        "request_id": str(request.request_id.value),
        "request_type": request.request_type.value,
        "status": request.status.value,
        "status_message": request.status_message,
        "provider_type": request.provider_type,
        "provider_name": request.provider_name,
        "template_id": request.template_id,
        "machine_ids": list(request.machine_ids),
        "created_at": stamp(request.created_at),
        "started_at": stamp(request.started_at),
        "completed_at": stamp(request.completed_at),
    }


def _section(result: TelemetryReadResult) -> dict[str, Any]:
    return {"available": result.available, "reason": result.reason, "items": list(result.items)}


@query_handler(GetRequestCorrelationQuery)
class GetRequestCorrelationHandler(
    BaseQueryHandler[GetRequestCorrelationQuery, RequestCorrelationDTO]
):
    """Join a request with logs, traces and metrics from the configured backends.

    The read window runs from the request's creation to its completion (or now),
    widened by a minute on each side. Each source is read on its own, so one
    failing backend leaves the others in the result.
    """

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        logs: LogReadPort,
        traces: TraceReadPort,
        metrics: MetricsReadPort,
        logger: LoggingPort,
        error_handler: ErrorHandlingPort,
    ) -> None:
        super().__init__(logger, error_handler)
        self.uow_factory = uow_factory
        self._log_reader = logs
        self._trace_reader = traces
        self._metric_reader = metrics

    async def execute_query(self, query: GetRequestCorrelationQuery) -> RequestCorrelationDTO:
        with self.uow_factory.create_unit_of_work() as uow:
            request = uow.requests.get_by_id(RequestId(value=query.request_id))
        if request is None:
            raise EntityNotFoundError("Request", query.request_id)

        start = request.created_at - _WINDOW_MARGIN
        end = (request.completed_at or datetime.now(timezone.utc)) + _WINDOW_MARGIN
        rid = str(request.request_id.value)

        return RequestCorrelationDTO(
            request_id=rid,
            request=_request_summary(request),
            logs=await self._read("logs", self._log_reader.read_logs, rid, start, end),
            traces=await self._read("traces", self._trace_reader.read_traces, rid, start, end),
            metrics=await self._read("metrics", self._metric_reader.read_metrics, rid, start, end),
        )

    async def _read(self, name: str, read, request_id: str, start, end) -> dict[str, Any]:
        try:
            return _section(await read(request_id, start, end))
        except Exception as exc:
            self.logger.warning("Telemetry read for %s failed: %s", name, type(exc).__name__)
            return _section(
                TelemetryReadResult(
                    items=[], available=False, reason=f"{name} read failed: {type(exc).__name__}"
                )
            )
