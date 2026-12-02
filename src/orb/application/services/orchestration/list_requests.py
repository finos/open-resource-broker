"""Orchestrator for listing requests.

Forwards filter, sort, search, and pagination parameters to the query
handler and encodes the next cursor from the handler's reported
``total_count``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from orb.application.dto.queries import SyncAndListActiveRequestsQuery
from orb.application.ports.command_bus_port import CommandBusPort
from orb.application.ports.query_bus_port import QueryBusPort
from orb.application.request.queries import ListRequestsQuery
from orb.application.services.orchestration.base import OrchestratorBase
from orb.application.services.orchestration.dtos import (
    ListRequestsInput,
    ListRequestsOutput,
    Paginated,
    encode_cursor,
)
from orb.application.services.orchestration.page_cursor import (
    decode_page_cursor,
    next_cursor_for,
    query_fingerprint,
)
from orb.domain.base.exceptions import ValidationError
from orb.domain.base.ports.logging_port import LoggingPort
from orb.domain.base.utils import parse_iso_datetime

_DEFAULT_SORT = "-created_at"

_TIME_FORMAT_HINT = (
    "ISO-8601 as accepted by Python datetime.fromisoformat; "
    "use YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS[.ffffff][Z|+HH:MM]"
)


def _parse_bound(name: str, value: Optional[str]) -> Optional[datetime]:
    """Parse one range bound to aware UTC; blank means unset."""
    if value is None or not value.strip():
        return None
    try:
        return parse_iso_datetime(value).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        # OverflowError: a non-UTC offset at the datetime limits has no UTC form
        # The offending value is not echoed back to the caller or the log.
        raise ValidationError(f"{name} is not a valid timestamp: {_TIME_FORMAT_HINT}") from None


class ListRequestsOrchestrator(OrchestratorBase[ListRequestsInput, ListRequestsOutput]):
    """Orchestrator for listing requests."""

    def __init__(
        self, command_bus: CommandBusPort, query_bus: QueryBusPort, logger: LoggingPort
    ) -> None:
        self._command_bus = command_bus
        self._query_bus = query_bus
        self._logger = logger

    async def execute(self, input: ListRequestsInput) -> ListRequestsOutput:
        self._logger.info(
            "ListRequestsOrchestrator: status=%s limit=%s sync=%s",
            input.status,
            input.limit,
            input.sync,
        )

        if input.sync and (input.q or input.sort):
            raise ValidationError("q and sort are not supported with sync=true")

        start_time = _parse_bound("start_time", input.start_time)
        end_time = _parse_bound("end_time", input.end_time)
        if input.sync and (start_time or end_time):
            raise ValidationError("start_time and end_time are not supported with sync=true")
        if start_time and end_time and start_time > end_time:
            raise ValidationError("start_time must not be after end_time")

        sort = input.sort if input.sort else _DEFAULT_SORT
        fingerprint = query_fingerprint(
            "requests",
            status=input.status,
            template_id=input.template_id,
            request_type=input.request_type,
            provider_name=input.provider_name,
            provider_type=input.provider_type,
            q=input.q,
            filter_expressions=input.filter_expressions,
            sync=input.sync,
            sort=sort,
            start_time=start_time.isoformat() if start_time else None,
            end_time=end_time.isoformat() if end_time else None,
        )
        decoded = decode_page_cursor(input.cursor, fingerprint, sort)
        offset = decoded.offset if decoded else input.offset

        if input.sync:
            # SyncAndListActiveRequestsQuery doesn't support q/sort (handler slices
            # before sync for perf — see handler docstring). Pagination
            # metadata still flows through Paginated.
            query = SyncAndListActiveRequestsQuery(
                limit=input.limit,
                offset=offset,
                all_resources=True,
                status=input.status,
                template_id=input.template_id,
                provider_name=input.provider_name,
                provider_type=input.provider_type,
                filter_expressions=input.filter_expressions,
            )
        else:
            query = ListRequestsQuery(
                status=input.status,
                limit=input.limit,
                offset=offset,
                template_id=input.template_id,
                request_type=input.request_type,
                provider_name=input.provider_name,
                provider_type=input.provider_type,
                filter_expressions=input.filter_expressions,
                q=input.q,
                sort=sort,
                after=decoded.position if decoded else None,
                start_time=start_time,
                end_time=end_time,
            )

        result = await self._dispatch("ListRequests", self._query_bus.execute(query))
        if isinstance(result, Paginated):
            items = [self._to_dict(r) for r in result.items]
            total_count = result.total_count
        else:
            items = [self._to_dict(r) for r in (result or [])]
            total_count = len(items)

        handled, next_cursor = next_cursor_for(
            result, fingerprint=fingerprint, sort=sort, offset=offset, returned=len(items)
        )
        if not handled:
            effective_limit = input.limit if input.limit is not None else total_count
            if effective_limit and total_count > offset + effective_limit:
                next_cursor = encode_cursor(offset + effective_limit)

        return ListRequestsOutput(
            requests=items,
            count=len(items),
            next_cursor=next_cursor,
            total_count=total_count,
        )

    @staticmethod
    def _to_dict(obj: object) -> dict:
        if hasattr(obj, "to_dict"):
            return obj.to_dict()  # type: ignore[union-attr]  # receiver is typed object, so to_dict is not known to the checker
        if hasattr(obj, "model_dump"):
            return obj.model_dump()  # type: ignore[union-attr]  # receiver is typed object, so model_dump is not known to the checker
        return dict(obj) if isinstance(obj, dict) else {"data": str(obj)}
