"""Golden HostFactory output and native-name bridging for the provider field adapters."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from orb.infrastructure.scheduler.base.canonical_fields import machine_types_from_hostfactory
from orb.infrastructure.scheduler.hostfactory.field_mapper import HostFactoryFieldMapper
from orb.infrastructure.scheduler.hostfactory.field_mapping_registry import FieldMappingRegistry
from orb.providers.aws.scheduler.hostfactory_field_mapping import AWSFieldMapping
from orb.providers.azure.scheduler.hostfactory_field_mapping import AzureFieldMapping
from orb.providers.gcp.scheduler.hostfactory_field_mapping import GCPFieldMapping
from orb.providers.k8s.scheduler.hostfactory_field_mapping import K8sFieldMapping
from orb.providers.kubeswift.scheduler.hostfactory_field_mapping import KubeSwiftFieldMapping
from orb.providers.oci.scheduler.hostfactory_field_mapping import OCIFieldMapping

ADAPTERS = {
    "aws": AWSFieldMapping,
    "azure": AzureFieldMapping,
    "gcp": GCPFieldMapping,
    "k8s": K8sFieldMapping,
    "kubeswift": KubeSwiftFieldMapping,
    "oci": OCIFieldMapping,
}


@pytest.fixture(autouse=True)
def registered_adapters() -> Iterator[None]:
    saved = dict(FieldMappingRegistry._store)
    FieldMappingRegistry._store = {name: cls() for name, cls in ADAPTERS.items()}
    yield
    FieldMappingRegistry._store = saved


CANONICAL_INTERNAL = {
    "machine_types": {"t1": 1},
    "machine_image": "img",
    "machine_ssh_key": "key",
    "machine_bootstrap": "#!x",
    "machine_disk_size_gb": 50,
    "subnet_ids": ["s-1", "s-2"],
    "security_group_ids": ["g-1"],
}

# Internal dicts keyed by each provider's native names.
NATIVE_INTERNAL = {
    "azure": {
        "vm_size": "t1",
        "vm_sizes": {"t1": 1, "t2": 1},
        "ssh_key_name": "key",
        "custom_data": "x",
        "os_disk": {"a": 1},
        "machine_image": "img",
    },
    "gcp": {
        "machine_type": "t1",
        "source_image": "i",
        "boot_disk_size_gb": 10,
        "subnetwork": "sn",
        "machine_image": "img",
    },
    "k8s": {"command": ["a"], "args": ["b"], "machine_image": "img"},
    "oci": {
        "provider_config": {"shape": "s", "ssh_authorized_keys": "k", "boot_volume_gbs": 5},
        "subnet_ids": ["s-1"],
        "machine_image": "img",
    },
}
NATIVE_INTERNAL["kubeswift"] = NATIVE_INTERNAL["k8s"]

_GENERIC_CANONICAL_OUT = {
    "imageId": "img",
    "keyName": "key",
    "rootDeviceVolumeSize": 50,
    "vmTypes": {"t1": 1},
}
_NETWORK_OUT = {"subnetId": "s-1,s-2", "securityGroupIds": ["g-1"], "userDataScript": "#!x"}

CANONICAL_OUTPUT = {
    "aws": {**_GENERIC_CANONICAL_OUT, **_NETWORK_OUT},
    "azure": {**_GENERIC_CANONICAL_OUT, **_NETWORK_OUT},
    "gcp": {**_GENERIC_CANONICAL_OUT, "subnetId": "s-1,s-2"},
    "k8s": {**_GENERIC_CANONICAL_OUT, "userDataScript": "#!x"},
    "kubeswift": dict(_GENERIC_CANONICAL_OUT),
    "oci": {**_GENERIC_CANONICAL_OUT, **_NETWORK_OUT},
}

NATIVE_OUTPUT = {
    "azure": {
        "customData": "x",
        "imageId": "img",
        "osDisk": {"a": 1},
        "sshKeyName": "key",
        "vmSize": "t1",
        "vmSizes": {"t1": 1, "t2": 1},
    },
    "gcp": {
        "attributes": {
            "ncpus": ["Numeric", "1"],
            "nram": ["Numeric", "1024"],
            "type": ["String", "X86_64"],
        },
        "bootDiskSizeGb": 10,
        "imageId": "img",
        "sourceImage": "i",
        "subnetwork": "sn",
        "vmType": "t1",
    },
    "k8s": {"args": ["b"], "command": ["a"], "imageId": "img"},
    "kubeswift": {"args": ["b"], "command": ["a"], "imageId": "img"},
    "oci": {
        "bootVolumeSizeInGBs": 5,
        "imageId": "img",
        "shape": "s",
        "sshAuthorizedKeys": "k",
        "subnetId": "s-1",
    },
}


@pytest.mark.parametrize("provider", sorted(CANONICAL_OUTPUT))
def test_canonical_internal_dict_output(provider: str) -> None:
    out = HostFactoryFieldMapper(provider).map_output_fields(CANONICAL_INTERNAL)
    assert out == CANONICAL_OUTPUT[provider]


@pytest.mark.parametrize("provider", sorted(NATIVE_OUTPUT))
def test_native_internal_dict_output(provider: str) -> None:
    out = HostFactoryFieldMapper(provider).map_output_fields(NATIVE_INTERNAL[provider])
    assert out == NATIVE_OUTPUT[provider]


def test_azure_network_config_keeps_its_flat_names() -> None:
    internal = {"network_config": {"subnet_id": "s", "network_security_group_id": "g"}}
    out = HostFactoryFieldMapper("azure").map_output_fields(internal)
    assert out == {
        "networkConfig": {"subnet_id": "s", "network_security_group_id": "g"},
        "securityGroupIds": ["g"],
        "subnetId": "s",
    }


def test_azure_native_security_group_is_a_list_of_strings() -> None:
    internal = {"network_config": {"network_security_group_id": "g"}}
    out = HostFactoryFieldMapper("azure").map_output_fields(internal)
    assert out["securityGroupIds"] == ["g"]


def test_azure_canonical_network_wins_over_derived_network_config() -> None:
    internal = {
        "subnet_ids": ["s-1", "s-2"],
        "security_group_ids": ["g-1"],
        "network_config": {"subnet_id": "s-1", "network_security_group_id": "g-1"},
    }
    out = HostFactoryFieldMapper("azure").map_output_fields(internal)
    assert out["subnetId"] == "s-1,s-2"
    assert out["securityGroupIds"] == ["g-1"]


def test_gcp_native_machine_type_keeps_vm_type_and_attributes() -> None:
    out = HostFactoryFieldMapper("gcp").map_output_fields({"machine_type": "m"})
    assert out == {
        "vmType": "m",
        "attributes": {
            "ncpus": ["Numeric", "1"],
            "nram": ["Numeric", "1024"],
            "type": ["String", "X86_64"],
        },
    }


# Canonical -> native conversion in apply_defaults.
MACHINE_TYPE_CASES = [
    ({"t1": 1, "t2": 2}, "t1", ["t2"]),
    (["t1", "t2"], "t1", ["t2"]),
    ("t1", "t1", None),
    ({}, None, None),
    ([], None, None),
    ("", None, None),
]


@pytest.mark.parametrize(("value", "primary", "extra"), MACHINE_TYPE_CASES)
def test_azure_vm_size_from_machine_types(value, primary, extra) -> None:
    mapped = AzureFieldMapping().apply_defaults({"machine_types": value})
    assert mapped.get("vm_size") == primary
    assert mapped.get("vm_sizes") == extra


@pytest.mark.parametrize(("value", "primary", "extra"), MACHINE_TYPE_CASES)
def test_gcp_machine_type_from_machine_types(value, primary, extra) -> None:
    mapped = GCPFieldMapping().apply_defaults({"machine_types": value})
    assert mapped.get("machine_type") == primary


def test_native_values_are_not_overwritten() -> None:
    azure = AzureFieldMapping().apply_defaults(
        {
            "machine_types": {"t1": 1},
            "vm_size": "native",
            "machine_ssh_key": "canon",
            "ssh_key_name": "native-key",
            "network_config": {"subnet_id": "native-subnet"},
            "subnet_ids": ["s-1"],
        }
    )
    assert azure["vm_size"] == "native"
    assert azure["ssh_key_name"] == "native-key"
    assert azure["network_config"] == {"subnet_id": "native-subnet"}
    gcp = GCPFieldMapping().apply_defaults(
        {
            "machine_types": {"t1": 1},
            "machine_type": "native",
            "subnet_ids": ["s"],
            "subnetwork": "n",
        }
    )
    assert gcp["machine_type"] == "native"
    assert gcp["subnetwork"] == "n"


def test_azure_canonical_fields_fill_native_names() -> None:
    mapped = AzureFieldMapping().apply_defaults(dict(CANONICAL_INTERNAL))
    assert mapped["ssh_key_name"] == "key"
    assert mapped["custom_data"] == "#!x"
    assert mapped["os_disk"] == {"disk_size_gb": 50}
    assert mapped["network_config"] == {
        "subnet_id": "s-1",
        "network_security_group_id": "g-1",
    }


def test_gcp_canonical_fields_fill_native_names() -> None:
    mapped = GCPFieldMapping().apply_defaults(dict(CANONICAL_INTERNAL))
    assert mapped["source_image"] == "img"
    assert mapped["boot_disk_size_gb"] == 50
    assert mapped["subnetwork"] == "s-1"


def test_k8s_boot_script_does_not_replace_container_entrypoint() -> None:
    mapped = K8sFieldMapping().apply_defaults({"machine_bootstrap": "echo hi"})
    assert "command" not in mapped


# Stored templates keep native names and load unchanged: the stored-row path never
# remaps them, and apply_defaults only adds names that are absent.
STORED_NATIVE = {
    "azure": {
        "template_id": "t",
        "vm_size": "Standard_D4s_v5",
        "vm_sizes": ["Standard_D8s_v5"],
        "ssh_key_name": "key",
        "custom_data": "eA==",
        "network_config": {"subnet_id": "s", "network_security_group_id": "g"},
    },
    "gcp": {
        "template_id": "t",
        "machine_type": "n2-standard-4",
        "source_image": "img",
        "boot_disk_size_gb": 20,
        "subnetwork": "sn",
    },
}


_PLACEHOLDER_ATTRIBUTES = {
    "ncpus": ["Numeric", "1"],
    "nram": ["Numeric", "1024"],
    "type": ["String", "X86_64"],
}

STORED_NATIVE_OUTPUT = {
    "azure": {
        "customData": "eA==",
        "maxNumber": 1,
        "networkConfig": {"network_security_group_id": "g", "subnet_id": "s"},
        "securityGroupIds": ["g"],
        "sshKeyName": "key",
        "subnetId": "s",
        "templateId": "t",
        "vmSize": "Standard_D4s_v5",
        "vmSizes": ["Standard_D8s_v5"],
    },
    "gcp": {
        "attributes": _PLACEHOLDER_ATTRIBUTES,
        "bootDiskSizeGb": 20,
        "maxNumber": 1,
        "sourceImage": "img",
        "subnetwork": "sn",
        "templateId": "t",
        "vmType": "n2-standard-4",
    },
}


@pytest.mark.parametrize("provider", sorted(STORED_NATIVE))
def test_stored_native_template_round_trips_to_the_same_hostfactory_output(provider: str) -> None:
    stored = STORED_NATIVE[provider]
    loaded = ADAPTERS[provider]().apply_defaults(dict(stored))
    for key, value in stored.items():
        assert loaded[key] == value
    out = HostFactoryFieldMapper(provider).map_output_fields(loaded)
    assert out == STORED_NATIVE_OUTPUT[provider]


# HostFactory rows map to the canonical names and reach the native ones through
# the same steps the load path runs.
VM_TYPE_ROWS = [
    ("Standard_D4s_v5", "Standard_D4s_v5", None),
    ({"Standard_D4s_v5": 1, "Standard_D8s_v5": 1}, "Standard_D4s_v5", ["Standard_D8s_v5"]),
    (["Standard_D4s_v5", "Standard_D8s_v5"], "Standard_D4s_v5", ["Standard_D8s_v5"]),
]


@pytest.mark.parametrize(("vm_types", "primary", "extra"), VM_TYPE_ROWS)
def test_azure_hostfactory_row_reaches_native_vm_size(vm_types, primary, extra) -> None:
    key = "vmType" if isinstance(vm_types, str) else "vmTypes"
    row = {"templateId": "t", key: vm_types}
    mapped = HostFactoryFieldMapper("azure").map_input_fields(row)
    mapped.update(machine_types_from_hostfactory(row))
    native = AzureFieldMapping().apply_defaults(mapped)
    assert native["vm_size"] == primary
    assert native.get("vm_sizes") == extra


@pytest.mark.parametrize(("vm_types", "primary", "extra"), VM_TYPE_ROWS)
def test_gcp_hostfactory_row_reaches_native_machine_type(vm_types, primary, extra) -> None:
    key = "vmType" if isinstance(vm_types, str) else "vmTypes"
    row = {"templateId": "t", key: vm_types}
    mapped = HostFactoryFieldMapper("gcp").map_input_fields(row)
    mapped.update(machine_types_from_hostfactory(row))
    assert GCPFieldMapping().apply_defaults(mapped)["machine_type"] == primary


class _LegacyAdapter:
    """Adapter written before the output and native-name hooks existed."""

    def get_mappings(self) -> dict[str, str]:
        return {"legacyField": "legacy_field"}

    def apply_defaults(self, mapped: dict) -> dict:
        return mapped

    def derive_attributes(self, machine_type: str | None) -> None:
        return None


def test_adapter_without_output_or_native_name_hooks_still_works() -> None:
    from orb.infrastructure.template.provider_rules import ProviderTemplateRules

    FieldMappingRegistry._store["legacy"] = _LegacyAdapter()

    out = HostFactoryFieldMapper("legacy").map_output_fields({"legacy_field": "x"})
    assert out == {"legacyField": "x"}

    row = ProviderTemplateRules.to_internal_fields("legacy", {"legacyField": "x"})
    assert row["legacy_field"] == "x"
