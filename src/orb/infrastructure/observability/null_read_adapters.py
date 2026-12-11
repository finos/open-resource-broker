"""Telemetry readers used when no backend is configured. They never raise."""

from datetime import datetime

from orb.domain.base.ports.telemetry_read_ports import (
    LogReadPort,
    MetricsReadPort,
    TelemetryReadResult,
    TraceReadPort,
)

NO_BACKEND = "no backend configured"


def _unavailable() -> TelemetryReadResult:
    return TelemetryReadResult(items=[], available=False, reason=NO_BACKEND)


class NullLogReadAdapter(LogReadPort):
    async def read_logs(
        self, request_id: str, start: datetime, end: datetime
    ) -> TelemetryReadResult:
        return _unavailable()


class NullTraceReadAdapter(TraceReadPort):
    async def read_traces(
        self, request_id: str, start: datetime, end: datetime
    ) -> TelemetryReadResult:
        return _unavailable()


class NullMetricsReadAdapter(MetricsReadPort):
    async def read_metrics(
        self, request_id: str, start: datetime, end: datetime
    ) -> TelemetryReadResult:
        return _unavailable()
