"""Service for orchestrating parallel deprovisioning operations.

This service extracts deprovisioning logic from command handlers,
following the Single Responsibility Principle.
"""

from __future__ import annotations

import asyncio
from typing import Any

from orb.application.ports.query_bus_port import QueryBusPort
from orb.application.ports.scheduler_port import SchedulerPort
from orb.application.services.machine_coordinates import load_machine_coordinates
from orb.application.services.template_snapshot import (
    SNAPSHOT_METADATA_KEY,
    restore_template_snapshot,
)
from orb.domain.base import UnitOfWorkFactory
from orb.domain.base.exceptions import OperationNotSupportedError, ProviderNotReadyError
from orb.domain.base.operation_outcome_rules import (
    TerminationDecision,
    decide_termination,
    decide_termination_exception,
)
from orb.domain.base.ports import ConfigurationPort, LoggingPort, ProviderSelectionPort
from orb.domain.request.value_objects import RequestId


def _group_result(
    decision: TerminationDecision, error_message: str | None = None
) -> dict[str, Any]:
    """Express a termination decision as the per-group result dict."""
    result: dict[str, Any] = {
        "success": decision.success,
        "partial": decision.partial,
        "terminated_instances": len(decision.successful_ids),
        "successful_instance_ids": decision.successful_ids,
        "failed_instance_ids": decision.failed_ids,
    }
    if not decision.success:
        result["error_message"] = error_message
    return result


class DeprovisioningOrchestrator:
    """Orchestrates parallel deprovisioning operations across providers."""

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        logger: LoggingPort,
        query_bus: QueryBusPort,
        provider_selection_port: ProviderSelectionPort,
        scheduler: SchedulerPort,
        config_manager: ConfigurationPort,
    ) -> None:
        """Initialize the orchestrator.

        Args:
            uow_factory: Factory for creating unit of work instances
            logger: Logging port for structured logging
            query_bus: Query bus for CQRS queries
            provider_selection_port: Port for provider operations
            scheduler: Scheduler port for formatting templates for providers
            config_manager: Configuration port for provider instance config
        """
        self.uow_factory = uow_factory
        self.logger = logger
        self._scheduler = scheduler
        self._config_manager = config_manager
        self._query_bus = query_bus
        self._provider_selection_port = provider_selection_port

    async def execute_deprovisioning(
        self, resource_groups: dict[tuple[str, str, str], list[Any]], request: Any
    ) -> dict[str, Any]:
        """Execute deprovisioning for grouped machines in parallel.

        Args:
            resource_groups: Dictionary mapping (provider_name, provider_api, resource_id) to machines
            request: Request aggregate for correlation

        Returns:
            Dictionary with success status, counts, and errors
        """
        try:
            # Create tasks for parallel execution
            tasks = []

            for (provider_name, provider_api, resource_id), machines in resource_groups.items():
                task = asyncio.create_task(
                    self._process_resource_group(
                        provider_name, provider_api, resource_id, machines, request
                    ),
                    name=f"terminate-{provider_name}-{provider_api}-{resource_id}",
                )
                tasks.append(task)

            # Execute all tasks in parallel
            self.logger.info("Executing %d termination operations in parallel", len(tasks))

            # Wait for all tasks to complete
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Process results
            success_count = 0
            error_count = 0
            errors = []
            successful_instance_ids: list[str] = []
            failed_instance_ids: list[str] = []
            group_machines_list = list(resource_groups.values())

            for i, result in enumerate(results):
                group_instance_ids = [m.machine_id.value for m in group_machines_list[i]]
                if isinstance(result, Exception):
                    error_count += 1
                    errors.append(str(result))
                    failed_instance_ids.extend(group_instance_ids)
                    self.logger.error("Task %s failed: %s", tasks[i].get_name(), result)
                elif isinstance(result, dict) and result.get("success", False):
                    success_count += 1
                    successful_instance_ids.extend(
                        result.get("successful_instance_ids", group_instance_ids)
                    )
                else:
                    error_count += 1
                    if isinstance(result, dict):
                        errors.append(result.get("error_message", "Unknown error"))
                        group_succeeded = list(result.get("successful_instance_ids") or [])
                        successful_instance_ids.extend(group_succeeded)
                        succeeded_set = set(group_succeeded)
                        group_failed = list(result.get("failed_instance_ids") or [])
                        unreported_failed = [
                            iid for iid in group_instance_ids if iid not in succeeded_set
                        ]
                        failed_instance_ids.extend([*group_failed, *unreported_failed])
                    else:
                        errors.append("Unknown error")
                        failed_instance_ids.extend(group_instance_ids)

            successful_instance_ids = list(dict.fromkeys(successful_instance_ids))
            succeeded_all = set(successful_instance_ids)
            failed_instance_ids = [
                iid for iid in dict.fromkeys(failed_instance_ids) if iid not in succeeded_all
            ]

            partial = error_count > 0 and len(successful_instance_ids) > 0

            self.logger.info(
                "Deprovisioning completed: %d successful, %d failed (partial=%s)",
                success_count,
                error_count,
                partial,
            )

            return {
                "success": error_count == 0,
                "partial": partial,
                "successful_operations": success_count,
                "failed_operations": error_count,
                "successful_instance_ids": successful_instance_ids,
                "failed_instance_ids": failed_instance_ids,
                "errors": errors,
            }

        except Exception as e:
            self.logger.error("Parallel deprovisioning execution failed: %s", e, exc_info=True)
            return {"success": False, "error_message": str(e)}

    def _load_snapshot_template(self, origin_request_id: Any, template_id: str) -> Any:
        """Return the template as provisioned, from the originating request.

        Returns ``None`` when the request carries no usable snapshot, in which
        case the caller falls back to resolving the stored template.
        """
        if not origin_request_id:
            return None
        try:
            with self.uow_factory.create_unit_of_work() as uow:
                origin = uow.requests.get_by_id(RequestId(value=str(origin_request_id)))
                metadata = dict(origin.metadata or {}) if origin else {}
        except Exception as exc:
            self.logger.warning(
                "Could not load template snapshot for request %s: %s", origin_request_id, exc
            )
            return None
        return restore_template_snapshot(metadata.get(SNAPSHOT_METADATA_KEY), template_id)

    async def _process_resource_group(
        self,
        provider_name: str,
        provider_api: str,
        resource_id: str,
        machines: list[Any],
        request: Any,
    ) -> dict[str, Any]:
        """Process machines from same resource for termination.

        Args:
            provider_name: Name of the provider instance
            provider_api: API used to create the resource (e.g., "EC2Fleet", "ASG")
            resource_id: Resource identifier
            machines: List of machine objects to terminate
            request: Request aggregate for correlation

        Returns:
            Dictionary with success status and details
        """
        try:
            instance_ids = [machine.machine_id.value for machine in machines]
            template_id = machines[0].template_id

            self.logger.info(
                "Processing resource group %s-%s-%s with %d machines",
                provider_name,
                provider_api,
                resource_id,
                len(machines),
            )

            # Get template for configuration
            template = self._load_snapshot_template(machines[0].request_id, template_id)
            if template is None:
                from orb.application.dto.queries import GetTemplateQuery

                template_query = GetTemplateQuery(template_id=template_id)
                template = await self._query_bus.execute(template_query)

            if not template:
                raise ValueError(f"Template not found: {template_id}")

            # Get scheduler for template formatting
            scheduler = self._scheduler
            template_config = scheduler.format_template_for_provider(template)

            self.logger.info("Using %s handler for resource %s", provider_api, resource_id)

            # Create operation using machine's actual provider context
            from orb.domain.base.operations import (
                Operation as ProviderOperation,
                OperationType as ProviderOperationType,
            )

            # Each machine carries its original provisioning request_id; all machines
            # in a resource group share the same resource so they share the same origin.
            origin_request_id = machines[0].request_id or ""

            operation = ProviderOperation(
                operation_type=ProviderOperationType.TERMINATE_INSTANCES,
                parameters={
                    "instance_ids": instance_ids,
                    "template_config": template_config,
                    "template_id": template_id,
                    "provider_api": provider_api,
                    "resource_id": resource_id,
                    "resource_mapping": {iid: (resource_id, 1) for iid in instance_ids},
                    "machine_coordinates": load_machine_coordinates(self.uow_factory, instance_ids),
                    "request_id": origin_request_id,
                    "request": request,
                },
                context={
                    "correlation_id": str(request.request_id),
                    "request_id": str(request.request_id),
                },
            )

            # Get provider configuration
            self._config_manager.get_provider_instance_config(provider_name)

            # Execute via provider selection port
            result = await self._provider_selection_port.execute_operation(provider_name, operation)

            decision = decide_termination(
                instance_ids, result.success, result.error_message, result.metadata
            )

            if decision.success:
                self.logger.info(
                    "Successfully terminated %d instances in resource %s",
                    len(instance_ids),
                    resource_id,
                )
                return _group_result(decision)

            if decision.foreign_ids:
                self.logger.warning(
                    "Provider reported %d instance ID(s) not in the request for resource %s; ignored",
                    len(decision.foreign_ids),
                    resource_id,
                )

            if decision.partial:
                self.logger.warning(
                    "Partial termination for resource %s: %d succeeded, %d failed: %s",
                    resource_id,
                    len(decision.successful_ids),
                    len(decision.failed_ids),
                    result.error_message,
                )
                return _group_result(decision, result.error_message)

            if decision.assumed_all_failed:
                self.logger.warning(
                    "Provider reported failure for resource %s but no failed instances; "
                    "treating all %d as failed",
                    resource_id,
                    len(instance_ids),
                )

            self.logger.error(
                "Termination failed for resource %s: %s", resource_id, result.error_message
            )
            return _group_result(decision, result.error_message)

        except (ProviderNotReadyError, OperationNotSupportedError) as e:
            # Nothing was terminated: report every machine as failed so the
            # callers leave them in their current state and the return request
            # can be retried. ``retryable`` is informational.
            self.logger.warning(
                "Provider could not terminate resource group %s: %s", resource_id, e.message
            )
            return {
                **_group_result(
                    decide_termination_exception(
                        [machine.machine_id.value for machine in machines]
                    ),
                    e.message,
                ),
                "retryable": isinstance(e, ProviderNotReadyError),
            }

        except Exception as e:
            self.logger.error("Failed to process resource group %s: %s", resource_id, e)
            return _group_result(
                decide_termination_exception([machine.machine_id.value for machine in machines]),
                str(e),
            )
