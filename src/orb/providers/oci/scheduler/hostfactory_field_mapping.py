"""OCI-specific HostFactory aliases."""

from orb.providers.oci.services.compute_capacity import resolve_compute_capacity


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
        # Preserve weights so the formatter can choose vmType or vmTypes.
        # On input, vmType carries a single shape name.
        mappings["machine_types"] = "machine_types"
        mappings["vmType"] = "instance_type"
        generic = {
            "subnetId",
            "subnetIds",
            "securityGroupIds",
            "userDataScript",
            "machine_types",
            "vmType",
        }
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

    def derive_attributes(self, machine_type: str | None) -> dict[str, list[str]] | None:
        """Report fixed-shape capacity when the scheduler supplies only a name."""
        capacity = resolve_compute_capacity({"shape": machine_type})
        if capacity is None:
            return None
        return {
            "type": ["String", capacity.architecture.upper()],
            "ncpus": ["Numeric", str(int(capacity.logical_cpus))],
            "ncores": ["Numeric", str(int(capacity.physical_cores))],
            "nram": ["Numeric", str(capacity.memory_mib)],
        }
