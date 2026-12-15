"""Each provider's HostFactory table must resolve the concepts it supports, and only those."""

from __future__ import annotations

from pathlib import Path

import pytest

from orb.infrastructure.scheduler.base.canonical_fields import CANONICAL_FIELDS
from orb.infrastructure.scheduler.hostfactory.field_mappings import HostFactoryFieldMappings
from orb.providers.aws.scheduler.hostfactory_field_mapping import AWSFieldMapping
from orb.providers.azure.scheduler.hostfactory_field_mapping import AzureFieldMapping
from orb.providers.gcp.scheduler.hostfactory_field_mapping import GCPFieldMapping
from orb.providers.k8s.scheduler.hostfactory_field_mapping import K8sFieldMapping
from orb.providers.kubeswift.scheduler.hostfactory_field_mapping import KubeSwiftFieldMapping
from orb.providers.oci.scheduler.hostfactory_field_mapping import OCIFieldMapping

PROVIDERS_DIR = Path(__file__).resolve().parents[4] / "src/orb/providers"

ADAPTERS = {
    "aws": AWSFieldMapping,
    "azure": AzureFieldMapping,
    "gcp": GCPFieldMapping,
    "k8s": K8sFieldMapping,
    "kubeswift": KubeSwiftFieldMapping,
    "oci": OCIFieldMapping,
}

# EXPECTED[provider][concept]: the internal name the provider resolves the concept to,
# or None when the provider has no such concept. Canonical names are used where the
# provider already resolves to them; otherwise the provider's own name is pinned.
EXPECTED: dict[str, dict[str, str | None]] = {
    "aws": {
        "machine_type": "machine_types",
        "image": "machine_image",
        "ssh_key": "machine_ssh_key",
        "boot_script": "machine_bootstrap",
        "disk_size": "machine_disk_size_gb",
        "subnets": "subnet_ids",
        "security_groups": "security_group_ids",
    },
    "azure": {
        "machine_type": "vm_size",
        "image": "machine_image",
        "ssh_key": "ssh_key_name",
        "boot_script": "custom_data",
        "disk_size": "os_disk",
        "subnets": "network_config.subnet_id",
        "security_groups": "network_config.network_security_group_id",
    },
    "gcp": {
        "machine_type": "machine_type",
        "image": "source_image",
        "ssh_key": None,
        "boot_script": None,
        "disk_size": "boot_disk_size_gb",
        "subnets": "subnetwork",
        "security_groups": None,
    },
    "k8s": {
        "machine_type": None,
        "image": "machine_image",
        "ssh_key": None,
        "boot_script": "command",
        "disk_size": None,
        "subnets": None,
        "security_groups": None,
    },
    "kubeswift": {
        "machine_type": None,
        "image": "machine_image",
        "ssh_key": None,
        "boot_script": "command",
        "disk_size": None,
        "subnets": None,
        "security_groups": None,
    },
    "oci": {
        "machine_type": "provider_config.shape",
        "image": "machine_image",
        "ssh_key": "provider_config.ssh_authorized_keys",
        "boot_script": "machine_bootstrap",
        "disk_size": "provider_config.boot_volume_gbs",
        "subnets": "subnet_ids",
        "security_groups": "security_group_ids",
    },
}

GENERIC = HostFactoryFieldMappings.MAPPINGS["generic"]

SUPPORTED = [
    (provider, concept, target)
    for provider, cells in EXPECTED.items()
    for concept, target in cells.items()
    if target is not None
]
UNSUPPORTED = [
    (provider, concept)
    for provider, cells in EXPECTED.items()
    for concept, target in cells.items()
    if target is None
]


def test_canonical_fields_cover_every_concept() -> None:
    for provider, cells in EXPECTED.items():
        assert set(cells) == set(CANONICAL_FIELDS), provider


def test_matrix_lists_every_in_tree_provider() -> None:
    shipped = {
        path.parents[1].name
        for path in PROVIDERS_DIR.glob("*/scheduler/hostfactory_field_mapping.py")
    }
    assert set(EXPECTED) == set(ADAPTERS) == shipped


@pytest.mark.parametrize(("provider", "concept", "target"), SUPPORTED)
def test_supported_concept_resolves(provider: str, concept: str, target: str) -> None:
    effective = set({**GENERIC, **ADAPTERS[provider]().get_mappings()}.values())
    assert target in effective, f"{provider}: {concept} should resolve to {target!r}"


@pytest.mark.parametrize(("provider", "concept"), UNSUPPORTED)
def test_unsupported_concept_stays_unmapped(provider: str, concept: str) -> None:
    forbidden = {CANONICAL_FIELDS[concept]}
    for name, cells in EXPECTED.items():
        other = cells[concept]
        if name != provider and other is not None:
            forbidden.add(other)
    present = forbidden & set(ADAPTERS[provider]().get_mappings().values())
    assert not present, f"{provider} has no {concept} but maps to {sorted(present)}"


def test_k8s_boot_script_also_maps_args() -> None:
    assert "args" in K8sFieldMapping().get_mappings().values()
