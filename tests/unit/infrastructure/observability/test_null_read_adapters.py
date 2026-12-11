"""Telemetry read ports and their no-backend defaults."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from orb.domain.base.ports.telemetry_read_ports import (
    LogReadPort,
    MetricsReadPort,
    TelemetryReadResult,
    TraceReadPort,
)
from orb.infrastructure.observability.null_read_adapters import (
    NullLogReadAdapter,
    NullMetricsReadAdapter,
    NullTraceReadAdapter,
)

pytestmark = pytest.mark.unit

START = datetime(2026, 1, 1, tzinfo=timezone.utc)
END = datetime(2026, 1, 1, 1, tzinfo=timezone.utc)


@pytest.mark.asyncio
async def test_null_adapters_report_unavailable_without_raising():
    results = [
        await NullLogReadAdapter().read_logs("req-1", START, END),
        await NullTraceReadAdapter().read_traces("req-1", START, END),
        await NullMetricsReadAdapter().read_metrics("req-1", START, END),
    ]
    for result in results:
        assert result.items == []
        assert result.available is False
        assert result.reason == "no backend configured"


def test_null_adapters_implement_the_ports():
    assert isinstance(NullLogReadAdapter(), LogReadPort)
    assert isinstance(NullTraceReadAdapter(), TraceReadPort)
    assert isinstance(NullMetricsReadAdapter(), MetricsReadPort)


def test_result_is_immutable():
    result = TelemetryReadResult(items=[], available=True)
    with pytest.raises(AttributeError):
        result.available = False  # type: ignore[misc]


def test_registration_defaults_to_the_null_adapters():
    from unittest.mock import MagicMock

    from orb.bootstrap.port_registrations import register_port_adapters

    container = MagicMock()
    register_port_adapters(container)
    registered = {
        call.args[0]: call.args[1](container)
        for call in container.register_singleton.call_args_list
        if call.args[0] in (LogReadPort, TraceReadPort, MetricsReadPort)
    }
    assert isinstance(registered[LogReadPort], NullLogReadAdapter)
    assert isinstance(registered[TraceReadPort], NullTraceReadAdapter)
    assert isinstance(registered[MetricsReadPort], NullMetricsReadAdapter)
