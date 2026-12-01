"""Orchestrator for getting machine metrics."""

from __future__ import annotations

from orb.application.dto.queries import GetMachineMetricsQuery
from orb.application.ports.query_bus_port import QueryBusPort
from orb.application.services.orchestration.base import OrchestratorBase
from orb.application.services.orchestration.dtos import (
    GetMachineMetricsInput,
    GetMachineMetricsOutput,
)
from orb.domain.base.exceptions import EntityNotFoundError
from orb.domain.base.ports.logging_port import LoggingPort


class GetMachineMetricsOrchestrator(
    OrchestratorBase[GetMachineMetricsInput, GetMachineMetricsOutput]
):
    """Orchestrator for retrieving time-series metrics for one machine."""

    def __init__(self, query_bus: QueryBusPort, logger: LoggingPort) -> None:
        self._query_bus = query_bus
        self._logger = logger

    async def execute(self, input: GetMachineMetricsInput) -> GetMachineMetricsOutput:  # type: ignore[return]
        self._logger.info(
            "GetMachineMetricsOrchestrator: machine_id=%s range=%s", input.machine_id, input.range
        )
        try:
            query = GetMachineMetricsQuery(machine_id=input.machine_id, range=input.range)
            return GetMachineMetricsOutput(metrics=await self._query_bus.execute(query))
        except EntityNotFoundError:
            return GetMachineMetricsOutput(metrics=None)
        except Exception as exc:
            self._logger.error("GetMachineMetrics failed: %s", exc)
            raise
