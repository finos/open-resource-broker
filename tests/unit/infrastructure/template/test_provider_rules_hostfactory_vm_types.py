"""HostFactory rows validate under the provider rules for every vmType shape."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from orb.infrastructure.scheduler.hostfactory.field_mapping_registry import FieldMappingRegistry
from orb.infrastructure.template.provider_rules import ProviderTemplateRules
from orb.providers.azure.scheduler.hostfactory_field_mapping import AzureFieldMapping
from orb.providers.gcp.scheduler.hostfactory_field_mapping import GCPFieldMapping
from tests.providers.contract.fresh_registry import freshly_registered_providers

INSTANCES = [
    SimpleNamespace(name="azure-1", type="azure", enabled=True, config={}),
    SimpleNamespace(
        name="gcp-1",
        type="gcp",
        enabled=True,
        config={
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "zones": ["us-central1-a"],
        },
    ),
]

AZURE_ROW: dict[str, Any] = {
    "templateId": "azure-hf",
    "providerType": "azure",
    "providerApi": "VMSS",
    "providerName": "azure-1",
    "resourceGroup": "rg-test",
    "location": "eastus",
    "sshKeyName": "my-ssh-key",
    "image": {
        "publisher": "Canonical",
        "offer": "0001-com-ubuntu-server-jammy",
        "sku": "22_04-lts-gen2",
        "version": "latest",
    },
    "maxNumber": 2,
}
GCP_ROW: dict[str, Any] = {
    "templateId": "gcp-hf",
    "providerType": "gcp",
    "providerApi": "MIG",
    "providerName": "gcp-1",
    "projectId": "orb-example-12345",
    "region": "us-central1",
    "zones": ["us-central1-a", "us-central1-b"],
    "sourceImageFamily": "debian-12",
    "sourceImageProject": "debian-cloud",
    "maxNumber": 2,
}


@pytest.fixture(scope="module")
def rules():
    config_manager = MagicMock()
    config_manager.get_provider_config.return_value = SimpleNamespace(providers=INSTANCES)
    saved = dict(FieldMappingRegistry._store)
    FieldMappingRegistry._store = {"azure": AzureFieldMapping(), "gcp": GCPFieldMapping()}
    try:
        with freshly_registered_providers() as registry:
            yield ProviderTemplateRules(registry, config_manager, MagicMock())
    finally:
        FieldMappingRegistry._store = saved


@pytest.mark.parametrize(
    "vm_type",
    [
        {"vmType": "Standard_D4s_v5"},
        {"vmTypes": {"Standard_D4s_v5": 1}},
        {"vmTypes": ["Standard_D4s_v5"]},
    ],
    ids=["string", "dict", "list"],
)
def test_azure_row_validates(rules, vm_type) -> None:
    assert rules.errors({**AZURE_ROW, **vm_type}, allow_single_instance=False) == []


@pytest.mark.parametrize(
    "vm_type",
    [
        {"vmType": "e2-standard-4"},
        {"vmTypes": {"e2-standard-4": 1}},
    ],
    ids=["string", "dict"],
)
def test_gcp_row_validates(rules, vm_type) -> None:
    assert rules.errors({**GCP_ROW, **vm_type}, allow_single_instance=False) == []


def test_azure_row_without_a_vm_type_is_still_rejected(rules) -> None:
    assert rules.errors(dict(AZURE_ROW), allow_single_instance=False)


def test_stored_native_azure_row_validates(rules) -> None:
    row = {
        "template_id": "azure-native",
        "provider_type": "azure",
        "provider_api": "VMSS",
        "provider_name": "azure-1",
        "resource_group": "rg-test",
        "location": "eastus",
        "vm_size": "Standard_D4s_v5",
        "ssh_key_name": "my-ssh-key",
        "image": AZURE_ROW["image"],
        "network_config": {"subnet_id": "s", "network_security_group_id": "g"},
    }
    assert rules.errors(row, allow_single_instance=False) == []
