"""Command handlers for request creation operations."""

from __future__ import annotations

import asyncio
from typing import Any

from orb.application.base.handlers import BaseCommandHandler
from orb.application.decorators import command_handler
from orb.application.dto.commands import (
    CreateRequestCommand,
    CreateReturnRequestCommand,
)
from orb.application.ports.command_bus_port import CommandBusPort
from orb.application.ports.query_bus_port import QueryBusPort
from orb.application.services.deprovisioning_orchestrator import DeprovisioningOrchestrator
from orb.application.services.provider_validation_service import ProviderValidationService
from orb.application.services.provisioning_orchestration_service import (
    ProvisioningOrchestrationService,
)
from orb.application.services.provisioning_writes import (
    retry_on_concurrency,
    save_provisioning_state,
)
from orb.application.services.template_overrides import apply_template_overrides
from orb.domain.base import UnitOfWorkFactory
from orb.domain.base.configuration_service import DomainConfigurationService
from orb.domain.base.exceptions import ApplicationError, EntityNotFoundError
from orb.domain.base.ports import (
    ErrorHandlingPort,
    EventPublisherPort,
    LoggingPort,
    ProviderSelectionPort,
)
from orb.domain.request.aggregate import Request
from orb.domain.request.exceptions import RequestValidationError
from orb.domain.request.fulfilment_state_machine import FulfilmentStateMachine
from orb.domain.request.request_identifiers import RequestId
from orb.domain.request.request_types import RequestStatus
from orb.domain.request.value_objects import RequestType

_MAX_IDS_IN_MESSAGE = 10


def _format_id_list(ids: list[str], cap: int = _MAX_IDS_IN_MESSAGE) -> str:
    """Render IDs for a request message, listing at most ``cap`` of them."""
    unique = list(dict.fromkeys(ids))
    if len(unique) <= cap:
        return ", ".join(unique)
    return f"{', '.join(unique[:cap])}, +{len(unique) - cap} more"


@command_handler(CreateRequestCommand)  # type: ignore[arg-type]
class CreateMachineRequestHandler(BaseCommandHandler[CreateRequestCommand, None]):
    """Handler for creating machine requests.

    CQRS Compliance: This command handler returns None (void).
    The created request_id is stored in command.created_request_id for callers to use.
    """

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        logger: LoggingPort,
        event_publisher: EventPublisherPort,
        error_handler: ErrorHandlingPort,
        query_bus: QueryBusPort,  # QueryBus is required for template lookup
        provider_selection_port: ProviderSelectionPort,
        provisioning_service: ProvisioningOrchestrationService,
        provider_validation_service: ProviderValidationService,
        state_machine: FulfilmentStateMachine,
    ) -> None:
        """Initialize the instance."""
        super().__init__(logger, event_publisher, error_handler)
        self.uow_factory = uow_factory
        self._query_bus = query_bus
        self._provider_selection_port = provider_selection_port

        # Initialize services
        from orb.application.services.request_creation_service import RequestCreationService
        from orb.application.services.request_status_management_service import (
            RequestStatusManagementService,
        )

        self._request_creation_service = RequestCreationService(logger)
        self._provisioning_service = provisioning_service
        self._status_service = RequestStatusManagementService(
            uow_factory, logger, state_machine=state_machine
        )
        self._provider_validation_service = provider_validation_service

    async def validate_command(self, command: CreateRequestCommand) -> None:
        """Validate create request command."""
        await super().validate_command(command)
        if not command.template_id:
            raise RequestValidationError("template_id is required")
        if not command.requested_count or command.requested_count <= 0:
            raise RequestValidationError("requested_count must be positive")

    async def execute_command(self, command: CreateRequestCommand) -> None:
        """Handle machine request creation by orchestrating services.

        CQRS Compliance: Returns None. The created request_id is stored in
        command.created_request_id for callers to use in subsequent queries.
        """
        self.logger.info("Creating machine request for template: %s", command.template_id)

        # Load template and select provider
        template = await self._load_template(command.template_id)
        if command.template_overrides:
            template = apply_template_overrides(template, command.template_overrides)
        selection_result = await self._provider_validation_service.select_and_validate_provider(
            template
        )

        # Create request aggregate
        request = self._request_creation_service.create_machine_request(
            command, template, selection_result
        )

        # Store request_id in command immediately so caller always has it
        command.created_request_id = str(request.request_id)

        # Persist with initial status so get_request_status works even if provisioning throws
        await self._persist_and_publish(request)

        # Handle dry-run fast path
        if request.metadata.get("dry_run", False):
            request = self._handle_dry_run(request)
            await self._persist_and_publish(request)
        else:
            # Execute provisioning and update status
            provisioning_result = await self._provisioning_service.execute_provisioning(
                template, request, selection_result
            )
            if provisioning_result.cancelled:
                # Cancelled while creating: the resources were aborted and the
                # stored cancelled status must stay as it is.
                self.logger.info(
                    "Request %s was cancelled during creation; keeping its cancelled status",
                    request.request_id,
                )
                return
            request = await self._status_service.update_request_from_provisioning(
                request, provisioning_result
            )

            # A cancel may also land after the last checkpoint and before the final
            # persist below, which would overwrite it.
            if await self._provisioning_service.abort_if_cancelled(
                request,
                selection_result,
                provisioning_result.resource_ids,
                template.provider_api,
                provisioning_result.machine_ids,
            ):
                self.logger.info(
                    "Request %s was cancelled during creation; keeping its cancelled status",
                    request.request_id,
                )
                return

            # Sync per-machine tags (e.g. orb:node-name) to cloud resources
            if provisioning_result.success and request.metadata.get("node_names"):
                await self._sync_machine_tags_to_provider(request)

            # Persist final status
            await self._persist_and_publish(request)

        self.logger.info("Machine request created successfully: %s", request.request_id)

    async def _sync_machine_tags_to_provider(self, request: Any) -> None:
        """Push per-machine tags to cloud resources via TAG_INSTANCES operation.

        Batched, fire-and-forget. Only called when machines have per-instance tags.
        """
        try:
            from orb.domain.base.operations import (
                Operation as ProviderOperation,
                OperationType as ProviderOperationType,
            )

            # Check the provider's declared capabilities rather than sniffing
            # the machine_id format (e.g. "i-" is an AWS instance-ID detail
            # that has no business leaking into the application layer).
            capabilities = self._provider_selection_port.get_strategy_capabilities(
                request.provider_name
            )
            if not capabilities or not capabilities.supports_operation(
                ProviderOperationType.TAG_INSTANCES
            ):
                return

            with self.uow_factory.create_unit_of_work() as uow:
                machines = uow.machines.find_by_request_id(str(request.request_id))

            # Build per-instance tag map: {instance_id: {key: value, ...}}
            instance_tags: dict[str, dict[str, str]] = {}
            for m in machines:
                if m.tags and m.tags.tags:
                    instance_tags[str(m.machine_id)] = m.tags.tags

            if not instance_tags:
                return

            operation = ProviderOperation(
                operation_type=ProviderOperationType.TAG_INSTANCES,
                parameters={"instance_tags": instance_tags},
                context={"correlation_id": str(request.request_id)},
            )
            await self._provider_selection_port.execute_operation(request.provider_name, operation)
            self.logger.info(
                "Synced tags to %d instances for request %s",
                len(instance_tags),
                request.request_id,
            )
        except Exception as e:
            self.logger.error(
                "Failed to sync machine tags to provider for request %s: %s",
                request.request_id,
                e,
                exc_info=True,
            )
            # Don't re-raise -- tagging failure should not fail the whole provisioning request
            # But DO log at ERROR level so it's visible in monitoring

    async def _load_template(self, template_id: str) -> Any:
        """Load template using CQRS QueryBus."""
        if not self._query_bus:
            raise ApplicationError("QueryBus is required for template lookup")

        from orb.application.dto.queries import GetTemplateQuery

        template_query = GetTemplateQuery(template_id=template_id)
        template = await self._query_bus.execute(template_query)

        if not template:
            raise EntityNotFoundError("Template", template_id)

        self.logger.debug("Template found: %s (id=%s)", type(template), template.template_id)
        return template

    def _handle_dry_run(self, request: Any) -> Any:
        """Handle dry-run request."""
        self.logger.info(
            "Skipping actual provisioning for request %s (dry-run mode)",
            request.request_id,
        )
        return request.update_status(
            RequestStatus.COMPLETED, "Request created successfully (dry-run)"
        )

    async def _persist_and_publish(self, request: Any) -> None:
        """Persist request and publish events.

        The persist step is not retried — a DB failure here is fatal and will
        propagate to the caller.  Event publishing is retried up to 3 times with
        exponential backoff (0.1 s, 0.2 s, 0.4 s).  If all retries fail the
        error is logged at ERROR level but NOT re-raised because the request was
        already successfully persisted.

        The save is applied on top of a fresh read of the stored row, so a
        status-check stamp, a cancel or any other write made while the provider
        was being called is kept, and the provisioning result is not lost to a
        version conflict.
        """
        _, events = save_provisioning_state(self.uow_factory, request)

        _max_attempts = 3
        _backoff_base = 0.1  # seconds; doubles each retry: 0.1, 0.2, 0.4

        for event in events or []:
            last_exc: Exception | None = None
            for attempt in range(1, _max_attempts + 1):
                try:
                    self.event_publisher.publish(event)  # type: ignore[union-attr]
                    last_exc = None
                    break
                except Exception as exc:
                    last_exc = exc
                    if attempt < _max_attempts:
                        await asyncio.sleep(_backoff_base * (2 ** (attempt - 1)))
            if last_exc is not None:
                self.logger.error(
                    "Failed to publish event after %d attempts for request %s: "
                    "event_type=%s error=%s",
                    _max_attempts,
                    request.request_id,
                    type(event).__name__,
                    last_exc,
                )


@command_handler(CreateReturnRequestCommand)  # type: ignore[arg-type]
class CreateReturnRequestHandler(BaseCommandHandler[CreateReturnRequestCommand, None]):
    """Handler for creating return requests.

    CQRS Compliance: This command handler returns None (void).
    Results are stored in command fields for callers to access.
    """

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        logger: LoggingPort,
        event_publisher: EventPublisherPort,
        error_handler: ErrorHandlingPort,
        query_bus: QueryBusPort,  # Add QueryBus for template lookup
        provider_selection_port: ProviderSelectionPort,  # Use port instead of service
        command_bus: CommandBusPort,
        domain_config: DomainConfigurationService,
        deprovisioning_orchestrator: DeprovisioningOrchestrator,
    ) -> None:
        super().__init__(logger, event_publisher, error_handler)
        self.uow_factory = uow_factory
        self._command_bus = command_bus
        self._domain_config = domain_config
        self._query_bus = query_bus
        self._provider_selection_port = provider_selection_port

        # Initialize SRP-compliant services
        from orb.application.services.machine_grouping_service import MachineGroupingService

        self._machine_grouping_service = MachineGroupingService(uow_factory, logger)
        self._deprovisioning_orchestrator = deprovisioning_orchestrator

    async def validate_command(self, command: CreateReturnRequestCommand):
        """Validate create return request command."""
        await super().validate_command(command)
        if not command.machine_ids:
            raise RequestValidationError("machine_ids is required and cannot be empty")

        # For single machine operations, maintain strict validation (existing behavior)
        is_single_machine = len(command.machine_ids) == 1

        if is_single_machine:
            # Strict validation for single machine (preserve existing behavior)
            with self.uow_factory.create_unit_of_work() as uow:
                machine_id = command.machine_ids[0]
                machine = uow.machines.get_by_id(machine_id)
                if not machine:
                    raise EntityNotFoundError("Machine", machine_id)

                if machine.return_request_id:
                    if not command.force_return:
                        raise RequestValidationError(
                            f"Machine {machine_id} already has pending return request: {machine.return_request_id}"
                        )
                    # force_return=True — fall through, cancel handled in execute_command
        # For multiple machines, we'll do filtering in execute_command

    async def execute_command(self, command: CreateReturnRequestCommand) -> None:
        """Handle return request creation command.

        CQRS Compliance: Returns None. Results are stored in command fields:
        - command.created_request_ids: List of created request IDs
        - command.processed_machines: List of successfully processed machine IDs
        - command.skipped_machines: List of skipped machines with reasons
        """
        self.logger.info("Creating return request for machines: %s", command.machine_ids)

        try:
            prefix = self._domain_config.get_return_request_prefix()
            force_return = command.force_return or False
            is_single_machine = len(command.machine_ids) == 1

            # For single-machine requests validation already ran in validate_command.
            # For multi-machine we need to filter invalid machines first (one UoW).
            if is_single_machine:
                valid_machines = command.machine_ids
                skipped_machines: list[dict[str, Any]] = []
            else:
                valid_machines, skipped_machines = self._filter_machines(
                    command.machine_ids, force_return=force_return
                )

            if not valid_machines:
                command.created_request_ids = []
                command.processed_machines = []
                command.skipped_machines = skipped_machines
                return

            # Group machines by provider using service
            provider_groups = self._machine_grouping_service.group_by_provider(valid_machines)

            created_requests: list[str] = []
            pending_deprovision: list[tuple[list[str], Any, str]] = []

            for (
                provider_type,
                provider_name,
                provider_api,
            ), machine_ids in provider_groups.items():
                return_request_id = str(RequestId.generate(RequestType.RETURN, prefix=prefix))
                request = Request.create_return_request(
                    machine_ids=machine_ids,
                    provider_type=provider_type,
                    provider_name=provider_name,
                    provider_api=provider_api,
                    metadata=command.metadata or {},
                    request_id=return_request_id,
                )

                # Cancel stale requests, validate machines, and persist the new
                # return request all inside a single UoW to close the race window.
                self._cancel_validate_and_persist(
                    machine_ids=machine_ids,
                    request=request,
                    force_return=force_return,
                )
                created_requests.append(str(request.request_id))
                pending_deprovision.append((machine_ids, request, provider_name))

                self.logger.info(
                    "Return request created for provider %s: %s (%d machines)",
                    provider_name,
                    request.request_id,
                    len(machine_ids),
                )

            # Populate command fields BEFORE spawning background tasks so the
            # caller always has the request IDs immediately after execute_command returns.
            command.created_request_ids = created_requests
            command.processed_machines = valid_machines
            command.skipped_machines = skipped_machines

            # Synchronous deprovisioning: await provider termination before
            # returning. Integration tests + the CLI rely on the handler
            # reaching a terminal status by the time it returns; UI-side
            # responsiveness is addressed at the API layer (the HTTP
            # caller can return early via a 202 + background task at the
            # router level, not here in the command handler).
            for machine_ids, request, provider_name in pending_deprovision:
                try:
                    await self._execute_deprovisioning_for_request(
                        machine_ids, request, provider_name
                    )
                except Exception as deprov_err:
                    self.logger.error(
                        "Deprovisioning failed for request %s: %s",
                        request.request_id,
                        deprov_err,
                        exc_info=True,
                    )
                    # The failure could not be recorded on the request, which may
                    # still read IN_PROGRESS; tell the caller explicitly.
                    command.unrecorded_failure_request_ids = [
                        *command.unrecorded_failure_request_ids,
                        str(request.request_id),
                    ]

        except Exception as e:
            self.logger.error(
                "Failed to create return request for %d machines: %s",
                len(command.machine_ids),
                e,
                exc_info=True,
                extra={
                    "machine_count": len(command.machine_ids),
                    "error_type": type(e).__name__,
                },
            )
            raise

    def _filter_machines(
        self, machine_ids: list[str], force_return: bool = False
    ) -> tuple[list[str], list[dict[str, Any]]]:
        """Filter machines for a multi-machine return request (single UoW).

        Returns (valid_machine_ids, skipped_machines).
        """
        valid_machine_ids: list[str] = []
        skipped_machines: list[dict[str, Any]] = []

        with self.uow_factory.create_unit_of_work() as uow:
            for machine_id in machine_ids:
                machine = uow.machines.get_by_id(machine_id)
                if not machine:
                    skipped_machines.append(
                        {"machine_id": machine_id, "reason": "Machine not found"}
                    )
                    continue

                if machine.return_request_id and not force_return:
                    skipped_machines.append(
                        {
                            "machine_id": machine_id,
                            "reason": f"Machine already has pending return request: {machine.return_request_id}",
                        }
                    )
                    continue

                valid_machine_ids.append(machine_id)

        return valid_machine_ids, skipped_machines

    def _cancel_validate_and_persist(
        self, machine_ids: list[str], request: Any, force_return: bool
    ) -> None:
        """Cancel stale return requests, validate machine state, and persist the
        new return request — all within a single UoW transaction to eliminate the
        race window between these three previously separate transactions.
        """
        with self.uow_factory.create_unit_of_work() as uow:

            def release_stuck_return(machine_id: str) -> None:
                machine = uow.machines.get_by_id(machine_id)
                if not machine:
                    return

                # Cancel any stuck return request if force_return is set
                if machine.return_request_id and force_return:
                    stuck_request = uow.requests.get_by_id(
                        RequestId(value=machine.return_request_id)
                    )
                    if stuck_request:
                        try:
                            cancelled = stuck_request.cancel("Superseded by new return request")
                            uow.requests.save(cancelled)
                            self.logger.info(
                                "Cancelled stuck return request %s for machine %s",
                                machine.return_request_id,
                                machine_id,
                            )
                        except Exception as e:
                            self.logger.warning(
                                "Could not cancel stuck return request %s: %s",
                                machine.return_request_id,
                                e,
                            )
                    # Clear return_request_id so the new request can claim the machine
                    machine = machine.model_copy(update={"return_request_id": None})
                    uow.machines.save(machine)

            def claim_machine(machine_id: str) -> None:
                machine = uow.machines.get_by_id(machine_id)
                if machine:
                    uow.machines.save(
                        machine.model_copy(update={"return_request_id": str(request.request_id)})
                    )

            for machine_id in machine_ids:
                retry_on_concurrency(lambda machine_id=machine_id: release_stuck_return(machine_id))

            # Persist the new return request. The id is new, so a retry would
            # collide with its own first write: this save is not retried.
            events = uow.requests.save(request)

            # CRITICAL: Update machine records with the new return_request_id
            for machine_id in machine_ids:
                retry_on_concurrency(lambda machine_id=machine_id: claim_machine(machine_id))

        # Publish only after the unit of work has committed.
        for event in events or []:
            self.event_publisher.publish(event)  # type: ignore[union-attr]

    async def _update_request_to_in_progress(self, request: Any) -> None:
        """Update return request status to in_progress."""
        try:
            from orb.application.dto.commands import UpdateRequestStatusCommand

            update_command = UpdateRequestStatusCommand(
                request_id=str(request.request_id),
                status=RequestStatus.IN_PROGRESS,
                message="Return request processing started",
            )
            await self._command_bus.execute(update_command)
            self.logger.info("Updated request %s status to in_progress", request.request_id)
        except Exception as update_error:
            self.logger.error(
                "Failed to update request status to in_progress: %s",
                update_error,
                exc_info=True,
            )

    async def _execute_deprovisioning_for_request(
        self, machine_ids: list[str], request: Any, provider_name: str
    ) -> None:
        """Execute deprovisioning and update request status."""
        try:
            # Transition to IN_PROGRESS before executing deprovisioning so that
            # subsequent status updates (COMPLETED or FAILED) are valid transitions.
            await self._update_request_to_in_progress(request)

            # Group machines by resource context; collect any skipped machine IDs
            resource_groups, skipped_ids = self._machine_grouping_service.group_by_resource(
                machine_ids
            )

            # Execute deprovisioning using orchestrator
            provisioning_result = await self._deprovisioning_orchestrator.execute_deprovisioning(
                resource_groups, request
            )

            self.logger.info(f"Deprovisioning results for {provider_name}: {provisioning_result}")

            # Update request status based on result
            successful_ids = list(provisioning_result.get("successful_instance_ids") or [])
            if provisioning_result.get("success", False):
                self._update_machines_to_pending(machine_ids)
                if skipped_ids:
                    from orb.application.dto.commands import UpdateRequestStatusCommand

                    skipped_str = ", ".join(skipped_ids)
                    update_command = UpdateRequestStatusCommand(
                        request_id=str(request.request_id),
                        status=RequestStatus.PARTIAL,
                        message=(
                            f"Return request partially completed: termination initiated, "
                            f"but {len(skipped_ids)} machine(s) were skipped "
                            f"(missing provider context): {_format_id_list(skipped_ids)}"
                        ),
                    )
                    await self._command_bus.execute(update_command)
                    self.logger.warning(
                        "Request %s marked PARTIAL: %d machine(s) skipped: %s",
                        request.request_id,
                        len(skipped_ids),
                        skipped_str,
                    )
                else:
                    await self._update_request_to_terminating(request)
                    self.logger.info("Termination accepted for request %s", request.request_id)
            elif provisioning_result.get("partial", False):
                from orb.application.dto.commands import UpdateRequestStatusCommand

                failed_ids = list(provisioning_result.get("failed_instance_ids") or [])
                if successful_ids:
                    self._update_machines_to_pending(successful_ids)

                unterminated_ids = list(dict.fromkeys([*failed_ids, *skipped_ids]))
                if unterminated_ids:
                    self._clear_return_request_id(unterminated_ids, str(request.request_id))

                errors = provisioning_result.get("errors") or []
                succeeded_str = ", ".join(successful_ids) if successful_ids else "none"
                message = (
                    f"Return request partially completed: "
                    f"{len(successful_ids)} terminated "
                    f"[{_format_id_list(successful_ids) if successful_ids else 'none'}]"
                )
                if failed_ids:
                    failed_str = ", ".join(failed_ids)
                    message += f", {len(failed_ids)} failed [{_format_id_list(failed_ids)}]"
                else:
                    failed_str = "none"
                    message += ", termination errors occurred (no failed instance IDs reported)"
                if skipped_ids:
                    message += f", {len(skipped_ids)} skipped [{_format_id_list(skipped_ids)}]"

                update_command = UpdateRequestStatusCommand(
                    request_id=str(request.request_id),
                    status=RequestStatus.PARTIAL,
                    message=message,
                )
                await self._command_bus.execute(update_command)
                self.logger.warning(
                    "Request %s marked PARTIAL: terminated=%s, failed=%s, errors=%s",
                    request.request_id,
                    succeeded_str,
                    failed_str,
                    errors,
                )
            else:
                self.logger.error(
                    "Deprovisioning failed for request %s: %s",
                    request.request_id,
                    provisioning_result.get("errors") or provisioning_result.get("error_message"),
                )
                failed_ids = list(provisioning_result.get("failed_instance_ids") or [])
                self._release_machines_after_failure(failed_ids or machine_ids, request)
                await self._update_request_to_failed(request, failed_ids or machine_ids)

        except Exception as e:
            self.logger.error(
                "Deprovisioning failed for provider %s request %s: %s",
                provider_name,
                request.request_id,
                e,
                exc_info=True,
            )
            self._release_machines_after_failure(machine_ids, request)
            await self._update_request_to_failed(request, machine_ids)

    def _release_machines_after_failure(self, machine_ids: list[str], request: Any) -> None:
        """Release machines held by a return request that failed, so a retry is accepted.

        A failed request is terminal, so nothing else would clear the
        ``return_request_id`` that blocks a follow-up return without
        ``force_return``. Only machines still owned by this request are released.
        """
        try:
            self._clear_return_request_id(machine_ids, str(request.request_id))
        except Exception as release_error:
            self.logger.error(
                "Failed to release machines held by failed return request %s: %s",
                request.request_id,
                release_error,
                exc_info=True,
            )

    def _update_machines_to_pending(self, machine_ids: list[str]) -> None:
        """Update machine statuses to shutting-down (termination in progress).

        Machines already in a terminal state keep it.
        """
        from orb.domain.machine.machine_status import MachineStatus

        with self.uow_factory.create_unit_of_work() as uow:

            def mark_shutting_down(machine_id: str) -> None:
                machine = uow.machines.get_by_id(machine_id)
                if machine and not machine.status.is_terminal:
                    uow.machines.save(
                        machine.update_status(
                            MachineStatus.SHUTTING_DOWN, "Termination in progress"
                        )
                    )

            for machine_id in machine_ids:
                retry_on_concurrency(lambda machine_id=machine_id: mark_shutting_down(machine_id))

    def _clear_return_request_id(
        self, machine_ids: list[str], request_id: str | None = None
    ) -> None:
        """Clear return_request_id on machines whose termination did not succeed.

        RequestStatus.PARTIAL is terminal, so any machines that failed to
        terminate (or were skipped) must have their return_request_id cleared
        so a subsequent retry return request is accepted without force_return.
        """
        with self.uow_factory.create_unit_of_work() as uow:

            def clear(machine_id: str) -> None:
                machine = uow.machines.get_by_id(machine_id)
                if machine and (
                    request_id is None
                    or getattr(machine, "return_request_id", None) in (None, request_id)
                ):
                    uow.machines.save(machine.model_copy(update={"return_request_id": None}))

            for machine_id in machine_ids:
                retry_on_concurrency(lambda machine_id=machine_id: clear(machine_id))

    async def _update_request_status(
        self, request: Request, status: RequestStatus, message: str
    ) -> None:
        """Update request status via the command bus with a UoW fallback for FAILED.

        On command-bus failure the error is logged.  For FAILED status a direct
        UoW write is attempted so the request always reaches a terminal state and
        callers do not poll forever.  For all other statuses the caller decides
        how to handle the failure (e.g. _update_request_to_terminating re-raises
        so the deprovisioning loop can apply its own fallback).
        """
        from orb.application.dto.commands import UpdateRequestStatusCommand

        update_command = UpdateRequestStatusCommand(
            request_id=str(request.request_id),
            status=status,
            message=message,
        )
        try:
            await self._command_bus.execute(update_command)
            self.logger.info("Updated request %s status to %s", request.request_id, status)
        except Exception as update_error:
            self.logger.error(
                "Failed to update request %s status to %s: %s",
                request.request_id,
                status,
                update_error,
                exc_info=True,
            )
            if status == RequestStatus.FAILED:
                # Force-write terminal status directly to prevent permanent stuck state
                try:
                    with self.uow_factory.create_unit_of_work() as uow:

                        def force_failed() -> None:
                            stuck_request = uow.requests.get_by_id(request.request_id)
                            if stuck_request:
                                uow.requests.save(
                                    stuck_request.update_status(
                                        RequestStatus.FAILED,
                                        "System error: failed to update status after double failure",
                                        force=True,
                                    )
                                )

                        retry_on_concurrency(force_failed)
                except Exception as final_error:
                    self.logger.error(
                        "Failed to mark return request %s as failed after double failure; "
                        "it may still read IN_PROGRESS. Manual intervention required: %s",
                        request.request_id,
                        final_error,
                        extra={
                            "event": "return.status_update_failed",
                            "request_id": str(request.request_id),
                            "reason": str(final_error),
                        },
                    )
                    raise ApplicationError(
                        f"Return request {request.request_id} failed and its failed status "
                        f"could not be recorded: {final_error}"
                    ) from final_error
            else:
                raise

    async def _update_request_to_failed(
        self, request: Any, failed_ids: list[str] | None = None
    ) -> None:
        """Update request status to failed.

        The stored message carries only a count and a bounded list of machine
        IDs. Provider error text is never persisted on the request; callers log
        it instead.
        """
        unique_ids = list(dict.fromkeys(failed_ids or []))
        if unique_ids:
            message = (
                f"Return request failed: {len(unique_ids)} machine(s) could not be "
                f"terminated [{_format_id_list(unique_ids)}]"
            )
        else:
            message = "Return request failed: deprovisioning error"
        await self._update_request_status(request, RequestStatus.FAILED, message)

    async def _update_request_to_terminating(self, request: Any) -> None:
        """Set return request to IN_PROGRESS after termination is accepted by provider.

        Termination is asynchronous — the provider accepted the request but instances
        are still ``shutting-down``.  Using IN_PROGRESS here lets the background sync
        poll AWS and transition to COMPLETED only when all instances reach ``terminated``.
        """
        await self._update_request_status(
            request,
            RequestStatus.IN_PROGRESS,
            "Termination accepted: waiting for instances to reach terminated state",
        )

    async def _update_request_to_completed(self, request: Any) -> None:
        """Update return request status to completed and persist."""
        try:
            await self._update_request_status(
                request,
                RequestStatus.COMPLETED,
                "Return request completed: termination initiated",
            )
        except Exception as update_error:
            # Ensure the request reaches a terminal status so callers don't poll forever
            self.logger.error(
                "Failed to mark request %s completed: %s",
                request.request_id,
                update_error,
            )
            await self._update_request_to_failed(request)
