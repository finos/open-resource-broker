"""Minimal machine payload built from raw EC2 instance data."""

from datetime import datetime
from typing import Any


def build_fallback_machine_payload(
    inst: dict[str, Any], resource_id: str, aws_client: Any, provider_api: str = ""
) -> dict[str, Any]:
    """Construct minimal machine payload when machine adapter is unavailable."""
    state = inst.get("State")
    status = state.get("Name") if isinstance(state, dict) else state

    launch_time = inst.get("LaunchTime")
    if isinstance(launch_time, datetime):
        launch_time = launch_time.isoformat()

    instance_type = inst.get("InstanceType", "")
    az = (inst.get("Placement") or {}).get("AvailabilityZone")

    # Derive vcpus, availability_zone, region into provider_data (provider-owned fields)
    from orb.providers.aws.utilities.ec2.instances import derive_cpu_ram_from_instance_type

    try:
        vcpus_str, _ = derive_cpu_ram_from_instance_type(instance_type)
        vcpus = int(vcpus_str)
    except (ValueError, TypeError):
        vcpus = 0

    fallback_provider_data: dict[str, Any] = {
        "cloud_host_id": inst.get("InstanceId"),
        "vcpus": vcpus,
        "region": az[:-1] if az else aws_client.region_name,
    }
    if az:
        fallback_provider_data["availability_zone"] = az

    return {
        "instance_id": inst.get("InstanceId"),
        "resource_id": resource_id,
        "status": status,
        "private_ip": inst.get("PrivateIpAddress"),
        "public_ip": inst.get("PublicIpAddress"),
        "launch_time": launch_time,
        "instance_type": instance_type,
        "image_id": inst.get("ImageId"),
        "subnet_id": inst.get("SubnetId"),
        "security_group_ids": [sg["GroupId"] for sg in inst.get("SecurityGroups", [])],
        "vpc_id": inst.get("VpcId"),
        "tags": {},
        "price_type": None,
        "provider_api": provider_api,
        "name": inst.get("InstanceId", inst.get("instance_id", "")),
        "status_reason": None,
        "provider_data": fallback_provider_data,
        "metadata": {},
    }
