"""
AWS Machine Adapter

This module provides an adapter for AWS-specific machine operations.
It extracts AWS-specific logic from the domain layer.
"""

from typing import Any

from orb.domain.base.ports import LoggingPort
from orb.domain.base.value_objects import InstanceType
from orb.domain.machine.aggregate import Machine
from orb.domain.machine.value_objects import MachineStatus, PriceType
from orb.infrastructure.di.injectable import injectable
from orb.providers.aws.domain.template.value_objects import ProviderApi
from orb.providers.aws.exceptions.aws_exceptions import (
    AWSError,
    EC2InstanceNotFoundError,
    NetworkError,
    RateLimitError,
    ResourceCleanupError,
)
from orb.providers.aws.infrastructure.aws_client import AWSClient


@injectable
class AWSMachineAdapter:
    """Adapter for AWS-specific machine operations."""

    def __init__(self, aws_client: AWSClient, logger: LoggingPort) -> None:
        """
        Initialize the adapter.

        Args:
            aws_client: AWS client instance
            logger: Logger for logging messages
        """
        self._aws_client = aws_client
        self._logger = logger

    @staticmethod
    def _extract_status_reason(aws_instance_data: dict) -> str | None:
        """Extract status reason from AWS instance data (PascalCase or snake_case)."""
        sr = aws_instance_data.get("StateReason") or aws_instance_data.get("state_reason") or {}
        return (
            (sr.get("Message") or sr.get("message") if isinstance(sr, dict) else None)
            or aws_instance_data.get("StateTransitionReason")
            or aws_instance_data.get("state_transition_reason")
            or None
        )

    @staticmethod
    def _get_vcpus(instance_type: str) -> int:
        """Get vCPU count for an instance type."""
        from orb.providers.aws.utilities.ec2.instances import derive_cpu_ram_from_instance_type

        try:
            vcpus_str, _ = derive_cpu_ram_from_instance_type(instance_type)
            return int(vcpus_str)
        except (ValueError, TypeError):
            return 0

    def _resolve_machine_name(self, aws_instance_data: dict) -> str:
        """
        Resolve machine name using priority order:
        1. AWS Name tag
        2. Private DNS name
        3. Private IP
        4. Instance ID (fallback)
        """
        # 1. Check AWS Name tag (snake_case: list of dicts with Key/Value, or dict)
        tags = aws_instance_data.get("tags") or aws_instance_data.get("Tags", [])
        if isinstance(tags, dict):
            name = tags.get("Name")
            if name:
                self._logger.info("Using AWS Name tag for machine: %s", name)
                return name
        else:
            for tag in tags:
                if tag.get("Key") == "Name" and tag.get("Value"):
                    self._logger.info("Using AWS Name tag for machine: %s", tag["Value"])
                    return tag["Value"]

        # 2. Use private DNS name (more readable than IP)
        if private_dns := (
            aws_instance_data.get("private_dns_name") or aws_instance_data.get("PrivateDnsName")
        ):
            self._logger.info("Using private DNS name for machine: %s", private_dns)
            return private_dns

        # 3. Use private IP
        if private_ip := (
            aws_instance_data.get("private_ip") or aws_instance_data.get("PrivateIpAddress")
        ):
            self._logger.info("Using private IP for machine: %s", private_ip)
            return private_ip

        # 4. Fallback to instance ID
        instance_id = aws_instance_data.get("instance_id") or aws_instance_data.get(
            "InstanceId", ""
        )
        self._logger.info("Using instance ID fallback for machine: %s", instance_id)
        return instance_id

    def create_machine_from_aws_instance(
        self,
        aws_instance_data: dict[str, Any],
        request_id: str,
        provider_api: str,
        resource_id: str,
    ) -> dict[str, Any]:
        """
        Convert AWS instance data to machine domain data.

        Now handles both formats:
        - PascalCase (raw AWS API format)
        - snake_case (already processed by base_handler)

        Args:
            aws_instance_data: AWS instance data (either format)
            request_id: Associated request ID
            provider_api: Provider API type used
            resource_id: Resource ID (e.g., fleet ID)

        Returns:
            Dictionary with machine data in domain format

        Raises:
            AWSError: If there's an issue processing the AWS instance data
        """
        try:
            # Detect format and normalize field access
            if "instance_id" in aws_instance_data:
                # Already in snake_case format from base_handler - much simpler!
                self._logger.debug(
                    "Processing snake_case formatted data for instance: %s",
                    aws_instance_data.get("instance_id"),
                )

                # Data is already properly formatted, just add missing fields
                machine_data = aws_instance_data.copy()  # Start with existing data

                # Ensure required fields are present
                machine_data.update(
                    {
                        "request_id": request_id,
                        "provider_api": provider_api,
                        "resource_id": resource_id,
                    }
                )

                # Add smart machine naming and DNS fields
                machine_data["name"] = self._resolve_machine_name(aws_instance_data)
                machine_data["private_dns_name"] = aws_instance_data.get(
                    "private_dns_name"
                ) or aws_instance_data.get("PrivateDnsName")
                machine_data["public_dns_name"] = aws_instance_data.get(
                    "public_dns_name"
                ) or aws_instance_data.get("PublicDnsName")
                machine_data["status_reason"] = self._extract_status_reason(aws_instance_data)

                # Log DNS data for debugging
                self._logger.info(
                    "Machine %s DNS data: private=%s, public=%s",
                    aws_instance_data.get("InstanceId"),
                    machine_data["private_dns_name"],
                    machine_data["public_dns_name"],
                )

                # Ensure launch_time is present (might be missing in some cases)
                if "launch_time" not in machine_data:
                    machine_data["launch_time"] = None

                # Store high-value AWS fields in provider_data
                machine_data["provider_data"] = self._extract_aws_provider_data(aws_instance_data)

                self._logger.debug(
                    "Successfully processed snake_case data for %s", machine_data["instance_id"]
                )
                return machine_data

            else:
                # Legacy PascalCase format - need full conversion
                self._logger.debug(
                    "Processing PascalCase formatted data for instance: %s",
                    aws_instance_data.get("InstanceId"),
                )

                # Validate State field (nested dict with Name)
                if "State" not in aws_instance_data or "Name" not in aws_instance_data.get(
                    "State", {}
                ):
                    self._logger.error("Missing required State.Name in AWS instance data")
                    raise AWSError("Missing required State.Name in AWS instance data")

                # For terminal/transitional states AWS strips most network fields —
                # return a minimal record rather than failing validation.
                instance_state = aws_instance_data["State"]["Name"]
                if instance_state in ("shutting-down", "terminated", "stopping", "stopped"):
                    _terminal_az = (aws_instance_data.get("Placement") or {}).get(
                        "AvailabilityZone"
                    )
                    _terminal_pd: dict[str, Any] = {
                        "cloud_host_id": aws_instance_data["InstanceId"],
                        "vcpus": self._get_vcpus(aws_instance_data.get("InstanceType", "unknown")),
                        "region": (
                            _terminal_az[:-1] if _terminal_az else self._aws_client.region_name
                        ),
                    }
                    if _terminal_az:
                        _terminal_pd["availability_zone"] = _terminal_az
                    return {
                        "instance_id": aws_instance_data["InstanceId"],
                        "request_id": request_id,
                        "name": aws_instance_data["InstanceId"],
                        "status": MachineStatus.from_str(instance_state).value,
                        # EC2 omits InstanceType/ImageId for terminated instances.
                        # Use None instead of the string "unknown" so the UI
                        # renders an empty field rather than misleading text.
                        "instance_type": aws_instance_data.get("InstanceType") or None,
                        "image_id": aws_instance_data.get("ImageId") or None,
                        "private_ip": aws_instance_data.get("PrivateIpAddress"),
                        "public_ip": aws_instance_data.get("PublicIpAddress"),
                        "private_dns_name": aws_instance_data.get("PrivateDnsName"),
                        "public_dns_name": aws_instance_data.get("PublicDnsName"),
                        "launch_time": aws_instance_data.get("LaunchTime"),
                        "status_reason": self._extract_status_reason(aws_instance_data),
                        "provider_api": provider_api,
                        "resource_id": resource_id,
                        "price_type": (
                            PriceType.SPOT.value
                            if aws_instance_data.get("InstanceLifecycle") == "spot"
                            else PriceType.ON_DEMAND.value
                        ),
                        "subnet_id": aws_instance_data.get("SubnetId"),
                        "vpc_id": aws_instance_data.get("VpcId"),
                        "security_group_ids": [],
                        "tags": {
                            tag["Key"]: tag["Value"]
                            for tag in aws_instance_data.get("Tags", [])
                            if "Key" in tag
                        },
                        "metadata": {},
                        "provider_data": _terminal_pd,
                    }

                # Validate required fields for PascalCase format
                required_fields = [
                    "InstanceId",
                    "InstanceType",
                    "Placement",
                    "SubnetId",
                    "VpcId",
                    "ImageId",
                ]
                for field in required_fields:
                    if field not in aws_instance_data:
                        self._logger.error("Missing required field in AWS instance data: %s", field)
                        raise AWSError(f"Missing required field in AWS instance data: {field}")

                # Validate AWS handler type
                try:
                    ProviderApi(provider_api)
                except ValueError:
                    self._logger.error("Invalid provider API type: %s", provider_api)
                    raise AWSError(f"Invalid provider API type: {provider_api}")

                # Validate instance type
                try:
                    InstanceType(value=aws_instance_data["InstanceType"])
                except ValueError:
                    self._logger.error(
                        "Invalid instance type: %s", aws_instance_data["InstanceType"]
                    )
                    raise AWSError(f"Invalid instance type: {aws_instance_data['InstanceType']}")

                # Extract core machine data from PascalCase format
                machine_data = {
                    "instance_id": aws_instance_data["InstanceId"],
                    "request_id": request_id,
                    "name": self._resolve_machine_name(aws_instance_data),
                    "status": MachineStatus.from_str(aws_instance_data["State"]["Name"]).value,
                    "instance_type": aws_instance_data["InstanceType"],
                    "image_id": aws_instance_data.get("ImageId", "unknown"),
                    "private_ip": aws_instance_data["PrivateIpAddress"],
                    "public_ip": aws_instance_data.get("PublicIpAddress"),
                    "private_dns_name": aws_instance_data.get("PrivateDnsName"),
                    "public_dns_name": aws_instance_data.get("PublicDnsName"),
                    "launch_time": aws_instance_data.get("LaunchTime"),
                    "status_reason": self._extract_status_reason(aws_instance_data),
                    "provider_api": provider_api,
                    "resource_id": resource_id,
                    "price_type": (
                        PriceType.SPOT.value
                        if aws_instance_data.get("InstanceLifecycle") == "spot"
                        else PriceType.ON_DEMAND.value
                    ),
                    "subnet_id": aws_instance_data.get("SubnetId"),
                    "vpc_id": aws_instance_data.get("VpcId"),
                    "security_group_ids": [
                        sg["GroupId"] for sg in aws_instance_data.get("SecurityGroups", [])
                    ],
                    "tags": {
                        tag["Key"]: tag["Value"]
                        for tag in aws_instance_data.get("Tags", [])
                        if "Key" in tag
                    },
                    "metadata": {
                        "ami_id": aws_instance_data["ImageId"],
                        "ebs_optimized": aws_instance_data.get("EbsOptimized", False),
                        "monitoring": aws_instance_data.get("Monitoring", {}).get(
                            "State", "disabled"
                        ),
                    },
                }

                # Store high-value AWS fields in provider_data
                machine_data["provider_data"] = self._extract_aws_provider_data(aws_instance_data)

                self._logger.debug(
                    "Successfully converted PascalCase data for %s", machine_data["instance_id"]
                )
                return machine_data

        except KeyError as e:
            self._logger.error("Missing key in AWS instance data: %s", str(e))
            raise AWSError(f"Missing key in AWS instance data: {e!s}")
        except Exception as e:
            self._logger.error("Failed to create machine from AWS instance: %s", str(e))
            raise AWSError(f"Failed to create machine from AWS instance: {e!s}")

    def _extract_aws_provider_data(self, aws_instance_data: dict[str, Any]) -> dict[str, Any]:
        """
        Extract high-value AWS fields for storage in provider_data.

        Args:
            aws_instance_data: AWS instance data (either PascalCase or snake_case)

        Returns:
            Dictionary with high-value AWS fields, None values removed
        """
        provider_data = {}

        # Detect format and extract fields accordingly
        if "instance_id" in aws_instance_data:
            # snake_case format — always populate cloud_host_id with the instance ID
            provider_data["cloud_host_id"] = aws_instance_data.get("instance_id")

            # Provider-owned placement fields
            az = (aws_instance_data.get("placement") or {}).get("availability_zone")
            if az:
                provider_data["availability_zone"] = az
                provider_data["region"] = az[:-1]
            else:
                provider_data["region"] = self._aws_client.region_name
            provider_data["vcpus"] = self._get_vcpus(aws_instance_data.get("instance_type", ""))

            field_mappings = {
                "network_interfaces": "network_interfaces",
                "block_device_mappings": "block_device_mappings",
                "state_reason": "state_reason",
                "state_transition_reason": "state_transition_reason",
                "iam_instance_profile": "iam_instance_profile",
                "platform_details": "platform_details",
                "usage_operation": "usage_operation",
                "boot_mode": "boot_mode",
                "sriov_net_support": "sriov_net_support",
                "ena_support": "ena_support",
                "spot_instance_request_id": "spot_instance_request_id",
                "public_dns_name": "public_dns_name",
                "private_dns_name": "private_dns_name",
            }
        else:
            # PascalCase format — always populate cloud_host_id with the instance ID
            provider_data["cloud_host_id"] = aws_instance_data.get("InstanceId")

            # Provider-owned placement fields
            az = (aws_instance_data.get("Placement") or {}).get("AvailabilityZone")
            if az:
                provider_data["availability_zone"] = az
                provider_data["region"] = az[:-1]
            else:
                provider_data["region"] = self._aws_client.region_name
            provider_data["vcpus"] = self._get_vcpus(aws_instance_data.get("InstanceType", ""))

            field_mappings = {
                "network_interfaces": "NetworkInterfaces",
                "block_device_mappings": "BlockDeviceMappings",
                "state_reason": "StateReason",
                "state_transition_reason": "StateTransitionReason",
                "iam_instance_profile": "IamInstanceProfile",
                "platform_details": "PlatformDetails",
                "usage_operation": "UsageOperation",
                "boot_mode": "BootMode",
                "sriov_net_support": "SriovNetSupport",
                "ena_support": "EnaSupport",
                "spot_instance_request_id": "SpotInstanceRequestId",
                "public_dns_name": "PublicDnsName",
                "private_dns_name": "PrivateDnsName",
            }

        # Extract fields and remove None values
        for target_field, source_field in field_mappings.items():
            value = aws_instance_data.get(source_field)
            if value is not None:
                provider_data[target_field] = value

        # Synthesize basic health status from describe_instances data (no extra API call).
        # Full health checks (system/instance status) require describe_instance_status
        # which needs additional IAM permissions — available via explicit health command.
        if "instance_id" in aws_instance_data:
            instance_state = aws_instance_data.get("status")
        else:
            state = aws_instance_data.get("State") or {}
            instance_state = state.get("Name") if isinstance(state, dict) else state

        if instance_state == "running":
            state_reason = provider_data.get("state_reason")
            state_transition_reason = provider_data.get("state_transition_reason")
            # state_reason from AWS is a dict like {"Code": "...", "Message": "..."}
            # normalise to a plain string for the health_checks entry
            if isinstance(state_reason, dict):
                state_reason = state_reason.get("Message") or state_reason.get("message")
            has_reason = bool(state_reason or state_transition_reason)
            provider_data["health_checks"] = {
                "status": "impaired" if has_reason else "ok",
                "source": "describe_instances",
                "details": {
                    "state_reason": state_reason,
                    "state_transition_reason": state_transition_reason,
                }
                if has_reason
                else None,
            }

        return provider_data

    def perform_health_check(self, machine: Machine) -> dict[str, Any]:
        """
        Perform health check on AWS instance.

        Args:
            machine: Machine domain entity

        Returns:
            Dictionary with health check results

        Raises:
            EC2InstanceNotFoundError: If the instance cannot be found
            AWSError: For other AWS-related errors
        """
        self._logger.debug("Performing health check for machine: %s", machine.machine_id)

        try:
            health_checks = {}

            # Get instance status using circuit breaker
            def get_instance_status():
                """Get EC2 instance status from AWS."""
                return self._aws_client.ec2_client.describe_instance_status(
                    InstanceIds=[str(machine.machine_id)]
                )

            try:
                status = self._aws_client.execute_with_circuit_breaker(
                    "ec2", "describe_instance_status", get_instance_status
                )
            except NetworkError as e:
                self._logger.error("Network error during health check: %s", str(e))
                health_checks["system"] = {
                    "status": False,
                    "details": {"reason": f"Network error: {e!s}"},
                }
                return health_checks
            except RateLimitError as e:
                self._logger.warning("Rate limit exceeded during health check: %s", str(e))
                health_checks["system"] = {
                    "status": False,
                    "details": {"reason": f"Rate limit exceeded: {e!s}"},
                }
                return health_checks
            except AWSError as e:
                error_code = getattr(e, "error_code", "")  # getattr: exception may lack error_code
                if error_code == "InvalidInstanceID.NotFound":
                    self._logger.error("Instance not found: %s", machine.machine_id)
                    raise EC2InstanceNotFoundError(str(machine.machine_id))
                else:
                    self._logger.error("AWS error during health check: %s", str(e))
                    raise AWSError(
                        f"AWS error during health check: {e!s}",
                        error_code=error_code,
                    )

            if not status["InstanceStatuses"]:
                self._logger.warning(
                    "No status information available for instance: %s",
                    machine.machine_id,
                )
                health_checks["system"] = {
                    "status": False,
                    "details": {"reason": "Instance status not available"},
                }
                return health_checks

            instance_status = status["InstanceStatuses"][0]

            # Check system status
            system_status = instance_status["SystemStatus"]["Status"] == "ok"
            health_checks["system"] = {
                "status": system_status,
                "details": {
                    "status": instance_status["SystemStatus"]["Status"],
                    "details": instance_status["SystemStatus"].get("Details", []),
                },
            }

            # Check instance status
            instance_health = instance_status["InstanceStatus"]["Status"] == "ok"
            health_checks["instance"] = {
                "status": instance_health,
                "details": {
                    "status": instance_status["InstanceStatus"]["Status"],
                    "details": instance_status["InstanceStatus"].get("Details", []),
                },
            }

            self._logger.debug(
                "Health check completed for %s: system=%s, instance=%s",
                machine.machine_id,
                system_status,
                instance_health,
            )
            return health_checks

        except EC2InstanceNotFoundError:
            # Re-raise specific exceptions
            raise
        except AWSError:
            # Re-raise specific exceptions
            raise
        except Exception as e:
            self._logger.error("Unexpected error during health check: %s", str(e))
            raise AWSError(f"Unexpected error during health check: {e!s}")

    def cleanup_machine_resources(self, machine: Machine) -> dict[str, Any]:
        """
        Clean up AWS resources associated with machine.

        Args:
            machine: Machine domain entity

        Returns:
            Dictionary with cleanup results

        Raises:
            ResourceCleanupError: If there's an issue cleaning up resources
            EC2InstanceNotFoundError: If the instance cannot be found
        """
        self._logger.debug("Cleaning up resources for machine: %s", machine.machine_id)

        cleanup_results = {
            "volumes": {"success": [], "failed": []},
            "network_interfaces": {"success": [], "failed": []},
        }

        try:
            # Check if instance exists using circuit breaker
            def check_instance_exists():
                """Check if EC2 instance exists in AWS."""
                return self._aws_client.ec2_client.describe_instances(
                    InstanceIds=[str(machine.machine_id)]
                )

            try:
                self._aws_client.execute_with_circuit_breaker(
                    "ec2", "describe_instances", check_instance_exists
                )
            except NetworkError as e:
                self._logger.error("Network error checking instance existence: %s", str(e))
                raise AWSError(f"Network error checking instance existence: {e!s}")
            except RateLimitError as e:
                self._logger.warning("Rate limit exceeded checking instance existence: %s", str(e))
                raise AWSError(f"Rate limit exceeded checking instance existence: {e!s}")
            except AWSError as e:
                error_code = getattr(e, "error_code", "")  # getattr: exception may lack error_code
                if error_code == "InvalidInstanceID.NotFound":
                    self._logger.error("Instance not found during cleanup: %s", machine.machine_id)
                    raise EC2InstanceNotFoundError(str(machine.machine_id))
                else:
                    self._logger.error("AWS error during cleanup: %s", str(e))
                    raise AWSError(f"AWS error during cleanup: {e!s}", error_code=error_code)

            # Detach and delete EBS volumes using circuit breaker
            try:

                def get_volumes():
                    """Get EBS volumes attached to the EC2 instance."""
                    return self._aws_client.ec2_client.describe_volumes(
                        Filters=[
                            {
                                "Name": "attachment.instance-id",
                                "Value": [str(machine.machine_id)],
                            }
                        ]
                    )

                volumes = self._aws_client.execute_with_circuit_breaker(
                    "ec2", "describe_volumes", get_volumes
                )

                for volume in volumes["Volumes"]:
                    volume_id = volume["VolumeId"]
                    try:
                        if volume["State"] == "in-use":
                            self._logger.debug(
                                "Detaching volume %s from %s",
                                volume_id,
                                machine.machine_id,
                            )

                            def detach_volume(volume_id=volume_id):
                                """Detach EBS volume from instance."""
                                return self._aws_client.ec2_client.detach_volume(VolumeId=volume_id)

                            self._aws_client.execute_with_circuit_breaker(
                                "ec2", "detach_volume", detach_volume
                            )

                            self._logger.debug("Deleting volume %s", volume_id)

                            def delete_volume(vol_id=volume_id):
                                """Delete EBS volume."""
                                return self._aws_client.ec2_client.delete_volume(VolumeId=vol_id)

                            self._aws_client.execute_with_circuit_breaker(
                                "ec2", "delete_volume", delete_volume
                            )

                            cleanup_results["volumes"]["success"].append(volume_id)
                    except AWSError as e:
                        self._logger.error("Failed to cleanup volume %s: %s", volume_id, str(e))
                        cleanup_results["volumes"]["failed"].append(
                            {"id": volume_id, "error": str(e)}
                        )
            except AWSError as e:
                self._logger.error(
                    "Error processing volumes for %s: %s", machine.machine_id, str(e)
                )
                # Continue with other resources even if volumes fail

            # Delete network interfaces using circuit breaker
            try:

                def get_network_interfaces():
                    """Get network interfaces attached to the EC2 instance."""
                    return self._aws_client.ec2_client.describe_network_interfaces(
                        Filters=[
                            {
                                "Name": "attachment.instance-id",
                                "Value": [str(machine.machine_id)],
                            }
                        ]
                    )

                nics = self._aws_client.execute_with_circuit_breaker(
                    "ec2", "describe_network_interfaces", get_network_interfaces
                )

                for nic in nics["NetworkInterfaces"]:
                    nic_id = nic["NetworkInterfaceId"]
                    try:
                        if nic["Status"] == "in-use":
                            attachment_id = nic["Attachment"]["AttachmentId"]
                            self._logger.debug(
                                "Detaching network interface %s from %s",
                                nic_id,
                                machine.machine_id,
                            )

                            def detach_network_interface(attachment_id=attachment_id):
                                """Detach network interface from instance."""
                                return self._aws_client.ec2_client.detach_network_interface(
                                    AttachmentId=attachment_id
                                )

                            self._aws_client.execute_with_circuit_breaker(
                                "ec2",
                                "detach_network_interface",
                                detach_network_interface,
                            )

                            self._logger.debug("Deleting network interface %s", nic_id)

                            def delete_network_interface(network_id=nic_id):
                                """Delete network interface."""
                                return self._aws_client.ec2_client.delete_network_interface(
                                    NetworkInterfaceId=network_id
                                )

                            self._aws_client.execute_with_circuit_breaker(
                                "ec2",
                                "delete_network_interface",
                                delete_network_interface,
                            )

                            cleanup_results["network_interfaces"]["success"].append(nic_id)
                    except AWSError as e:
                        self._logger.error(
                            "Failed to cleanup network interface %s: %s", nic_id, str(e)
                        )
                        cleanup_results["network_interfaces"]["failed"].append(
                            {"id": nic_id, "error": str(e)}
                        )
            except AWSError as e:
                self._logger.error(
                    "Error processing network interfaces for %s: %s",
                    machine.machine_id,
                    str(e),
                )
                # Continue with other resources even if network interfaces fail

            self._logger.debug("Resource cleanup completed for %s", machine.machine_id)
            return cleanup_results

        except EC2InstanceNotFoundError:
            # Re-raise specific exceptions
            raise
        except AWSError:
            # Re-raise specific exceptions
            raise
        except Exception as e:
            self._logger.error("Unexpected error during resource cleanup: %s", str(e))
            raise ResourceCleanupError(
                f"Failed to cleanup resources for {machine.machine_id}: {e!s}",
                str(machine.machine_id),
                "EC2Instance",
            )

    def get_machine_details(self, machine: Machine) -> dict[str, Any]:
        """
        Get detailed AWS information for a machine.

        Args:
            machine: Machine domain entity

        Returns:
            Dictionary with detailed AWS information

        Raises:
            EC2InstanceNotFoundError: If the instance cannot be found
            AWSError: For other AWS-related errors
        """
        self._logger.debug("Getting details for machine: %s", machine.machine_id)

        try:
            # Get instance details using circuit breaker
            def get_instance_details():
                """Get detailed EC2 instance information from AWS."""
                return self._aws_client.ec2_client.describe_instances(
                    InstanceIds=[str(machine.machine_id)]
                )

            try:
                response = self._aws_client.execute_with_circuit_breaker(
                    "ec2", "describe_instances", get_instance_details
                )

                if not response["Reservations"] or not response["Reservations"][0]["Instances"]:
                    self._logger.error("Instance not found: %s", machine.machine_id)
                    raise EC2InstanceNotFoundError(str(machine.machine_id))

                instance_info = response["Reservations"][0]["Instances"][0]

            except NetworkError as e:
                self._logger.error("Network error getting machine details: %s", str(e))
                raise AWSError(f"Network error getting machine details: {e!s}")
            except RateLimitError as e:
                self._logger.warning("Rate limit exceeded getting machine details: %s", str(e))
                raise AWSError(f"Rate limit exceeded getting machine details: {e!s}")
            except AWSError as e:
                error_code = getattr(e, "error_code", "")  # getattr: exception may lack error_code
                if error_code == "InvalidInstanceID.NotFound":
                    self._logger.error("Instance not found: %s", machine.machine_id)
                    raise EC2InstanceNotFoundError(str(machine.machine_id))
                else:
                    self._logger.error("AWS error getting machine details: %s", str(e))
                    raise AWSError(
                        f"AWS error getting machine details: {e!s}",
                        error_code=error_code,
                    )

            # Build details object
            details = {
                "aws_details": {
                    "placement": instance_info["Placement"],
                    "network": {
                        "vpc_id": instance_info["VpcId"],
                        "subnet_id": instance_info["SubnetId"],
                        "security_groups": instance_info["SecurityGroups"],
                    },
                    "block_devices": instance_info["BlockDeviceMappings"],
                    "ebs_optimized": instance_info["EbsOptimized"],
                    "monitoring": instance_info["Monitoring"],
                    "iam_instance_profile": instance_info.get("IamInstanceProfile", {}),
                    "tags": {tag["Key"]: tag["Value"] for tag in instance_info.get("Tags", [])},
                }
            }

            self._logger.debug("Successfully retrieved details for %s", machine.machine_id)
            return details

        except EC2InstanceNotFoundError:
            # Re-raise specific exceptions
            raise
        except AWSError:
            # Re-raise specific exceptions
            raise
        except Exception as e:
            self._logger.error("Unexpected error getting machine details: %s", str(e))
            raise AWSError(f"Unexpected error getting machine details: {e!s}")
