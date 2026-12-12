"""KubeSwift template fields survive the HostFactory scheduler in both directions."""

from __future__ import annotations

from typing import Any

import pytest

from orb.infrastructure.scheduler.hostfactory.field_mapper import HostFactoryFieldMapper
from orb.infrastructure.scheduler.hostfactory.field_mapping_port import FieldMappingPort
from orb.infrastructure.scheduler.hostfactory.field_mapping_registry import FieldMappingRegistry
from orb.providers.k8s.scheduler.hostfactory_field_mapping import K8sFieldMapping
from orb.providers.kubeswift.domain.template.kubeswift_template import (
    KUBESWIFT_FIELDS,
    KubeSwiftTemplate,
)
from orb.providers.kubeswift.handlers.sandbox_handler import KubeSwiftSandboxHandler
from orb.providers.kubeswift.provider_plugin import KubeSwiftPlugin

pytestmark = pytest.mark.unit

# HostFactory spelling -> (internal field, value).
_FIELDS: dict[str, tuple[str, Any]] = {
    "pool": ("pool", "workers"),
    "cpu": ("cpu", 2),
    "memory": ("memory", "768Mi"),
    "networkMode": ("network_mode", "none"),
    "gpuProfile": ("gpu_profile", "one-gpu"),
    "gpuResourceClaim": ("gpu_resource_claim", {"resourceClaimName": "gpu"}),
    "scratchDisk": ("scratch_disk", {"blank": {"size": "10Gi"}}),
    "model": ("model", {"imageRef": "registry.example/model:1", "mountPath": "/model"}),
    "timeout": ("timeout", "1h"),
    "ttl": ("ttl", "10m"),
    "workingDir": ("working_dir", "/work"),
}


@pytest.fixture
def mapper(monkeypatch: pytest.MonkeyPatch) -> HostFactoryFieldMapper:
    """Return a mapper using the mapping the plugin registers."""
    monkeypatch.setitem(FieldMappingRegistry._store, "kubeswift", KubeSwiftPlugin().field_mapping())
    return HostFactoryFieldMapper("kubeswift")


def _load(mapper: HostFactoryFieldMapper, **fields: Any) -> KubeSwiftTemplate:
    row = {
        "templateId": "ks",
        "imageId": "alpine:3.20",
        "providerType": "kubeswift",
        "providerApi": "KubeSwiftSandbox",
        **fields,
    }
    return KubeSwiftTemplate.model_validate(mapper.map_input_fields(row))


def test_mapping_extends_the_kubernetes_one_with_every_kubeswift_field() -> None:
    mapping = KubeSwiftPlugin().field_mapping()
    assert isinstance(mapping, FieldMappingPort)
    kubernetes = K8sFieldMapping(map_user_data_script=False).get_mappings()
    assert kubernetes.items() <= mapping.get_mappings().items()
    added = mapping.get_mappings().items() - kubernetes.items()
    assert {internal for _, internal in added} == set(KUBESWIFT_FIELDS)
    assert dict(added) == {hf: internal for hf, (internal, _) in _FIELDS.items()}


def test_user_data_script_is_not_mapped(mapper: HostFactoryFieldMapper) -> None:
    """A sandbox has no cloud-init, and the validator refuses ``machine_bootstrap``."""
    mappings = KubeSwiftPlugin().field_mapping().get_mappings()
    assert "userDataScript" not in mappings
    assert "machine_bootstrap" not in mappings.values()
    template = _load(mapper, userDataScript="#!/bin/sh")
    assert template.machine_bootstrap is None
    assert not template.command


@pytest.mark.parametrize("hf_name", list(_FIELDS))
def test_both_spellings_set_the_typed_field(mapper: HostFactoryFieldMapper, hf_name: str) -> None:
    internal, value = _FIELDS[hf_name]
    expected = getattr(
        KubeSwiftTemplate.model_validate({"template_id": "ks", internal: value}), internal
    )
    assert expected is not None
    assert getattr(_load(mapper, **{hf_name: value}), internal) == expected
    assert getattr(_load(mapper, **{internal: value}), internal) == expected


@pytest.mark.parametrize(
    "example",
    KubeSwiftSandboxHandler.get_example_templates(),
    ids=lambda template: template.template_id,
)
def test_generated_example_keeps_its_kubeswift_fields(
    mapper: HostFactoryFieldMapper, example: KubeSwiftTemplate
) -> None:
    generated = mapper.format_for_generation([example.model_dump(mode="json")])[0]
    reloaded = KubeSwiftTemplate.model_validate(mapper.map_input_fields(generated))
    for name in (*KUBESWIFT_FIELDS, "machine_image", "command"):
        assert getattr(reloaded, name) == getattr(example, name), name
