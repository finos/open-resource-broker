"""Ports for reading back the telemetry ORB emitted, scoped to one request."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class TelemetryReadResult:
    """Telemetry found for a request, or the reason none could be read.

    ``available`` is False when no backend is configured or the backend could
    not be queried; ``reason`` then says why. An available result with no items
    means the backend answered and holds nothing for the request.
    """

    items: list[dict[str, Any]] = field(default_factory=list)
    available: bool = True
    reason: str | None = None


class LogReadPort(ABC):
    """Read log records that carry a request id."""

    @abstractmethod
    async def read_logs(
        self, request_id: str, start: datetime, end: datetime
    ) -> TelemetryReadResult:
        """Return log records for ``request_id`` between ``start`` and ``end``."""
        pass


class TraceReadPort(ABC):
    """Read trace spans that carry a request id."""

    @abstractmethod
    async def read_traces(
        self, request_id: str, start: datetime, end: datetime
    ) -> TelemetryReadResult:
        """Return trace spans for ``request_id`` between ``start`` and ``end``."""
        pass


class MetricsReadPort(ABC):
    """Read metric series that relate to a request."""

    @abstractmethod
    async def read_metrics(
        self, request_id: str, start: datetime, end: datetime
    ) -> TelemetryReadResult:
        """Return metric samples for ``request_id`` between ``start`` and ``end``."""
        pass
