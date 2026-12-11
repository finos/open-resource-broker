"""Orchestrator for provisioning duration statistics."""

from __future__ import annotations

from orb.application.dto.queries import GetProvisioningStatsQuery
from orb.application.ports.query_bus_port import QueryBusPort
from orb.application.services.orchestration.base import OrchestratorBase
from orb.application.services.orchestration.dtos import (
    GetProvisioningStatsInput,
    GetProvisioningStatsOutput,
)
from orb.domain.base.ports.logging_port import LoggingPort


class GetProvisioningStatsOrchestrator(
    OrchestratorBase[GetProvisioningStatsInput, GetProvisioningStatsOutput]
):
    """Orchestrator for duration statistics of completed requests."""

    def __init__(self, query_bus: QueryBusPort, logger: LoggingPort) -> None:
        self._query_bus = query_bus
        self._logger = logger

    async def execute(self, input: GetProvisioningStatsInput) -> GetProvisioningStatsOutput:
        self._logger.info("GetProvisioningStatsOrchestrator: window=%s", input.window)
        query = GetProvisioningStatsQuery(
            window=input.window,
            provider_name=input.provider_name,
            template_id=input.template_id,
        )
        return GetProvisioningStatsOutput(stats=await self._query_bus.execute(query))
