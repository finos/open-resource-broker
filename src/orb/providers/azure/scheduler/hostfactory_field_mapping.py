"""Azure implementation of ``FieldMappingPort`` for the HostFactory scheduler."""

from __future__ import annotations

from orb.infrastructure.scheduler.base.canonical_fields import machine_type_names
from orb.infrastructure.scheduler.hostfactory.field_mapping_port import FieldMappingPort


class AzureFieldMapping:
    """Azure-specific field-mapping adapter for the HostFactory scheduler."""

    _PROVIDER_MAPPINGS: dict[str, str] = {
        # Canonical network names; ``apply_defaults`` fills the native
        # ``network_config`` from them.
        "subnetId": "subnet_ids",
        "subnetIds": "subnet_ids",
        "securityGroupIds": "security_group_ids",
        "userDataScript": "machine_bootstrap",
        # Azure resource targeting.
        "resourceGroup": "resource_group",
        "subscriptionId": "subscription_id",
        # Azure VMSS / compute configuration.
        "vmSize": "vm_size",
        "vmSizes": "vm_sizes",
        "vmSizePreferences": "vm_size_preferences",
        "vmssName": "vmss_name",
        "orchestrationMode": "orchestration_mode",
        "platformFaultDomainCount": "platform_fault_domain_count",
        "singlePlacementGroup": "single_placement_group",
        # Azure pricing / placement.
        "evictionPolicy": "eviction_policy",
        "billingProfileMaxPrice": "billing_profile_max_price",
        "spotPercentage": "spot_percentage",
        "baseRegularPriorityCount": "base_regular_priority_count",
        "vmssAllocationStrategy": "vmss_allocation_strategy",
        "spotRestoreEnabled": "spot_restore_enabled",
        "spotRestoreTimeout": "spot_restore_timeout",
        "zoneBalance": "zone_balance",
        "proximityPlacementGroupId": "proximity_placement_group_id",
        "capacityReservationGroupId": "capacity_reservation_group_id",
        # Azure storage / network / security.
        "osDisk": "os_disk",
        "dataDisks": "data_disks",
        "networkConfig": "network_config",
        "securityType": "security_type",
        "secureBootEnabled": "secure_boot_enabled",
        "vtpmEnabled": "vtpm_enabled",
        "encryptionAtHost": "encryption_at_host",
        "diskEncryptionSetId": "disk_encryption_set_id",
        # Azure identity / bootstrap.
        "adminUsername": "admin_username",
        "sshKeyName": "ssh_key_name",
        "sshPublicKeys": "ssh_public_keys",
        "userAssignedIdentityIds": "user_assigned_identity_ids",
        "systemAssignedIdentity": "system_assigned_identity",
        "customData": "custom_data",
        "extensionProfile": "extension_profile",
        "upgradePolicyMode": "upgrade_policy_mode",
        # Azure native spec / metadata.
        "providerApiSpec": "provider_api_spec",
        "providerApiSpecFile": "provider_api_spec_file",
        "nodeAttributes": "node_attributes",
        # Azure CycleCloud.
        "clusterName": "cluster_name",
        "nodeArray": "node_array",
    }

    def get_mappings(self) -> dict[str, str]:
        """Return Azure-specific HF-field to internal-field name entries."""
        return dict(self._PROVIDER_MAPPINGS)

    def get_output_mappings(self) -> dict[str, str]:
        """Internal-to-HostFactory names emitted for the native ``network_config``."""
        return {
            "network_config.subnet_id": "subnetId",
            "network_config.network_security_group_id": "securityGroupIds",
        }

    def apply_defaults(self, mapped: dict) -> dict:
        """Apply Azure-specific defaults after field mapping."""
        mapped.setdefault("max_instances", 1)
        return self.derive_native_names(mapped)

    @staticmethod
    def derive_native_names(mapped: dict) -> dict:
        """Derive the native Azure fields the provider reads from canonical names.

        Native values already present are never overwritten.
        """
        names = machine_type_names(mapped.get("machine_types"))
        if names and not isinstance(mapped["machine_types"], dict):
            # The template model holds machine types as a ``{name: weight}`` dict.
            mapped["machine_types"] = {name: 1 for name in names}
        if names and not mapped.get("vm_size"):
            mapped["vm_size"] = names[0]
            # Azure ``vm_sizes`` lists additional candidates, never the primary size.
            if not mapped.get("vm_sizes") and len(names) > 1:
                mapped["vm_sizes"] = names[1:]
        if mapped.get("machine_ssh_key"):
            mapped.setdefault("ssh_key_name", mapped["machine_ssh_key"])
        if mapped.get("machine_bootstrap"):
            mapped.setdefault("custom_data", mapped["machine_bootstrap"])
        if mapped.get("machine_disk_size_gb") and not mapped.get("os_disk"):
            mapped["os_disk"] = {"disk_size_gb": mapped["machine_disk_size_gb"]}
        network = mapped.get("network_config")
        if network is None:
            network = {}
        if isinstance(network, dict):
            network = dict(network)
            if mapped.get("subnet_ids"):
                network.setdefault("subnet_id", mapped["subnet_ids"][0])
            if mapped.get("security_group_ids"):
                network.setdefault("network_security_group_id", mapped["security_group_ids"][0])
            if network:
                mapped["network_config"] = network
        return mapped

    def derive_attributes(self, machine_type: str | None) -> dict[str, list[str]] | None:
        """Azure does not derive cpu/ram from VM size names in HostFactory output."""
        return None


_: FieldMappingPort = AzureFieldMapping()
