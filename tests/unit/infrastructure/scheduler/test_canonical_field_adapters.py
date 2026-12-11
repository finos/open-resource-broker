"""Golden HostFactory output and native-name bridging for the provider field adapters."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from orb.infrastructure.scheduler.hostfactory.field_mapper import HostFactoryFieldMapper
from orb.infrastructure.scheduler.hostfactory.field_mapping_registry import FieldMappingRegistry
from orb.providers.aws.scheduler.hostfactory_field_mapping import AWSFieldMapping
from orb.providers.azure.scheduler.hostfactory_field_mapping import AzureFieldMapping
from orb.providers.gcp.scheduler.hostfactory_field_mapping import GCPFieldMapping
from orb.providers.k8s.scheduler.hostfactory_field_mapping import K8sFieldMapping
from orb.providers.oci.scheduler.hostfactory_field_mapping import OCIFieldMapping

ADAPTERS = {
    "aws": AWSFieldMapping,
    "azure": AzureFieldMapping,
    "gcp": GCPFieldMapping,
    "k8s": K8sFieldMapping,
    "kubeswift": K8sFieldMapping,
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
    "kubeswift": {**_GENERIC_CANONICAL_OUT, "userDataScript": "#!x"},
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
    # GCP's native machine_type is now reached through machineType; vmType is the
    # canonical machine_types name.
    "gcp": {
        "bootDiskSizeGb": 10,
        "imageId": "img",
        "machineType": "t1",
        "sourceImage": "i",
        "subnetwork": "sn",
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


def test_azure_network_config_is_emitted_as_a_block() -> None:
    internal = {"network_config": {"subnet_id": "s", "network_security_group_id": "g"}}
    out = HostFactoryFieldMapper("azure").map_output_fields(internal)
    assert out == {"networkConfig": {"subnet_id": "s", "network_security_group_id": "g"}}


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


def test_k8s_boot_script_becomes_container_command() -> None:
    mapped = K8sFieldMapping().apply_defaults({"machine_bootstrap": "echo hi"})
    assert mapped["command"] == ["/bin/sh", "-c", "echo hi"]
    explicit = K8sFieldMapping().apply_defaults({"machine_bootstrap": "x", "command": ["run"]})
    assert explicit["command"] == ["run"]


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


@pytest.mark.parametrize("provider", sorted(STORED_NATIVE))
def test_stored_native_template_loads_unchanged(provider: str) -> None:
    stored = STORED_NATIVE[provider]
    adapter = ADAPTERS[provider]()
    loaded = adapter.apply_defaults(dict(stored))
    for key, value in stored.items():
        assert loaded[key] == value
