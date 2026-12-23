"""OCI-specific HostFactory aliases."""

from collections.abc import Mapping
from typing import Any

from orb.providers.oci.services.compute_capacity import resolve_compute_capacity


def capacity_attributes(template: Mapping[str, Any]) -> dict[str, list[str]]:
    """Return the whole hardware units a sized worker can advertise."""
    capacity = resolve_compute_capacity(template)
    if capacity is None:
        return {}
    result = {
        "type": ["String", capacity.architecture.upper()],
        "nram": ["Numeric", str(capacity.memory_mib)],
    }
    for key, count in (("ncpus", capacity.logical_cpus), ("ncores", capacity.physical_cores)):
        if int(count) > 0:
            result[key] = ["Numeric", str(int(count))]
    return result


class OCIFieldMapping:
    def get_mappings(self) -> dict[str, str]:
        mappings = {
            "subnetId": "subnet_ids",
            "subnetIds": "subnet_ids",
            "securityGroupIds": "security_group_ids",
            "userDataScript": "machine_bootstrap",
            "compartmentId": "compartment_id",
            "availabilityDomain": "availability_domain",
            "computeClusterId": "compute_cluster_id",
            "agentConfig": "agent_config",
            "shape": "shape",
            "shapeConfig": "shape_config",
            "ocpus": "ocpus",
            "memoryInGBs": "memory_gbs",
            "bootVolumeSizeInGBs": "boot_volume_gbs",
            "capacityType": "capacity_type",
            "fallbackToOndemand": "fallback_to_ondemand",
            "preemptiblePreserveBootVolume": "preemptible_preserve_boot_volume",
            "sshAuthorizedKeys": "ssh_authorized_keys",
            "formFactor": "form_factor",
            "cpuVendor": "cpu_vendor",
            "generation": "generation",
        }
        mappings["attributes"] = "attributes"
        generic = {"subnetId", "subnetIds", "securityGroupIds", "userDataScript", "attributes"}
        return {
            key: value if key in generic else f"provider_config.{value}"
            for key, value in mappings.items()
        }

    def apply_defaults(self, mapped: dict) -> dict:
        mapped.setdefault("max_machines", 1)
        return mapped

    def get_output_mappings(self) -> dict[str, str]:
        """No output-only HostFactory names."""
        return {}

    def derive_native_names(self, mapped: dict) -> dict:
        """No native names to derive from the canonical ones."""
        return mapped

    def derive_attributes(self, machine_type: str | None) -> dict[str, list[str]]:
        """Return an empty attributes object when a name alone cannot establish sizing."""
        return capacity_attributes({"shape": machine_type})
