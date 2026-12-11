"""Request correlation DTO: one request with its logs, traces and metrics."""

from typing import Any

from orb.application.dto.base import BaseDTO


class RequestCorrelationDTO(BaseDTO):
    """A request joined with the telemetry recorded for it.

    ``logs``, ``traces`` and ``metrics`` each hold ``available``, ``reason`` and
    ``items``. A source that is not configured or fails reports
    ``available: false`` with a reason; the other sources are unaffected.
    """

    request_id: str
    request: dict[str, Any]
    logs: dict[str, Any]
    traces: dict[str, Any]
    metrics: dict[str, Any]
