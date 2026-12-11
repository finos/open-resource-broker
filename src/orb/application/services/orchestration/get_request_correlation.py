"""Orchestrator that joins a request with its telemetry."""

from __future__ import annotations

from orb.application.dto.queries import GetRequestCorrelationQuery
from orb.application.ports.query_bus_port import QueryBusPort
from orb.application.services.orchestration.base import OrchestratorBase
from orb.application.services.orchestration.dtos import (
    GetRequestCorrelationInput,
    GetRequestCorrelationOutput,
)
from orb.domain.base.ports.logging_port import LoggingPort


class GetRequestCorrelationOrchestrator(
    OrchestratorBase[GetRequestCorrelationInput, GetRequestCorrelationOutput]
):
    """Orchestrator for a request's logs, traces and metrics."""

    def __init__(self, query_bus: QueryBusPort, logger: LoggingPort) -> None:
        self._query_bus = query_bus
        self._logger = logger

    async def execute(self, input: GetRequestCorrelationInput) -> GetRequestCorrelationOutput:
        self._logger.info("GetRequestCorrelationOrchestrator: request_id=%s", input.request_id)
        query = GetRequestCorrelationQuery(request_id=input.request_id)
        return GetRequestCorrelationOutput(correlation=await self._query_bus.execute(query))
