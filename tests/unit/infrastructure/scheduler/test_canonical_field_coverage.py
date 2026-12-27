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

# EXPECTED[provider][concept]: the canonical internal name the provider resolves the
# concept to, or None when the provider has no such concept.
_CANONICAL_ALL = dict(CANONICAL_FIELDS)
EXPECTED: dict[str, dict[str, str | None]] = {
    "aws": dict(_CANONICAL_ALL),
    "azure": dict(_CANONICAL_ALL),
    "gcp": {
        **_CANONICAL_ALL,
        "ssh_key": None,
        "boot_script": None,
        "security_groups": None,
    },
    "k8s": {
        **{concept: None for concept in _CANONICAL_ALL},
        "image": "machine_image",
        "boot_script": "machine_bootstrap",
    },
    # A SwiftSandbox has no cloud-init: its boot command is the image's command.
    "kubeswift": {
        **{concept: None for concept in _CANONICAL_ALL},
        "image": "machine_image",
        "boot_script": "command",
    },
    # OCI's shape, SSH keys and boot volume size stay provider-specific: they are
    # shape-dependent OCI settings, held under ``provider_config``.
    "oci": {
        **_CANONICAL_ALL,
        "machine_type": "provider_config.shape",
        "ssh_key": "provider_config.ssh_authorized_keys",
        "disk_size": "provider_config.boot_volume_gbs",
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
