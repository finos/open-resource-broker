"""GCP field mapping for HostFactory templates."""

from __future__ import annotations

from orb.infrastructure.scheduler.base.canonical_fields import machine_type_names


class GCPFieldMapping:
    """Map GCP HostFactory fields to the GCP template contract."""

    _MAPPINGS = {
        "subnetId": "subnet_ids",
        "subnetIds": "subnet_ids",
        "projectId": "project_id",
        "region": "region",
        "zones": "zones",
        "migScope": "mig_scope",
        "network": "network",
        "subnetwork": "subnetwork",
        "serviceAccountEmail": "service_account_email",
        "serviceAccountScopes": "service_account_scopes",
        "networkTags": "network_tags",
        "labels": "labels",
        "sourceImage": "source_image",
        "sourceImageFamily": "source_image_family",
        "sourceImageProject": "source_image_project",
        "bootDiskType": "boot_disk_type",
        "bootDiskSizeGb": "boot_disk_size_gb",
        "migName": "mig_name",
        "instanceTemplateNamePrefix": "instance_template_name_prefix",
    }

    def get_mappings(self) -> dict[str, str]:
        """Return GCP-specific HostFactory field mappings."""
        return dict(self._MAPPINGS)

    def get_output_mappings(self) -> dict[str, str]:
        """Internal-to-HostFactory names emitted for native GCP fields."""
        return {"machine_type": "vmType"}

    def apply_defaults(self, mapped: dict) -> dict:
        """Default a HostFactory template to one machine."""
        mapped.setdefault("max_machines", 1)
        return self.derive_native_names(mapped)

    @staticmethod
    def derive_native_names(mapped: dict) -> dict:
        """Derive the native names the GCP template reads from the canonical ones."""
        names = machine_type_names(mapped.get("machine_types"))
        if names and not mapped.get("machine_type"):
            mapped["machine_type"] = names[0]
        if mapped.get("machine_image"):
            mapped.setdefault("source_image", mapped["machine_image"])
        if mapped.get("machine_disk_size_gb") is not None:
            mapped.setdefault("boot_disk_size_gb", mapped["machine_disk_size_gb"])
        if mapped.get("subnet_ids"):
            mapped.setdefault("subnetwork", mapped["subnet_ids"][0])
        return mapped

    def derive_attributes(self, machine_type: str | None) -> None:
        """GCP machine type names alone do not provide CPU and RAM attributes."""
        return None
