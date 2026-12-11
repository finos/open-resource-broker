"""Query handler for provisioning duration statistics."""

from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from orb.application.base.handlers import BaseQueryHandler
from orb.application.decorators import query_handler
from orb.application.dto.provisioning_stats import ProvisioningStatsDTO
from orb.application.dto.queries import GetProvisioningStatsQuery
from orb.domain.base import UnitOfWorkFactory
from orb.domain.base.ports import ErrorHandlingPort, LoggingPort
from orb.domain.request.aggregate import Request
from orb.domain.request.value_objects import RequestStatus

# Newest completed requests kept per query; older rows are dropped and the
# result is flagged ``truncated``.
MAX_REQUESTS = 10_000

_MAX_WINDOW_HOURS = 30 * 24
_DEFAULT_WINDOW = "24h"
_WINDOW_PATTERN = re.compile(r"^(\d+)([hd])$")


def _parse_window(window: str) -> tuple[str, timedelta]:
    """Return the effective window label and span; unknown values fall back to 24h."""
    match = _WINDOW_PATTERN.match(window or "")
    if match is None:
        return _DEFAULT_WINDOW, timedelta(hours=24)
    hours = int(match.group(1)) * (24 if match.group(2) == "d" else 1)
    if hours > _MAX_WINDOW_HOURS:
        return "30d", timedelta(hours=_MAX_WINDOW_HOURS)
    return window, timedelta(hours=hours)


def _nearest_rank(sorted_values: list[int], percentile: int) -> int:
    rank = math.ceil(percentile / 100 * len(sorted_values))
    return sorted_values[max(rank, 1) - 1]


@query_handler(GetProvisioningStatsQuery)
class GetProvisioningStatsHandler(
    BaseQueryHandler[GetProvisioningStatsQuery, ProvisioningStatsDTO]
):
    """Duration statistics for completed requests.

    Only completed rows are read from storage (``find_by_status``); the time
    window is applied in process on ``completed_at``, because no repository
    method filters on it in storage. The newest ``MAX_REQUESTS`` rows are kept.
    """

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        logger: LoggingPort,
        error_handler: ErrorHandlingPort,
    ) -> None:
        super().__init__(logger, error_handler)
        self.uow_factory = uow_factory

    async def execute_query(self, query: GetProvisioningStatsQuery) -> ProvisioningStatsDTO:
        label, span = _parse_window(query.window)
        cutoff = datetime.now(timezone.utc) - span

        with self.uow_factory.create_unit_of_work() as uow:
            rows = uow.requests.find_by_status(RequestStatus.COMPLETED)

        in_window = [
            r
            for r in rows
            if r.completed_at is not None
            and r.completed_at >= cutoff
            and (query.provider_name is None or r.provider_name == query.provider_name)
            and (query.template_id is None or r.template_id == query.template_id)
        ]
        in_window.sort(key=lambda r: r.completed_at, reverse=True)  # type: ignore[arg-type,return-value]  # completed_at is non-None after the filter above
        truncated = len(in_window) > MAX_REQUESTS
        kept = in_window[:MAX_REQUESTS]

        durations: dict[tuple[Optional[str], str], list[int]] = {}
        skipped = 0
        for request in kept:
            if request.started_at is None:
                skipped += 1
                continue
            durations.setdefault((request.provider_name, request.template_id), []).append(
                _duration(request)
            )

        groups = []
        for (provider_name, template_id), values in sorted(
            durations.items(), key=lambda kv: (kv[0][0] or "", kv[0][1])
        ):
            values.sort()
            groups.append(
                {
                    "provider_name": provider_name,
                    "template_id": template_id,
                    "status": RequestStatus.COMPLETED.value,
                    "count": len(values),
                    "avg": sum(values) / len(values),
                    "p50": _nearest_rank(values, 50),
                    "p95": _nearest_rank(values, 95),
                }
            )
        return ProvisioningStatsDTO(
            window=label,
            groups=groups,
            total_count=sum(g["count"] for g in groups),
            skipped=skipped,
            truncated=truncated,
        )


def _duration(request: Request) -> int:
    assert request.started_at is not None and request.completed_at is not None  # noqa: S101  # callers filter both timestamps first
    return int((request.completed_at - request.started_at).total_seconds())
