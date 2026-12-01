"""AWS Instance Operation Service - Handles instance creation and termination."""

import asyncio
import re
from typing import TYPE_CHECKING, Any, Optional

from orb.domain.base.ports import LoggingPort
from orb.providers.aws.infrastructure.adapters.machine_adapter import AWSMachineAdapter
from orb.providers.aws.infrastructure.handlers.shared.delete_outcome import emit_alert, region_of
from orb.providers.aws.resilience.call_executor import AWSCallExecutor
from orb.providers.aws.utilities.partial_terminate import (
    PARTIAL_ERROR_CODE,
    PartialTerminateError,
)
from orb.providers.aws.utilities.terminate_instances import (
    recently_launched_ids,
    terminate_skipping_missing,
    wait_until_visible,
)
from orb.providers.base.strategy import ProviderOperation, ProviderResult

if TYPE_CHECKING:
    from orb.providers.aws.infrastructure.adapters.aws_provisioning_adapter import (
        AWSProvisioningAdapter,
    )
    from orb.providers.aws.infrastructure.aws_client import AWSClient


class AWSInstanceOperationService:
    """Service for AWS instance creation and termination operations."""

    def __init__(
        self,
        aws_client: "AWSClient",
        logger: LoggingPort,
        provisioning_adapter: "AWSProvisioningAdapter",
        machine_adapter: AWSMachineAdapter,
        provider_name: Optional[str] = None,
        provider_type: str = "aws",
    ):
        self._aws_client = aws_client
        self._logger = logger
        self._provisioning_adapter = provisioning_adapter
        self._machine_adapter = machine_adapter
        self._provider_name = provider_name
        self._provider_type = provider_type
        self._executor = AWSCallExecutor.for_client(aws_client, "instance_operation", logger)

    def _call(
        self,
        func,
        operation_name: str,
        operation_type: str = "standard",
        **kwargs,
    ):
        """Run one EC2 call through the shared retry framework.

        The original ``ClientError`` is preserved so the callers below keep
        interpreting AWS error codes and the error text they report.
        """
        return self._executor.execute(
            func,
            operation_type=operation_type,
            operation_name=operation_name,
            preserve_client_error=True,
            log_response=False,
            **kwargs,
        )

    async def create_instances(
        self, operation: ProviderOperation, handlers: dict
    ) -> ProviderResult:
        """Handle instance creation operation."""
        try:
            template_config = operation.parameters.get("template_config", {})
            count = operation.parameters.get("count", 1)

            if not template_config:
                return ProviderResult.error_result(
                    "Template configuration is required for instance creation",
                    "MISSING_TEMPLATE_CONFIG",
                )

            provider_api = template_config.get("provider_api", "RunInstances")
            handler = handlers.get(provider_api) or handlers.get("RunInstances")

            if not handler:
                return ProviderResult.error_result(
                    f"No handler available for provider_api: {provider_api}",
                    "HANDLER_NOT_FOUND",
                )

            # Convert template_config to AWSTemplate
            from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate

            metadata = template_config.get("metadata", {})
            enhanced_config = template_config.copy()

            # Extract metadata fields
            for field in [
                "root_device_volume_size",
                "volume_type",
                "iops",
                "fleet_role",
                "fleet_type",
                "machine_role",
                "key_name",
                "user_data",
            ]:
                if not enhanced_config.get(field) and metadata.get(field):
                    enhanced_config[field] = metadata.get(field)

            try:
                aws_template = AWSTemplate.model_validate(enhanced_config)
            except Exception as e:
                self._logger.error("Failed to create AWSTemplate: %s", e)
                return ProviderResult.error_result(
                    f"Invalid template configuration: {e}", "INVALID_TEMPLATE"
                )

            # Ensure machine_types is populated — use machine_type as fallback
            if not aws_template.machine_types and aws_template.machine_type:
                aws_template = aws_template.model_copy(
                    update={"machine_types": {aws_template.machine_type: 1}}
                )

            # Create request object
            from orb.domain.request.aggregate import Request
            from orb.domain.request.value_objects import RequestType

            request = Request.create_new_request(
                request_type=RequestType.ACQUIRE,
                template_id=aws_template.template_id,
                machine_count=count,
                provider_type=self._provider_type,
                provider_name=self._provider_name,
                metadata=operation.parameters.get("request_metadata", {}),
                request_id=operation.parameters.get("request_id"),  # type: ignore[arg-type]
            )
            request.provider_api = provider_api

            # Provision via adapter (includes SSM image resolution) — raises on failure
            adapter_result = await self._provisioning_adapter.provision_resources(
                request, aws_template
            )
            # Flatten adapter provider_data directly into metadata — no nested
            # {method, provider_data: {...}} envelope.  Consumers read from a
            # flat dict; the "method" key is recorded for telemetry only.
            adapter_pd: dict = adapter_result.get("provider_data") or {}
            flat_metadata: dict = {"method": "provisioning_adapter", **adapter_pd}
            return ProviderResult.success_result(
                {
                    "resource_ids": adapter_result.get("resource_ids", []),
                    "instances": adapter_result.get("instances", []),
                    "provider_api": provider_api,
                    "count": count,
                    "template_id": aws_template.template_id,
                },
                flat_metadata,
            )

        except Exception as e:
            self._logger.error("Failed to create instances: %s", e, exc_info=True)
            return ProviderResult.error_result(str(e), "CREATE_INSTANCES_ERROR")

    # Tag (or filter) that ties an instance to the resource that launched it, per provider API.
    _MEMBER_FILTERS = {
        "EC2Fleet": "tag:aws:ec2:fleet-id",
        "SpotFleet": "tag:aws:ec2spot:fleet-request-id",
        "ASG": "tag:aws:autoscaling:groupName",
        "RunInstances": "reservation-id",
    }
    # Instances that still exist or are on their way out; terminated ones that
    # share the tag are history and must not be returned again.
    _LIVE_INSTANCE_STATES = ["pending", "running", "stopping", "stopped", "shutting-down"]

    async def cancel_provisioning(self, operation: ProviderOperation) -> ProviderResult:
        """Abort in-flight provisioning of a request's resources.

        Each resource (fleet, Spot Fleet request, Auto Scaling group, reservation)
        is aborted, then the instances still attached to it are listed read-only
        so the caller can return them. Aborting is idempotent: a resource that is
        already gone reports ``already_gone``. A failed abort, or a failed member
        listing after a successful abort, returns an error result carrying the
        per-resource outcomes; nothing is reported as cancelled in that case.
        """
        params = operation.parameters
        provider_api = params.get("provider_api")
        resource_ids = [str(r) for r in params.get("resource_ids") or []]
        instance_ids = [str(i) for i in params.get("instance_ids") or []]
        request_id = str(params.get("request_id") or "")
        if not provider_api or not resource_ids:
            return ProviderResult.error_result(
                "provider_api and resource_ids are required to cancel provisioning",
                "MISSING_CANCEL_PARAMETERS",
            )

        try:
            outcomes = await asyncio.to_thread(
                self._provisioning_adapter.cancel_resources,
                provider_api,
                resource_ids,
                request_id,
                instance_ids,
            )
        except Exception as e:
            return ProviderResult.error_result(
                f"Failed to cancel provisioning: {e}", "CANCEL_PROVISIONING_ERROR"
            )

        failed = [o for o in outcomes if o["outcome"] == "failed"]
        data: dict[str, Any] = {"resources": outcomes}
        if failed:
            details = "; ".join(f"{o['resource_id']}: {o['message']}" for o in failed)
            return ProviderResult.error_result(
                f"Failed to abort {len(failed)} of {len(outcomes)} resource(s): {details}",
                "CANCEL_PROVISIONING_FAILED",
            ).model_copy(update={"data": data})

        for outcome in outcomes:
            if outcome["outcome"] == "aborted":
                emit_alert(
                    self._logger,
                    "aws.cancel_aborted",
                    f"Aborted {provider_api} {outcome['resource_id']}",
                    resource_type=provider_api,
                    resource_id=outcome["resource_id"],
                    request_id=request_id,
                    region=region_of(self._aws_client),
                    level="info",
                )

        try:
            for outcome in outcomes:
                outcome["members"] = await asyncio.to_thread(
                    self._list_live_members, provider_api, outcome["resource_id"]
                )
        except Exception as e:
            return ProviderResult.error_result(
                f"Aborted the resources but could not list their instances: {e}",
                "CANCEL_PROVISIONING_LISTING_FAILED",
            ).model_copy(update={"data": data})

        return ProviderResult.success_result(data, {"operation": "cancel_provisioning"})

    def _list_live_members(self, provider_api: str, resource_id: str) -> list[str]:
        """Return the live instances launched by a resource, using read-only describes.

        The listing is by tag (or reservation id), so it also finds instances the
        resource launched after the request was last synced. A describe that lags
        behind a very recent launch is covered by the return flow terminating
        idempotently on a retry.
        """
        filter_name = self._MEMBER_FILTERS.get(provider_api)
        if filter_name is None:
            return []
        filters = [
            {"Name": filter_name, "Values": [resource_id]},
            {"Name": "instance-state-name", "Values": self._LIVE_INSTANCE_STATES},
        ]
        instance_ids: list[str] = []
        next_token: Optional[str] = None
        while True:
            kwargs: dict[str, Any] = {"Filters": filters}
            if next_token:
                kwargs["NextToken"] = next_token
            response = self._call(
                self._aws_client.ec2_client.describe_instances,
                "describe_instances",
                operation_type="read_only",
                **kwargs,
            )
            for reservation in response.get("Reservations", []):
                for instance in reservation.get("Instances", []):
                    if instance.get("InstanceId"):
                        instance_ids.append(instance["InstanceId"])
            next_token = response.get("NextToken")
            if not isinstance(next_token, str) or not next_token:
                return instance_ids

    def terminate_instances(self, operation: ProviderOperation) -> ProviderResult:
        """Handle instance termination operation."""
        try:
            instance_ids = operation.parameters.get("instance_ids", [])
            resource_mapping = operation.parameters.get("resource_mapping", {})

            if not instance_ids:
                return ProviderResult.error_result(
                    "Instance IDs are required for termination", "MISSING_INSTANCE_IDS"
                )

            coordinates = operation.parameters.get("machine_coordinates") or {}
            young = recently_launched_ids(coordinates)
            if young:
                wait_until_visible(self._aws_client.ec2_client, young)

            # Try provisioning adapter first
            if self._provisioning_adapter:
                try:
                    self._provisioning_adapter.release_resources(
                        machine_ids=instance_ids,
                        template_id=operation.parameters.get("template_id", "termination-template"),
                        provider_api=operation.parameters.get("provider_api", "RunInstances"),
                        context={},
                        resource_mapping=resource_mapping,
                        request_id=operation.parameters.get("request_id", ""),
                    )
                    return ProviderResult.success_result(
                        {
                            "success": True,
                            "terminated_count": len(dict.fromkeys(instance_ids)),
                        },
                        {"method": "provisioning_adapter"},
                    )
                except PartialTerminateError as partial:
                    # Never fall back to a second direct terminate: the adapter already
                    # named the instances it did and did not stop.
                    done = len(partial.successful_ids)
                    return ProviderResult.error_result(
                        f"EC2 terminated {done} of {done + len(partial.failed_ids)} requested "
                        f"instances; not terminated: {', '.join(partial.failed_ids)}",
                        PARTIAL_ERROR_CODE,
                        {
                            "method": "provisioning_adapter",
                            "provider_data": {
                                "successful_instance_ids": partial.successful_ids,
                                "failed_instance_ids": partial.failed_ids,
                            },
                        },
                    )
                except Exception as e:
                    provider_api = operation.parameters.get("provider_api", "RunInstances")
                    # Fleet-based resources must not silently fall through — their
                    # termination requires fleet-aware logic in the provisioning adapter.
                    # Only RunInstances can safely fall back to direct EC2 termination.
                    if provider_api not in ("RunInstances",):
                        self._logger.error(
                            "Provisioning adapter failed for fleet resource (%s), not falling back: %s",
                            provider_api,
                            e,
                        )
                        return ProviderResult.error_result(
                            f"Failed to terminate {provider_api} resource: {e}",
                            "TERMINATE_FLEET_ERROR",
                        )
                    self._logger.warning(
                        "Provisioning adapter failed for RunInstances, using direct termination: %s",
                        e,
                    )

            # Fallback to direct termination
            outcome = terminate_skipping_missing(
                lambda ids: self._call(
                    self._aws_client.ec2_client.terminate_instances,
                    "terminate_instances",
                    InstanceIds=ids,
                ),
                instance_ids,
            )
            # Only ids EC2 echoed back (or reported as already gone) count as terminated.
            accepted = {i.get("InstanceId") for i in outcome["TerminatingInstances"]} | set(
                outcome["already_terminated"]
            )
            requested = list(dict.fromkeys(instance_ids))
            terminated = [i for i in requested if i in accepted]
            failed = [i for i in requested if i not in accepted]

            if failed:
                return ProviderResult.error_result(
                    f"EC2 terminated {len(terminated)} of {len(requested)} requested "
                    f"instances; not terminated: {', '.join(failed)}",
                    "TERMINATE_INSTANCES_PARTIAL",
                    {
                        "method": "direct_client",
                        "provider_data": {
                            "successful_instance_ids": terminated,
                            "failed_instance_ids": failed,
                        },
                    },
                )

            return ProviderResult.success_result(
                {"success": True, "terminated_count": len(terminated)},
                {"method": "direct_client"},
            )

        except Exception as e:
            return ProviderResult.error_result(
                f"Failed to terminate instances: {e}", "TERMINATE_INSTANCES_ERROR"
            )

    def get_instance_status(self, operation: ProviderOperation) -> ProviderResult:
        """Handle instance status query operation."""
        try:
            instance_ids = operation.parameters.get("instance_ids", [])

            if not instance_ids:
                return ProviderResult.error_result(
                    "Instance IDs are required for status query", "MISSING_INSTANCE_IDS"
                )

            provider_api = operation.parameters.get("provider_api", "RunInstances")
            reservations = self._describe_existing_reservations(instance_ids)

            instances = []
            for reservation in reservations:
                for aws_instance in reservation["Instances"]:
                    instances.append(
                        self._machine_adapter.create_machine_from_aws_instance(
                            aws_instance,
                            request_id="",
                            provider_api=provider_api,
                            resource_id="",
                        )
                    )

            return ProviderResult.success_result(
                {"instances": instances, "queried_count": len(instance_ids)},
                {"operation": "get_instance_status"},
            )

        except Exception as e:
            return ProviderResult.error_result(
                f"Failed to get instance status: {e}", "GET_INSTANCE_STATUS_ERROR"
            )

    # Instance IDs per Filters-based describe call; EC2 accepts far more, this keeps
    # each request small.
    _STATUS_FILTER_BATCH_SIZE = 25
    _INSTANCE_ID_IN_MESSAGE = re.compile(r"\bi-[0-9A-Za-z]+")

    def _describe_existing_reservations(self, instance_ids: list[str]) -> list[dict]:
        """Describe the instances EC2 still knows about, skipping purged IDs.

        EC2 answers a describe call that names an instance it has already
        purged with ``InvalidInstanceID.NotFound`` and reports nothing for the
        other IDs in the call. Such an ID is absent, not an error. The error
        message lists the unknown IDs, so they are dropped and the call retried
        once; if that does not settle it, the IDs are described through an
        ``instance-id`` filter, which never raises NotFound. The number of calls
        stays bounded regardless of how many IDs are purged.

        An ID that EC2 does not know may also belong to another region or
        account, or be an instance launched moments ago; callers treat an
        absent ID on a return request as terminated, which is correct once the
        terminate call has been accepted.
        """
        from botocore.exceptions import ClientError

        ec2 = self._aws_client.ec2_client

        def is_not_found(exc: ClientError) -> bool:
            return exc.response.get("Error", {}).get("Code") == "InvalidInstanceID.NotFound"

        def describe(**kwargs):
            return self._call(
                ec2.describe_instances,
                "describe_instances",
                operation_type="read_only",
                **kwargs,
            )

        try:
            return list(describe(InstanceIds=instance_ids)["Reservations"])
        except ClientError as exc:
            if not is_not_found(exc):
                raise
            message = exc.response.get("Error", {}).get("Message", "")

        missing = set(self._INSTANCE_ID_IN_MESSAGE.findall(message)) & set(instance_ids)
        remaining = [iid for iid in instance_ids if iid not in missing]
        if missing:
            if not remaining:
                return []
            try:
                return list(describe(InstanceIds=remaining)["Reservations"])
            except ClientError as exc:
                if not is_not_found(exc):
                    raise

        reservations: list[dict] = []
        size = self._STATUS_FILTER_BATCH_SIZE
        for start in range(0, len(instance_ids), size):
            batch = instance_ids[start : start + size]
            response = self._call(
                ec2.describe_instances,
                "describe_instances",
                operation_type="read_only",
                Filters=[{"Name": "instance-id", "Values": batch}],
            )
            reservations.extend(response["Reservations"])
        return reservations

    def start_instances(self, operation: ProviderOperation) -> ProviderResult:
        """Handle instance start operation."""
        try:
            instance_ids = operation.parameters.get("instance_ids", [])
            if not instance_ids:
                return ProviderResult.error_result(
                    "Instance IDs are required for start operation", "MISSING_INSTANCE_IDS"
                )
            response = self._call(
                self._aws_client.ec2_client.start_instances,
                "start_instances",
                InstanceIds=instance_ids,
            )
            results = {}
            for instance in response.get("StartingInstances", []):
                instance_id = instance["InstanceId"]
                current_state = instance["CurrentState"]["Name"]
                results[instance_id] = current_state in ["pending", "running"]
            return ProviderResult.success_result(
                {"results": results},
                {"operation": "start_instances"},
            )
        except Exception as e:
            return ProviderResult.error_result(
                f"Failed to start instances: {e}", "START_INSTANCES_ERROR"
            )

    def stop_instances(self, operation: ProviderOperation) -> ProviderResult:
        """Handle instance stop operation."""
        try:
            instance_ids = operation.parameters.get("instance_ids", [])
            if not instance_ids:
                return ProviderResult.error_result(
                    "Instance IDs are required for stop operation", "MISSING_INSTANCE_IDS"
                )
            response = self._call(
                self._aws_client.ec2_client.stop_instances,
                "stop_instances",
                InstanceIds=instance_ids,
            )
            results = {}
            for instance in response.get("StoppingInstances", []):
                instance_id = instance["InstanceId"]
                current_state = instance["CurrentState"]["Name"]
                results[instance_id] = current_state in ["stopping", "stopped"]
            return ProviderResult.success_result(
                {"results": results},
                {"operation": "stop_instances"},
            )
        except Exception as e:
            return ProviderResult.error_result(
                f"Failed to stop instances: {e}", "STOP_INSTANCES_ERROR"
            )

    def cleanup_machine_resources(self, operation: ProviderOperation) -> ProviderResult:
        """Tear down provider-side resources (volumes, ENIs) for a single machine.

        The machine domain entity is supplied via ``operation.parameters["machine"]``.
        Delegates the actual AWS teardown to the machine adapter.
        """
        machine = operation.parameters.get("machine")
        if machine is None:
            return ProviderResult.error_result(
                "A machine is required for resource cleanup", "MISSING_MACHINE"
            )
        try:
            results = self._machine_adapter.cleanup_machine_resources(machine)
            # The adapter reports per-resource teardown failures inside the
            # returned dict (e.g. results["volumes"]["failed"]) rather than
            # raising. A partial teardown leaves orphaned volumes/ENIs behind,
            # so surface it as an error result — otherwise the caller would
            # treat success=True and terminalise the machine, leaking those
            # resources.
            failed_resources = self._collect_failed_resources(results)
            if failed_resources:
                return ProviderResult.error_result(
                    "Provider cleanup left resources behind: " + ", ".join(failed_resources),
                    "CLEANUP_MACHINE_RESOURCES_PARTIAL_FAILURE",
                    {"operation": "cleanup_machine_resources", "results": results},
                )
            return ProviderResult.success_result(
                results, {"operation": "cleanup_machine_resources"}
            )
        except Exception as e:
            return ProviderResult.error_result(
                f"Failed to clean up machine resources: {e}", "CLEANUP_MACHINE_RESOURCES_ERROR"
            )

    @staticmethod
    def _collect_failed_resources(results: object) -> list[str]:
        """Return names of resource categories with a non-empty ``failed`` list.

        The machine adapter reports teardown outcomes as a mapping of resource
        category to ``{"success": [...], "failed": [...]}``. Any non-empty
        ``failed`` list means a resource was not deleted.
        """
        failed: list[str] = []
        if not isinstance(results, dict):
            return failed
        for category, outcome in results.items():
            if isinstance(outcome, dict) and outcome.get("failed"):
                failed.append(str(category))
        return failed

    def get_machine_health(self, operation: ProviderOperation) -> ProviderResult:
        """Perform a live health check for a single machine.

        The machine domain entity is supplied via ``operation.parameters["machine"]``.
        Delegates to the machine adapter, which returns per-dimension system and
        instance health from EC2.
        """
        machine = operation.parameters.get("machine")
        if machine is None:
            return ProviderResult.error_result(
                "A machine is required for a health check", "MISSING_MACHINE"
            )
        try:
            results = self._machine_adapter.perform_health_check(machine)
            return ProviderResult.success_result(results, {"operation": "get_machine_health"})
        except Exception as e:
            return ProviderResult.error_result(
                f"Failed to get machine health: {e}", "GET_MACHINE_HEALTH_ERROR"
            )
