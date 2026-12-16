"""Orchestrator for stopping machines."""

from __future__ import annotations

import asyncio
from functools import partial

from orb.application.dto.queries import GetMachineQuery, ListMachinesQuery
from orb.application.machine.commands import (
    UpdateMachineProviderDataCommand,
    UpdateMachineStatusCommand,
)
from orb.application.ports.command_bus_port import CommandBusPort
from orb.application.ports.query_bus_port import QueryBusPort
from orb.application.provider.commands import ExecuteProviderOperationCommand
from orb.application.services.orchestration.base import OrchestratorBase
from orb.application.services.orchestration.dtos import (
    Paginated,
    StopMachinesInput,
    StopMachinesOutput,
)
from orb.application.services.provider_registry_service import ProviderRegistryService
from orb.domain.base.operations import (
    Operation as ProviderOperation,
    OperationType as ProviderOperationType,
)
from orb.domain.base.ports.logging_port import LoggingPort


class StopMachinesOrchestrator(OrchestratorBase[StopMachinesInput, StopMachinesOutput]):
    """Orchestrator for stopping machines via the provider layer."""

    def __init__(
        self,
        command_bus: CommandBusPort,
        query_bus: QueryBusPort,
        logger: LoggingPort,
        provider_registry_service: ProviderRegistryService,
    ) -> None:
        self._command_bus = command_bus
        self._query_bus = query_bus
        self._logger = logger
        self._provider_registry_service = provider_registry_service

    async def execute(self, input: StopMachinesInput) -> StopMachinesOutput:
        self._logger.info(
            "StopMachinesOrchestrator: machine_ids=%s all=%s force=%s",
            input.machine_ids,
            input.all_machines,
            input.force,
        )

        if input.all_machines:
            result = await self._dispatch(
                "StopMachines.list",
                self._query_bus.execute(
                    ListMachinesQuery(
                        status="running",
                        provider_name=input.provider_name,
                        provider_type=input.provider_type,
                        filter_expressions=input.filter_expressions,
                    )
                ),
            )
            machine_dtos = result.items if isinstance(result, Paginated) else (result or [])
            machine_ids = [m.machine_id for m in machine_dtos]
        else:
            machine_ids = list(input.machine_ids)

        if not machine_ids:
            return StopMachinesOutput(
                stopped_machines=[],
                failed_machines=[],
                success=True,
                message="No machines to stop",
            )

        # Fetch per-machine coordinates and recorded provider ownership first so:
        # 1. Provider-specific strategies (e.g. k8s) can resolve the workload
        #    controller rather than treating a pod name as the target.
        # 2. Unpinned stop operations route each machine to its own recorded
        #    provider (or the non-health-gated priority pick) without stalling
        #    on or failing closed under HEALTH_BASED when a provider API is flaky.
        machine_provider_data: dict[str, dict] = {}
        machine_owners: dict[str, str] = {}
        for mid in machine_ids:
            try:
                dto = await self._query_bus.execute(GetMachineQuery(machine_id=mid))
                if dto is not None:
                    machine_provider_data[mid] = {
                        "provider_data": dto.provider_data or {},
                        "provider_api": dto.provider_api or "",
                        "resource_id": dto.resource_id or "",
                        "request_id": dto.request_id or "",
                    }
                    dto_provider = getattr(dto, "provider_name", None)
                    if isinstance(dto_provider, str) and dto_provider.strip():
                        machine_owners[mid] = dto_provider.strip()
            except Exception as exc:
                self._logger.warning(
                    "StopMachinesOrchestrator: could not fetch machine %s details: %s",
                    mid,
                    exc,
                )

        # Resolve the effective provider per machine: explicit name > explicit
        # type > machine's own recorded provider > non-health-gated active pick.
        provider_groups: dict[str, list[str]] = {}
        if input.provider_name:
            provider_groups[input.provider_name] = list(machine_ids)
        elif input.provider_type:
            provider_groups[input.provider_type] = list(machine_ids)
        else:
            fallback_provider: str | None = None
            for mid in machine_ids:
                owner = machine_owners.get(mid)
                if owner is None:
                    if fallback_provider is None:
                        try:
                            selection = await asyncio.to_thread(
                                partial(
                                    self._provider_registry_service.select_active_provider,
                                    check_health=False,
                                )
                            )
                            fallback_provider = selection.provider_name
                        except Exception as exc:
                            self._logger.error(
                                "StopMachinesOrchestrator: cannot resolve active provider: %s", exc
                            )
                            return StopMachinesOutput(
                                stopped_machines=[],
                                failed_machines=list(machine_ids),
                                success=False,
                                message=f"Cannot resolve active provider: {exc}",
                            )
                    owner = fallback_provider
                provider_groups.setdefault(owner, []).append(mid)

        stop_results: dict[str, bool] = {}
        per_machine_replicas: dict[str, int] = {}
        for strategy_override, group_ids in provider_groups.items():
            group_coords = {
                mid: machine_provider_data[mid] for mid in group_ids if mid in machine_provider_data
            }
            operation = ProviderOperation(
                operation_type=ProviderOperationType.STOP_INSTANCES,
                instance_ids=group_ids,
                machine_coordinates=group_coords,
            )
            command = ExecuteProviderOperationCommand(
                operation=operation, strategy_override=strategy_override
            )
            await self._dispatch("StopMachines", self._command_bus.execute(command))

            if command.result and command.result.get("success"):
                group_res: dict[str, bool] = command.result.get("data", {}).get("results", {})
                stop_results.update(group_res)
                # Per-machine pre-stop replica counts returned by the k8s provider
                # so start can restore the correct value later.
                group_replicas: dict[str, int] = (
                    command.result.get("data", {}).get("replicas_before_stop_per_machine") or {}
                )
                per_machine_replicas.update(group_replicas)
            else:
                for mid in group_ids:
                    stop_results[mid] = False

        stopped_machines: list[str] = []
        failed_machines: list[str] = []

        for machine_id, success in stop_results.items():
            if success:
                status_cmd = UpdateMachineStatusCommand(machine_id=machine_id, status="stopping")
                await self._command_bus.execute(status_cmd)
                # Persist the pre-stop replica count so start can restore the
                # correct value even after a manual scale event between stop
                # and start.
                replicas_count = per_machine_replicas.get(machine_id)
                if replicas_count is not None:
                    try:
                        pd_cmd = UpdateMachineProviderDataCommand(
                            machine_id=machine_id,
                            updates={"replicas_before_stop": replicas_count},
                        )
                        await self._command_bus.execute(pd_cmd)
                    except Exception as exc:
                        self._logger.warning(
                            "StopMachinesOrchestrator: could not persist replicas_before_stop "
                            "for %s: %s",
                            machine_id,
                            exc,
                        )
                stopped_machines.append(machine_id)
            else:
                failed_machines.append(machine_id)

        overall_success = len(failed_machines) == 0
        message = f"Stopped {len(stopped_machines)} machines"
        if failed_machines:
            message += f", failed to stop {len(failed_machines)}"

        return StopMachinesOutput(
            stopped_machines=stopped_machines,
            failed_machines=failed_machines,
            success=overall_success,
            message=message,
        )
