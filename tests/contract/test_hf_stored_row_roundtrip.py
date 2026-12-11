"""Stored HostFactory rows through input mapping, the template model and getAvailableTemplates.

Each row is what an operator keeps in a HostFactory templates file for the
provider.  It goes through the scheduler's input mapping, the provider template
class and the template DTO, then the formatter.  The output must keep the
HostFactory AWS-contract names and the ``attributes`` object.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest

from orb.infrastructure.scheduler.hostfactory.hostfactory_strategy import (
    HostFactorySchedulerStrategy,
)
from orb.infrastructure.template.factories import TemplateDTOFactory
from tests.providers.kubeswift.unit.test_registration import _bootstrapped

_PLACEHOLDER_ATTRIBUTES = {
    "type": ["String", "X86_64"],
    "ncpus": ["Numeric", "1"],
    "nram": ["Numeric", "1024"],
}

ROWS: dict[str, dict[str, Any]] = {
    "azure": {
        "templateId": "az-1",
        "providerType": "azure",
        "providerApi": "VMSS",
        "maxNumber": 4,
        "vmType": "Standard_D2s_v3",
        "imageId": "Canonical:0001-com-ubuntu-server-jammy:22_04-lts:latest",
        "subnetId": "/subs/s/subnets/a",
        "securityGroupIds": ["/subs/s/nsg/web"],
        "keyName": "azkey",
        "userDataScript": "IyEvYmluL3NoCg==",
        "resourceGroup": "rg",
        "location": "westeurope",
    },
    "gcp": {
        "templateId": "gcp-1",
        "providerType": "gcp",
        "providerApi": "MIG",
        "maxNumber": 4,
        "vmType": "n2-standard-2",
        "imageId": "projects/p/global/images/img",
        "subnetId": "projects/p/regions/r/subnetworks/s",
        "projectId": "my-project-123",
        "region": "us-central1",
        "bootDiskSizeGb": 50,
        "bootDiskType": "pd-balanced",
    },
    "k8s": {
        "templateId": "k8s-1",
        "providerType": "k8s",
        "providerApi": "Deployment",
        "maxNumber": 4,
        "imageId": "nginx:1",
        "userDataScript": "echo hi",
    },
    "kubeswift": {
        "templateId": "ks-1",
        "providerType": "kubeswift",
        "providerApi": "KubeSwiftSandbox",
        "maxNumber": 4,
        "imageId": "alpine:3.20",
        "userDataScript": "echo hi",
    },
}

EXPECTED: dict[str, dict[str, Any]] = {
    "azure": {
        "templateId": "az-1",
        "name": "az-1",
        "providerType": "azure",
        "providerApi": "VMSS",
        "maxNumber": 4,
        "priceType": "ondemand",
        "vmTypes": {"Standard_D2s_v3": 1},
        "imageId": "Canonical:0001-com-ubuntu-server-jammy:22_04-lts:latest",
        "subnetId": "/subs/s/subnets/a",
        "securityGroupIds": ["/subs/s/nsg/web"],
        "keyName": "azkey",
        "userDataScript": "IyEvYmluL3NoCg==",
        "attributes": _PLACEHOLDER_ATTRIBUTES,
    },
    "gcp": {
        "templateId": "gcp-1",
        "name": "gcp-1",
        "providerType": "gcp",
        "providerApi": "MIG",
        "maxNumber": 4,
        "priceType": "ondemand",
        "vmTypes": {"n2-standard-2": 1},
        "imageId": "projects/p/global/images/img",
        "subnetId": "projects/p/regions/r/subnetworks/s",
        "rootDeviceVolumeSize": 50,
        "volumeType": "pd-balanced",
        "attributes": _PLACEHOLDER_ATTRIBUTES,
    },
    "k8s": {
        "templateId": "k8s-1",
        "name": "k8s-1",
        "providerType": "k8s",
        "providerApi": "Deployment",
        "maxNumber": 4,
        "priceType": "ondemand",
        "imageId": "nginx:1",
        "userDataScript": "echo hi",
        "attributes": _PLACEHOLDER_ATTRIBUTES,
    },
    "kubeswift": {
        "templateId": "ks-1",
        "name": "ks-1",
        "providerType": "kubeswift",
        "providerApi": "KubeSwiftSandbox",
        "maxNumber": 4,
        "priceType": "ondemand",
        "imageId": "alpine:3.20",
        "userDataScript": "echo hi",
        "attributes": _PLACEHOLDER_ATTRIBUTES,
    },
}


def _round_trip(provider: str, row: dict[str, Any]) -> dict[str, Any]:
    with _bootstrapped() as (_registry, template_factory):
        strategy = HostFactorySchedulerStrategy()
        with (
            patch.object(strategy, "_get_active_provider_type", return_value=provider),
            patch.object(strategy, "_get_provider_name", return_value=f"{provider}-default"),
        ):
            mapped = strategy._map_template_fields(row)
            dto = TemplateDTOFactory().from_domain(template_factory.create_template(mapped))
            return strategy.format_templates_response([dto])["templates"][0]


@pytest.mark.parametrize("provider", sorted(ROWS))
def test_stored_row_output_is_exact(provider: str) -> None:
    assert _round_trip(provider, ROWS[provider]) == EXPECTED[provider]


@pytest.mark.parametrize("provider", sorted(ROWS))
def test_stored_row_keeps_the_required_hostfactory_fields(provider: str) -> None:
    out = _round_trip(provider, ROWS[provider])
    assert out["templateId"] == ROWS[provider]["templateId"]
    assert out["maxNumber"] == 4
    assert set(out["attributes"]) >= {"type", "ncpus", "nram"}


@pytest.mark.parametrize("provider", ["azure", "gcp"])
def test_stored_row_keeps_the_aws_contract_names(provider: str) -> None:
    row = ROWS[provider]
    out = _round_trip(provider, row)
    assert out["vmTypes"] == {row["vmType"]: 1}
    assert out["imageId"] == row["imageId"]
    assert out["subnetId"] == row["subnetId"]


def test_azure_stored_row_keeps_key_name_user_data_and_a_security_group_list() -> None:
    out = _round_trip("azure", ROWS["azure"])
    assert out["keyName"] == "azkey"
    assert out["userDataScript"] == "IyEvYmluL3NoCg=="
    assert out["securityGroupIds"] == ["/subs/s/nsg/web"]
