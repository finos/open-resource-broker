"""Orchestrator for acquiring (requesting) machines."""

from __future__ import annotations

from orb.application.dto.commands import CreateRequestCommand
from orb.application.dto.queries import SyncAndGetRequestQuery
from orb.application.ports.command_bus_port import CommandBusPort
from orb.application.ports.query_bus_port import QueryBusPort
from orb.application.services.orchestration.base import (
    MAX_CONSECUTIVE_POLL_ERRORS as _MAX_CONSECUTIVE_POLL_ERRORS,
    TERMINAL_STATUSES as _TERMINAL_STATUSES,
    OrchestratorBase,
)
from orb.application.services.orchestration.dtos import AcquireMachinesInput, AcquireMachinesOutput
from orb.domain.base.clock import Clock, SystemClock
from orb.domain.base.correlation import bind_correlation
from orb.domain.base.exceptions import ApplicationError
from orb.domain.base.ports.logging_port import LoggingPort


class AcquireMachinesOrchestrator(OrchestratorBase[AcquireMachinesInput, AcquireMachinesOutput]):
    """Orchestrator for requesting machines via a template."""

    def __init__(
        self,
        command_bus: CommandBusPort,
        query_bus: QueryBusPort,
        logger: LoggingPort,
        clock: Clock | None = None,
    ) -> None:
        self._clock = clock or SystemClock()
        self._command_bus = command_bus
        self._query_bus = query_bus
        self._logger = logger

    async def execute(self, input: AcquireMachinesInput) -> AcquireMachinesOutput:
        self._logger.info(
            "AcquireMachinesOrchestrator: template=%s count=%d",
            input.template_id,
            input.requested_count,
        )

        command = CreateRequestCommand(
            template_id=input.template_id,
            requested_count=input.requested_count,
            additional_data=input.additional_data,
            template_overrides=input.template_overrides or None,
        )
        await self._dispatch("AcquireMachines", self._command_bus.execute(command))
        request_id: str = command.created_request_id or ""

        status = "pending"
        machine_ids: list[str] = []

        with bind_correlation(request_id=request_id):
            if input.wait and request_id:
                status, machine_ids = await self._poll_until_terminal(
                    request_id, input.timeout_seconds
                )
            elif request_id:
                status = await self._read_stored_status(request_id)

        return AcquireMachinesOutput(
            request_id=request_id,
            status=status,
            machine_ids=machine_ids,
        )

    async def _read_stored_status(self, request_id: str) -> str:
        """Return the stored status of a just-created request, without a provider sync.

        The create handler may already have moved the request on (for example to a
        terminal failure), so reporting a fixed ``pending`` would be wrong. If the
        read fails the request was still created, so fall back to ``pending``.
        """
        try:
            result = await self._query_bus.execute(
                SyncAndGetRequestQuery(request_id=request_id, lightweight=True)
            )
        except Exception as exc:
            self._logger.warning("Could not read status of new request %s: %s", request_id, exc)
            return "pending"
        status_val = getattr(result, "status", None)
        if status_val is None:
            return "pending"
        return str(status_val.value if hasattr(status_val, "value") else status_val) or "pending"

    async def _poll_until_terminal(
        self, request_id: str, timeout_seconds: int
    ) -> tuple[str, list[str]]:
        """Poll SyncAndGetRequestQuery until terminal status or timeout."""
        start = self._clock.monotonic()
        consecutive_errors = 0
        while self._clock.monotonic() - start < timeout_seconds:
            try:
                query = SyncAndGetRequestQuery(
                    request_id=request_id, lightweight=False, skip_cache=True
                )
                result = await self._query_bus.execute(query)
                consecutive_errors = 0
                status_val = getattr(result, "status", None)
                status_str = (
                    status_val.value
                    if status_val is not None and hasattr(status_val, "value")
                    else str(status_val or "")
                )
                if status_str.lower() in _TERMINAL_STATUSES:
                    machines = getattr(result, "machine_references", []) or []
                    machine_ids = [str(getattr(m, "machine_id", m)) for m in machines]
                    return status_str, machine_ids
            except Exception as exc:
                consecutive_errors += 1
                self._logger.warning(
                    "Poll error for %s (%d/%d): %s",
                    request_id,
                    consecutive_errors,
                    _MAX_CONSECUTIVE_POLL_ERRORS,
                    exc,
                )
                if consecutive_errors >= _MAX_CONSECUTIVE_POLL_ERRORS:
                    raise ApplicationError(
                        f"Polling request {request_id} aborted after "
                        f"{consecutive_errors} consecutive errors: {exc}"
                    ) from exc
            await self._clock.async_sleep(self._poll_delay(start, timeout_seconds))
        return "timeout", []
