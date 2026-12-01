"""AWS Spot Fleet Handler.

This module provides the Spot Fleet handler implementation for managing
AWS Spot Fleet requests through the AWS EC2 Spot Fleet API.

The Spot Fleet handler enables cost-effective provisioning of EC2 instances
using Spot pricing with automatic diversification across instance types
and availability zones to maximize availability and minimize costs.

Key Features:
    - Spot instance cost optimization
    - Multiple instance type support
    - Automatic diversification strategies
    - Fault tolerance across AZs
    - Flexible capacity management

Classes:
    SpotFleetHandler: Main handler for Spot Fleet operations

Usage:
    This handler is used by the AWS provider to manage Spot Fleet requests
    for cost-sensitive workloads that can tolerate interruptions.

Note:
    Spot Fleet is ideal for batch processing, CI/CD, and other workloads
    that can benefit from significant cost savings through Spot pricing.
"""

import uuid
from typing import Any, Optional

from orb.domain.base.ports import LoggingPort
from orb.domain.base.ports.configuration_port import ConfigurationPort
from orb.domain.base.provider_fulfilment import CheckHostsStatusResult, ProviderFulfilment
from orb.domain.request.aggregate import Request
from orb.domain.template.template_aggregate import Template
from orb.infrastructure.adapters.ports.request_adapter_port import RequestAdapterPort
from orb.infrastructure.di.injectable import injectable
from orb.infrastructure.error.decorators import handle_infrastructure_exceptions
from orb.providers.aws.aws_fleet_capacity import FleetCapacityFulfilment
from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.exceptions.aws_exceptions import (
    AWSInfrastructureError,
    AWSValidationError,
)
from orb.providers.aws.infrastructure.adapters.machine_adapter import AWSMachineAdapter
from orb.providers.aws.infrastructure.aws_client import AWSClient
from orb.providers.aws.infrastructure.handlers.base_handler import AWSHandler
from orb.providers.aws.infrastructure.handlers.shared.delete_outcome import (
    emit_alert,
    region_of,
)
from orb.providers.aws.infrastructure.handlers.shared.fleet_fulfilment import (
    aggregate_fleet_fulfilment,
    compute_capacity_based_fulfilment,
)
from orb.providers.aws.infrastructure.handlers.shared.fleet_grouping_mixin import FleetGroupingMixin
from orb.providers.aws.infrastructure.handlers.shared.resource_id_tags import tag_after_launch
from orb.providers.aws.infrastructure.handlers.spot_fleet.config_builder import (
    SpotFleetConfigBuilder,
)
from orb.providers.aws.infrastructure.handlers.spot_fleet.release_manager import (
    SpotFleetReleaseManager,
)
from orb.providers.aws.infrastructure.handlers.spot_fleet.validator import SpotFleetValidator
from orb.providers.aws.infrastructure.launch_template.manager import (
    AWSLaunchTemplateManager,
)
from orb.providers.aws.utilities.aws_operations import AWSOperations


@injectable
class SpotFleetHandler(AWSHandler, FleetGroupingMixin):
    """Handler for Spot Fleet operations."""

    def __init__(
        self,
        aws_client: AWSClient,
        logger: LoggingPort,
        aws_ops: AWSOperations,
        launch_template_manager: AWSLaunchTemplateManager,
        request_adapter: RequestAdapterPort = None,  # type: ignore[assignment]
        machine_adapter: Optional[AWSMachineAdapter] = None,
        aws_native_spec_service=None,
        config_port: Optional[ConfigurationPort] = None,
        provider_name: Optional[str] = None,
        spot_fleet_validator: Optional[SpotFleetValidator] = None,
        config_builder: Optional[SpotFleetConfigBuilder] = None,
        release_manager: Optional[SpotFleetReleaseManager] = None,
    ) -> None:
        """
        Initialize the Spot Fleet handler.

        Args:
            aws_client: AWS client instance
            logger: Logger for logging messages
            aws_ops: AWS operations utility
            launch_template_manager: Launch template manager for AWS-specific operations
            request_adapter: Optional request adapter for terminating instances
            machine_adapter: Optional machine adapter for instance mapping
            aws_native_spec_service: Optional native spec service
            config_port: Optional configuration port
            spot_fleet_validator: Optional validator; constructed from aws_client/logger if not provided
            config_builder: Optional config builder; constructed from dependencies if not provided
        """
        # Use base class initialization - eliminates duplication
        super().__init__(
            aws_client,
            logger,
            aws_ops,
            launch_template_manager,
            request_adapter,
            machine_adapter,
            aws_native_spec_service=aws_native_spec_service,
            config_port=config_port,
            provider_name=provider_name,
        )
        self._spot_fleet_validator = spot_fleet_validator or SpotFleetValidator(
            aws_client, logger, aws_ops
        )
        self._config_builder = config_builder or SpotFleetConfigBuilder(
            aws_native_spec_service, config_port, logger
        )
        self._release_manager = release_manager or SpotFleetReleaseManager(
            aws_client,
            aws_ops,
            request_adapter,
            self._cleanup_on_zero_capacity,
            logger,
            retry_fn=self._retry_with_backoff,
        )

    @handle_infrastructure_exceptions(context="spot_fleet_creation")
    def _acquire_hosts_internal(
        self, request: Request, aws_template: AWSTemplate
    ) -> dict[str, Any]:
        """
        Create a Spot Fleet to acquire hosts.
        Returns structured result with resource IDs and instance data.
        """
        try:
            response = self.aws_ops.execute_with_standard_error_handling(
                operation=lambda: self._create_spot_fleet_with_response(request, aws_template),
                operation_name="create Spot Fleet",
                context="SpotFleet",
            )

            fleet_id = response["SpotFleetRequestId"]
            tag_failure = tag_after_launch(self, [fleet_id], fleet_id)

            return {
                "success": True,
                "resource_ids": [fleet_id],
                "instance_ids": [],  # SpotFleet doesn't return instance IDs immediately
                "instances": [],
                "provider_data": {
                    "resource_type": "spot_fleet",
                    "requires_async_polling": False,
                    "tag_failure": tag_failure,
                },
            }
        except Exception as e:
            self._logger.error("SpotFleet creation failed: %s", e)
            raise

    def _create_spot_fleet_with_response(
        self, request: Request, aws_template: AWSTemplate
    ) -> dict[str, Any]:
        """Create Spot Fleet and return full AWS response."""
        # Resolve fleet role ARNs before validation (requires STS, lives on handler)
        aws_template = self._resolve_fleet_role(aws_template)

        # Validate Spot Fleet specific prerequisites
        self._validate_spot_prerequisites(aws_template)

        # Validate fleet type
        if not aws_template.fleet_type:
            raise AWSValidationError("Fleet type is required for SpotFleet")

        # Create launch template using the new manager
        launch_template_result = self.launch_template_manager.create_or_update_launch_template(
            aws_template, request
        )

        # Store launch template info in request (if request has this method)
        if hasattr(request, "set_launch_template_info"):
            request.set_launch_template_info(  # type: ignore[attr-defined]
                launch_template_result.template_id, launch_template_result.version
            )

        # Create spot fleet configuration
        fleet_config = self._config_builder.build(
            template=aws_template,
            request=request,
            lt_id=launch_template_result.template_id,
            lt_version=launch_template_result.version,
        )

        # One idempotency token per logical call, reused by every retry attempt. For
        # Spot Fleet it belongs inside SpotFleetRequestConfig, not at the top level.
        fleet_config.setdefault("ClientToken", uuid.uuid4().hex)

        # Request spot fleet with circuit breaker for critical operation
        try:
            response = self._retry_with_backoff(
                self.aws_client.ec2_client.request_spot_fleet,
                operation_type="critical",
                operation_name="request_spot_fleet",
                SpotFleetRequestConfig=fleet_config,
            )
        except Exception as e:
            self._discard_override_version_if_rejected(e, launch_template_result, request)
            raise

        fleet_id = response["SpotFleetRequestId"]
        self._logger.info("Successfully created Spot Fleet request: %s", fleet_id)

        return response

    def _validate_spot_prerequisites(self, aws_template: AWSTemplate) -> None:
        """Validate Spot Fleet specific prerequisites."""
        # Delegate Spot Fleet specific validation to the validator
        self._spot_fleet_validator.validate(aws_template)

    def _resolve_fleet_role(self, aws_template: AWSTemplate) -> AWSTemplate:
        """Resolve short or cross-service fleet role ARNs to full SpotFleet ARNs.

        Requires STS access, so lives on the handler rather than the builder.
        Returns the template unchanged if no resolution is needed.
        """
        fleet_role = aws_template.fleet_role
        if not fleet_role and self.config_port is not None:
            fleet_role = self._fleet_role_from_provider_config()
        if not fleet_role:
            return aws_template

        resolved = fleet_role
        converted = "ec2fleet.amazonaws.com/AWSServiceRoleForEC2Fleet" in fleet_role
        if converted or fleet_role in (
            "AWSServiceRoleForEC2SpotFleet",
            "AmazonEC2SpotFleetTaggingRole",
        ):
            account_id = self.aws_client.sts_client.get_caller_identity()["Account"]
            resolved = (
                f"arn:aws:iam::{account_id}:role/aws-service-role/"
                f"spotfleet.amazonaws.com/AWSServiceRoleForEC2SpotFleet"
            )
            if converted:
                self._logger.info("Converted EC2Fleet role to SpotFleet role: %s", resolved)

        if resolved != aws_template.fleet_role:
            aws_template = aws_template.model_copy(update={"fleet_role": resolved})
        return aws_template

    def _fleet_role_from_provider_config(self) -> Optional[str]:
        """Read fleet_role from the provider instance this handler serves.

        Scoped to ``self._provider_name`` so that in a multi-provider config the
        role is taken from the selected provider rather than the first provider
        that happens to define one. Falls back to the single provider entry when
        no provider name was threaded through (single-provider deployments).
        """
        if self.config_port is None:
            return None

        # Preferred path: look up the exact provider instance by name.
        if self._provider_name:
            instance = self.config_port.get_provider_instance_config(self._provider_name)
            if instance is not None:  # getattr: config port returns Any
                return (getattr(instance, "config", None) or {}).get("fleet_role")
            return None

        # No provider name available (single-provider deployment): only trust a
        # lone provider entry so we never silently pick another provider's role.
        provider_config = self.config_port.get_provider_config()
        if provider_config is None:
            return None
        providers = getattr(provider_config, "providers", [])  # getattr: config port returns Any
        if len(providers) == 1:
            return (providers[0].config or {}).get("fleet_role")
        return None

    def check_hosts_status(self, request: Request) -> CheckHostsStatusResult:
        """Check the status of instances across all spot fleets in the request.

        Fulfilment semantics (same as EC2Fleet Maintain/Request):
            FulfilledCapacity >= TargetCapacity AND pending_count == 0
            AND failed_count == 0 → fulfilled.
        """
        try:
            if not request.resource_ids:
                self._logger.info("No Spot Fleet Request IDs found in request")
                return CheckHostsStatusResult(
                    instances=[],
                    fulfilment=ProviderFulfilment(
                        state="in_progress",
                        message="No Spot Fleet IDs yet — waiting for provisioning",
                        target_units=request.requested_count,
                        running_count=0,
                        pending_count=0,
                        failed_count=0,
                    ),
                )

            all_instances: list[dict[str, Any]] = []
            fleet_results: list[CheckHostsStatusResult] = []
            request_id = str(request.request_id)

            for fleet_id in request.resource_ids:
                try:
                    result = self._get_spot_fleet_status(
                        fleet_id,
                        request_id=request_id,
                        requested_count=request.requested_count,
                    )
                    all_instances.extend(result.instances)
                    fleet_results.append(result)
                except Exception as e:
                    self._logger.error("Failed to get instances for spot fleet %s: %s", fleet_id, e)
                    continue

            if not fleet_results:
                return CheckHostsStatusResult(
                    instances=[],
                    fulfilment=ProviderFulfilment(
                        state="in_progress",
                        message="No Spot Fleet status available — will retry",
                    ),
                )

            if len(fleet_results) == 1:
                return CheckHostsStatusResult(
                    instances=all_instances,
                    fulfilment=fleet_results[0].fulfilment,
                )

            states = [r.fulfilment.state for r in fleet_results]
            # An aggregated partial verdict is only *final* (terminalise now)
            # when every partial contributor is itself final — i.e. all partial
            # fleets are settled synchronous (instant) verdicts.  If any partial
            # fleet is still-reconciling/async (final=False), the aggregate must
            # stay non-final so the FSM keeps healing via PARTIAL_PENDING.
            combined_final = False
            if all(s == "fulfilled" for s in states):
                combined_state = "fulfilled"
                combined_msg = f"All {len(fleet_results)} spot fleets fulfilled"
            elif any(s == "failed" for s in states):
                combined_state = "failed"
                combined_msg = "One or more spot fleets failed"
            elif any(s == "partial" for s in states):
                combined_state = "partial"
                combined_msg = "One or more spot fleets partially fulfilled"
                combined_final = all(
                    r.fulfilment.final for r in fleet_results if r.fulfilment.state == "partial"
                )
            else:
                combined_state = "in_progress"
                combined_msg = "Waiting for spot fleet(s) to fulfil"

            return CheckHostsStatusResult(
                instances=all_instances,
                fulfilment=aggregate_fleet_fulfilment(
                    state=combined_state,
                    message=combined_msg,
                    final=combined_final,
                    contributors=[r.fulfilment for r in fleet_results],
                    requested_count=request.requested_count,
                ),
            )

        except Exception as e:
            self._logger.error("Unexpected error checking Spot Fleet status: %s", str(e))
            raise AWSInfrastructureError(f"Failed to check Spot Fleet status: {e!s}")

    @staticmethod
    def _fetch_spot_fleet_capacity(
        fleet_config_entry: dict[str, Any],
        active_instance_count: int,
    ) -> FleetCapacityFulfilment:
        """Extract a typed capacity snapshot from a DescribeSpotFleetRequests entry.

        Args:
            fleet_config_entry: One element from
                ``DescribeSpotFleetRequests.SpotFleetRequestConfigs``.
            active_instance_count: Number of instances currently returned by
                ``DescribeSpotFleetInstances``.  Used as
                ``provisioned_instance_count``.

        Returns:
            A :class:`FleetCapacityFulfilment` containing the normalised
            capacity data for this fleet.
        """
        fleet_cfg = fleet_config_entry.get("SpotFleetRequestConfig") or {}
        target_capacity: int | None = fleet_cfg.get("TargetCapacity")
        fulfilled_raw: float = fleet_cfg.get("FulfilledCapacity") or 0.0
        fulfilled_units = int(fulfilled_raw)
        fulfillment_complete = target_capacity is not None and fulfilled_raw >= target_capacity
        return FleetCapacityFulfilment(
            target_capacity_units=target_capacity,
            fulfilled_capacity_units=fulfilled_units,
            provisioned_instance_count=active_instance_count,
            fulfillment_complete=fulfillment_complete,
        )

    def _get_spot_fleet_status(
        self,
        fleet_id: str,
        request_id: str = "",
        requested_count: int = 1,
    ) -> CheckHostsStatusResult:
        """Get status + fulfilment for a specific Spot Fleet request."""
        # Get fleet config (includes TargetCapacity and FulfilledCapacity)
        fleet_list = self._retry_with_backoff(
            lambda: self._paginate(
                self.aws_client.ec2_client.describe_spot_fleet_requests,
                "SpotFleetRequestConfigs",
                SpotFleetRequestIds=[fleet_id],
            )
        )

        if not fleet_list:
            self._logger.warning("Spot Fleet Request %s not found", fleet_id)
            return CheckHostsStatusResult(
                instances=[],
                fulfilment=ProviderFulfilment(
                    state="in_progress",
                    message=f"Spot Fleet {fleet_id} not yet visible — waiting",
                    target_units=requested_count,
                    running_count=0,
                    pending_count=0,
                    failed_count=0,
                ),
            )

        fleet_config_entry = fleet_list[0]
        # Get active instances before computing capacity so provisioned_instance_count
        # is available to _fetch_spot_fleet_capacity.
        active_instances = self._retry_with_backoff(
            lambda fid=fleet_id: self._paginate(
                self.aws_client.ec2_client.describe_spot_fleet_instances,
                "ActiveInstances",
                SpotFleetRequestId=fid,
            )
        )
        capacity = self._fetch_spot_fleet_capacity(
            fleet_config_entry, active_instance_count=len(active_instances)
        )
        target_capacity = capacity.target_capacity_units
        fulfilled_capacity = float(capacity.fulfilled_capacity_units)
        target_units = target_capacity if target_capacity is not None else requested_count

        if not active_instances:
            # Fleet submitted but no instances yet — check if capacity has been allocated
            if capacity.fulfillment_complete:
                # Capacity allocated but instances not visible yet
                return CheckHostsStatusResult(
                    instances=[],
                    fulfilment=ProviderFulfilment(
                        state="in_progress",
                        message=f"Spot Fleet capacity allocated ({fulfilled_capacity}/{target_capacity}), instances starting",
                        target_units=target_units,
                        fulfilled_units=int(fulfilled_capacity),
                        running_count=0,
                        pending_count=0,
                        failed_count=0,
                    ),
                )
            return CheckHostsStatusResult(
                instances=[],
                fulfilment=ProviderFulfilment(
                    state="in_progress",
                    message=f"Spot Fleet waiting for instances ({fulfilled_capacity}/{target_units} capacity units)",
                    target_units=target_units,
                    fulfilled_units=int(fulfilled_capacity),
                    running_count=0,
                    pending_count=0,
                    failed_count=0,
                ),
            )

        instance_ids = [instance["InstanceId"] for instance in active_instances]
        instance_details = self._get_instance_details(
            instance_ids, request_id=request_id, resource_id=fleet_id, provider_api="SpotFleet"
        )

        fulfilment = self._compute_spot_fleet_fulfilment(
            instances=instance_details,
            target_capacity=target_capacity,
            fulfilled_capacity=fulfilled_capacity,
            requested_count=requested_count,
        )
        return CheckHostsStatusResult(instances=instance_details, fulfilment=fulfilment)

    def _compute_spot_fleet_fulfilment(
        self,
        instances: list[dict[str, Any]],
        target_capacity: Optional[int],
        fulfilled_capacity: float,
        requested_count: int,
    ) -> ProviderFulfilment:
        """Compute ProviderFulfilment for a Spot Fleet request.

        Same semantics as EC2Fleet Maintain/Request:
        FulfilledCapacity >= TargetCapacity AND pending_count == 0
        AND failed_count == 0 → fulfilled.
        """
        running_count = sum(1 for i in instances if i.get("status") == "running")
        pending_count = sum(1 for i in instances if i.get("status") == "pending")
        failed_count = sum(1 for i in instances if i.get("status") == "failed")
        return compute_capacity_based_fulfilment(
            target_capacity=target_capacity,
            fulfilled_capacity=fulfilled_capacity,
            running_count=running_count,
            pending_count=pending_count,
            failed_count=failed_count,
            provider_label="Spot Fleet",
        )

    def _get_spot_fleet_instances(
        self,
        fleet_id: str,
        request_id: str = "",  # type: ignore[assignment]
    ) -> list[dict[str, Any]]:
        """Get raw instance list for a specific spot fleet (legacy helper — use _get_spot_fleet_status for new code)."""
        result = self._get_spot_fleet_status(fleet_id, request_id=request_id)
        return result.instances

    def _default_provider_api(self) -> str:
        return "SpotFleet"

    def release_hosts(
        self,
        machine_ids: list[str],
        resource_mapping: Optional[dict[str, tuple[Optional[str], int]]] = None,
        request_id: str = "",
    ) -> None:
        """Release hosts across multiple Spot Fleets by detecting fleet membership.

        Args:
            machine_ids: List of instance IDs to terminate
            resource_mapping: Dict mapping instance_id to (resource_id or None, desired_capacity)
            request_id: Original provisioning request ID (unused by SpotFleet handler — recovered from fleet tag)
        """
        try:
            if not machine_ids:
                self._logger.warning("No instance IDs provided for Spot Fleet termination")
                return

            self._logger.info("Releasing hosts for %d instances: %s", len(machine_ids), machine_ids)

            # Use resource_mapping if available, otherwise fall back to AWS API calls
            if resource_mapping:
                filtered_mapping = {
                    instance_id: resource_mapping.get(instance_id, (None, 0))
                    for instance_id in machine_ids
                }
                fleet_instance_groups = self._group_instances_by_spot_fleet_from_mapping(
                    machine_ids, filtered_mapping
                )
                self._logger.info(
                    f"Grouped instances by Spot Fleet using resource mapping: {fleet_instance_groups}"
                )
            else:
                # Fallback to AWS API calls when no resource mapping is provided
                self._logger.info("No resource mapping provided, falling back to AWS API calls")
                fleet_instance_groups = self._group_instances_by_spot_fleet(machine_ids)
                self._logger.info(
                    f"Grouped instances by Spot Fleet using AWS API: {fleet_instance_groups}"
                )

            # Process each Spot Fleet group separately
            fleet_errors: list[tuple[Optional[str], Exception]] = []
            for fleet_id, fleet_data in fleet_instance_groups.items():
                try:
                    if fleet_id is not None:
                        # Handle Spot Fleet instances using dedicated method (primary case)
                        self._release_hosts_for_single_spot_fleet(
                            fleet_id, fleet_data["instance_ids"], fleet_data["fleet_details"]
                        )
                    else:
                        # Handle non-Spot Fleet instances (fallback case)
                        instance_ids = fleet_data["instance_ids"]
                        if instance_ids:
                            self._logger.info(
                                f"Terminating {len(instance_ids)} non-Spot Fleet instances"
                            )
                            self.aws_ops.terminate_instances_with_fallback(
                                instance_ids, self._request_adapter, "non-Spot Fleet instances"
                            )
                            self._logger.info(
                                "Terminated non-Spot Fleet instances: %s", instance_ids
                            )
                except Exception as e:
                    self._logger.error("Failed to release fleet %s: %s", fleet_id, e, exc_info=True)
                    fleet_errors.append((fleet_id, e))

            if fleet_errors:
                failed_ids = [str(fid) for fid, _ in fleet_errors]
                raise AWSInfrastructureError(
                    f"Failed to release {len(fleet_errors)} fleet(s): {', '.join(failed_ids)}"
                )

        except AWSInfrastructureError:
            raise
        except Exception as e:
            self._logger.error("Failed to release Spot Fleet hosts: %s", str(e))
            raise AWSInfrastructureError(f"Failed to release Spot Fleet hosts: {e!s}")

    def _group_instances_by_spot_fleet_from_mapping(
        self, machine_ids: list[str], resource_mapping: dict[str, tuple[Optional[str], int]]
    ) -> dict[Optional[str], dict]:
        """Group Spot Fleet instances using shared mixin logic."""
        return self._group_instances_from_mapping(machine_ids, resource_mapping)

    def _group_instances_by_spot_fleet(self, instance_ids: list[str]) -> dict[Optional[str], dict]:
        """Group Spot Fleet instances via AWS lookups."""
        return self._group_instances_direct(instance_ids)

    # FleetGroupingMixin hooks
    def _collect_groups_from_instances(
        self,
        instance_ids: list[str],
        groups: dict[Optional[str], dict],
        group_ids_to_fetch: set[str],
    ) -> None:
        """Populate Spot Fleet groups from AWS describe_instances lookups."""
        if not instance_ids:
            return

        try:
            for chunk in self._chunk_list(instance_ids, self.grouping_chunk_size):
                try:
                    response = self._retry_with_backoff(
                        self.aws_client.ec2_client.describe_instances,
                        operation_type="read_only",
                        InstanceIds=chunk,
                    )

                    spot_fleet_instance_ids = set()

                    for reservation in response.get("Reservations", []):
                        for instance in reservation.get("Instances", []):
                            instance_id = instance.get("InstanceId")
                            if not instance_id:
                                continue

                            spot_fleet_id = None
                            for tag in instance.get("Tags", []):
                                if tag.get("Key") == "aws:ec2spot:fleet-request-id":
                                    spot_fleet_id = tag.get("Value")
                                    break

                            if not spot_fleet_id and instance.get("InstanceLifecycle") == "spot":
                                spot_fleet_id = self._find_spot_fleet_for_instance(instance_id)

                            if spot_fleet_id:
                                self._add_instance_to_group(groups, spot_fleet_id, instance_id)
                                spot_fleet_instance_ids.add(instance_id)
                                group_ids_to_fetch.add(spot_fleet_id)

                    non_spot_instances = [
                        iid for iid in chunk if iid not in spot_fleet_instance_ids
                    ]
                    for iid in non_spot_instances:
                        self._add_non_group_instance(groups, iid)

                except Exception as exc:
                    self._logger.warning(
                        "Failed to describe Spot Fleet instances for chunk %s: %s", chunk, exc
                    )
                    for iid in chunk:
                        self._add_non_group_instance(groups, iid)

        except Exception as exc:
            self._logger.error("Failed to group instances by Spot Fleet: %s", exc)
            groups.clear()
            group_ids_to_fetch.clear()
            groups[None] = {"instance_ids": instance_ids.copy()}

    def _fetch_and_attach_group_details(
        self, group_ids: set[str], groups: dict[Optional[str], dict]
    ) -> None:
        """Fetch Spot Fleet request details for grouped fleets."""
        if not group_ids:
            return

        try:
            fleet_ids_list = list(group_ids)
            for fleet_chunk in self._chunk_list(fleet_ids_list, self.grouping_chunk_size):
                fleet_response = self._retry_with_backoff(
                    self.aws_client.ec2_client.describe_spot_fleet_requests,
                    operation_type="read_only",
                    SpotFleetRequestIds=fleet_chunk,
                )

                for fleet_details in fleet_response.get("SpotFleetRequestConfigs", []):
                    fleet_id = fleet_details.get("SpotFleetRequestId")
                    if fleet_id in groups:
                        groups[fleet_id]["fleet_details"] = fleet_details

        except Exception as exc:
            self._logger.warning("Failed to fetch Spot Fleet details: %s", exc)

    def _grouping_label(self) -> str:
        return "Spot Fleet"

    def _find_spot_fleet_for_instance(self, instance_id: str) -> Optional[str]:
        """Find the Spot Fleet request ID for a specific instance."""
        return self._release_manager.find_fleet_for_instance(instance_id)

    def cancel_resource(self, resource_id: str, request_id: str) -> dict[str, Any]:
        """Cancel a Spot Fleet request by cancelling it and terminating its instances.

        Args:
            resource_id: The Spot Fleet request ID to cancel.
            request_id: The ORB request ID, used for launch template cleanup.

        Returns:
            Dictionary with ``status`` of ``"success"`` or ``"error"``.
        """
        try:
            already_gone = self._release_manager.release(resource_id, [], {}, request_id=request_id)
            return {
                "status": "success",
                "already_gone": already_gone is True,
                "message": f"Spot Fleet {resource_id} cancelled",
            }
        except Exception as e:
            emit_alert(
                self._logger,
                "aws.cancel_failed",
                f"Failed to cancel Spot Fleet {resource_id}; it may still be running: {e}",
                resource_type="spot_fleet",
                resource_id=resource_id,
                request_id=request_id,
                region=region_of(self.aws_client),
                reason=str(e),
            )
            return {
                "status": "error",
                "message": f"Failed to cancel Spot Fleet {resource_id}: {e!s}",
            }

    def _release_hosts_for_single_spot_fleet(
        self, fleet_id: str, fleet_instance_ids: list[str], fleet_details: dict
    ) -> None:
        """Release hosts for a single Spot Fleet."""
        request_id = fleet_details.get("request_id", "") if isinstance(fleet_details, dict) else ""
        self._release_manager.release(
            fleet_id, fleet_instance_ids, fleet_details, request_id=request_id
        )

    @classmethod
    def get_example_templates(cls) -> list[Template]:
        """Get example templates for SpotFleet handler."""
        return [
            # Request fleet type examples
            AWSTemplate(
                template_id="SpotFleet-Request-LowestPrice",
                name="Spot Fleet Request - Lowest Price",
                description="Spot Fleet request with lowest price allocation",
                provider_api="SpotFleet",
                machine_types={"t3.medium": 2, "t3.large": 2, "t3.xlarge": 4},
                max_machines=100,
                price_type="spot",
                allocation_strategy="lowestPrice",
                fleet_type="request",
                max_price=0.10,
                subnet_ids=[],
                security_group_ids=[],
                tags={"Environment": "dev"},
            ),
            AWSTemplate(
                template_id="SpotFleet-Request-Diversified",
                name="Spot Fleet Request - Diversified",
                description="Spot Fleet request with diversified allocation",
                provider_api="SpotFleet",
                machine_types={"t3.medium": 2, "t3.large": 2, "t3.xlarge": 4},
                max_machines=100,
                price_type="spot",
                allocation_strategy="diversified",
                fleet_type="request",
                max_price=0.10,
                subnet_ids=[],
                security_group_ids=[],
                tags={"Environment": "dev"},
            ),
            AWSTemplate(
                template_id="SpotFleet-Request-CapacityOptimized",
                name="Spot Fleet Request - Capacity Optimized",
                description="Spot Fleet request with capacity optimized allocation",
                provider_api="SpotFleet",
                machine_types={"t3.medium": 2, "t3.large": 2, "t3.xlarge": 4},
                max_machines=100,
                price_type="spot",
                allocation_strategy="capacityOptimized",
                fleet_type="request",
                max_price=0.10,
                subnet_ids=[],
                security_group_ids=[],
                tags={"Environment": "dev"},
            ),
            # Maintain fleet type examples
            AWSTemplate(
                template_id="SpotFleet-Maintain-LowestPrice",
                name="Spot Fleet Maintain - Lowest Price",
                description="Spot Fleet maintain with lowest price allocation",
                provider_api="SpotFleet",
                machine_types={"t3.medium": 2, "t3.large": 2, "t3.xlarge": 4},
                max_machines=100,
                price_type="spot",
                allocation_strategy="lowestPrice",
                fleet_type="maintain",
                max_price=0.10,
                subnet_ids=[],
                security_group_ids=[],
                tags={"Environment": "prod"},
            ),
            AWSTemplate(
                template_id="SpotFleet-Maintain-Diversified",
                name="Spot Fleet Maintain - Diversified",
                description="Spot Fleet maintain with diversified allocation",
                provider_api="SpotFleet",
                machine_types={"t3.medium": 2, "t3.large": 2, "t3.xlarge": 4},
                max_machines=100,
                price_type="spot",
                allocation_strategy="diversified",
                fleet_type="maintain",
                max_price=0.10,
                subnet_ids=[],
                security_group_ids=[],
                tags={"Environment": "prod"},
            ),
            AWSTemplate(
                template_id="SpotFleet-Maintain-CapacityOptimized",
                name="Spot Fleet Maintain - Capacity Optimized",
                description="Spot Fleet maintain with capacity optimized allocation",
                provider_api="SpotFleet",
                machine_types={"t3.medium": 2, "t3.large": 2, "t3.xlarge": 4},
                max_machines=100,
                price_type="spot",
                allocation_strategy="capacityOptimized",
                fleet_type="maintain",
                max_price=0.10,
                subnet_ids=[],
                security_group_ids=[],
                tags={"Environment": "prod"},
            ),
            # Attribute-based instance selection (no explicit machine types)
            AWSTemplate(
                template_id="SpotFleet-Request-ABIS",
                name="Spot Fleet Request - Attribute-Based Instance Selection",
                description="Spot Fleet request that selects instance types from vCPU and memory requirements",
                provider_api="SpotFleet",
                abis_instance_requirements={
                    "vcpu_count": {"min": 2, "max": 4},
                    "memory_mib": {"min": 4096, "max": 16384},
                },
                max_machines=100,
                price_type="spot",
                allocation_strategy="priceCapacityOptimized",
                fleet_type="request",
                max_price=0.10,
                subnet_ids=[],
                security_group_ids=[],
                tags={"Environment": "dev"},
            ),
        ]
