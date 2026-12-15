"""Stored HostFactory rows through the real template loader and getAvailableTemplates.

The rows of ``test_hf_stored_row_roundtrip`` are mapped by the HostFactory
strategy, then converted by the template configuration manager, which applies
the provider rules.  A row the rules reject is skipped, so a row missing from
the result never reaches getAvailableTemplates.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from orb.infrastructure.scheduler.hostfactory.hostfactory_strategy import (
    HostFactorySchedulerStrategy,
)
from orb.infrastructure.template.provider_rules import ProviderTemplateRules
from tests.contract.test_hf_stored_row_roundtrip import ROWS
from tests.providers.kubeswift.unit.test_registration import _bootstrapped
from tests.unit.infrastructure.template.test_shipped_templates_pass_provider_rules import (
    GCP_CONFIG,
    _instance,
    _make_manager,
)

INSTANCES = {
    "azure": _instance("azure-1", "azure"),
    "gcp": _instance("gcp-1", "gcp", GCP_CONFIG),
    "kubeswift": _instance("kubeswift-1", "kubeswift"),
    "k8s": _instance("k8s-1", "k8s"),
}


# What ``templates generate`` and IBM HostFactory write into every stored row.
_STORED_ATTRIBUTES = {
    "type": ["String", "X86_64"],
    "ncpus": ["Numeric", "1"],
    "nram": ["Numeric", "1024"],
}


def _load(provider: str, row: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], Any]:
    """The mapped row, the templates getAvailableTemplates lists, and the manager."""
    with _bootstrapped() as (registry, _factory):
        manager = _make_manager(registry)
        instances = [INSTANCES[provider]]
        manager.config_manager.get_provider_config = lambda: SimpleNamespace(  # type: ignore[method-assign]
            providers=instances, get_active_providers=lambda: instances
        )
        manager.template_factory = _factory
        strategy = HostFactorySchedulerStrategy()
        with (
            patch.object(strategy, "_get_active_provider_type", return_value=provider),
            patch.object(strategy, "_get_provider_name", return_value=INSTANCES[provider].name),
        ):
            mapped = strategy._map_template_fields(row)
            loaded = manager._convert_template_dicts([dict(mapped)])
            listed = strategy.format_templates_response(loaded)["templates"] if loaded else []
        rules = ProviderTemplateRules(registry, manager.config_manager, manager.logger)
        create_errors = rules.errors(row, allow_single_instance=False)
        return mapped, listed, (manager, create_errors)


@pytest.mark.parametrize("provider", ["azure", "gcp"])
def test_azure_and_gcp_rows_load_and_are_listed_with_the_hostfactory_shape(provider: str) -> None:
    row = {**ROWS[provider], "attributes": _STORED_ATTRIBUTES}
    _mapped, listed, (manager, _errors) = _load(provider, row)
    assert manager._rejections == {}
    assert len(listed) == 1
    out = listed[0]
    assert out["templateId"] == row["templateId"]
    assert out["maxNumber"] == 4
    assert out["vmTypes"] == {row["vmType"]: 1}
    assert out["imageId"] == row["imageId"]
    assert out["subnetId"] == row["subnetId"]
    assert set(out["attributes"]) >= {"type", "ncpus", "nram"}


def test_azure_row_lists_key_name_user_data_and_security_group_list() -> None:
    _mapped, listed, _ = _load("azure", ROWS["azure"])
    assert listed[0]["keyName"] == "azkey"
    assert listed[0]["userDataScript"] == "IyEvYmluL3NoCg=="
    assert listed[0]["securityGroupIds"] == ["/subs/s/nsg/web"]


def test_kubeswift_row_with_user_data_script_loads_and_creates_with_the_field_dropped() -> None:
    mapped, listed, (manager, create_errors) = _load("kubeswift", ROWS["kubeswift"])
    assert manager._rejections == {}
    assert [t["templateId"] for t in listed] == ["ks-1"]
    assert "machine_bootstrap" not in mapped
    assert create_errors == []


def test_k8s_row_keeps_user_data_script() -> None:
    mapped, listed, _ = _load("k8s", ROWS["k8s"])
    assert mapped["machine_bootstrap"] == "echo hi"
    assert listed[0]["userDataScript"] == "echo hi"


_SIZED_ATTRIBUTES = {
    "type": ["String", "X86_64"],
    "ncpus": ["Numeric", "8"],
    "nram": ["Numeric", "32768"],
}


@pytest.mark.parametrize("provider", ["azure", "gcp"])
def test_stored_attributes_are_listed_as_written(provider: str) -> None:
    row = {**ROWS[provider], "attributes": _SIZED_ATTRIBUTES}
    _mapped, listed, _ = _load(provider, row)
    assert listed[0]["attributes"] == _SIZED_ATTRIBUTES


@pytest.mark.parametrize("provider", ["azure", "gcp"])
def test_row_without_attributes_gets_the_placeholder(provider: str) -> None:
    _mapped, listed, _ = _load(provider, ROWS[provider])
    assert listed[0]["attributes"] == _STORED_ATTRIBUTES
