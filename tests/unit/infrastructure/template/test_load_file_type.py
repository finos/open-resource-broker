"""Rows that name no provider are judged by the provider type of the file they sit in."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from orb.infrastructure.scheduler.default.default_strategy import DefaultSchedulerStrategy
from orb.infrastructure.scheduler.hostfactory.hostfactory_strategy import (
    HostFactorySchedulerStrategy,
)
from orb.infrastructure.scheduler.slurm.slurm_strategy import SlurmSchedulerStrategy
from orb.infrastructure.template.configuration_manager import TemplateConfigurationManager
from orb.infrastructure.template.provider_rules import ProviderTemplateRules
from orb.infrastructure.template.row_loader import load_rows
from tests.unit.infrastructure.template.test_shipped_templates_pass_provider_rules import (
    GCP_CONFIG,
    _azure_examples,
    _gcp_examples,
    _instance,
    _k8s_rows,
    _make_manager,
    _oci_rows,
    registry,  # noqa: F401  (fixture)
)

NAMING_KEYS = ("provider_type", "providerType", "provider_api", "providerApi")
NAME_KEYS = ("provider_name", "providerName")


def _bare(row: dict[str, Any], template_id: str, **change: Any) -> dict[str, Any]:
    """``row`` with nothing that names its provider."""
    out = {k: v for k, v in row.items() if k not in NAMING_KEYS + NAME_KEYS}
    return {**out, "template_id": template_id, **change}


def _set_instances(manager: TemplateConfigurationManager, instances: list[Any]) -> None:
    manager.config_manager.get_provider_config.return_value = SimpleNamespace(
        providers=instances, get_active_providers=lambda: instances
    )


def _judge(manager, row: dict[str, Any], file_type: str | None) -> list[str]:
    rules = ProviderTemplateRules(manager._registry, manager.config_manager, MagicMock())
    return rules.load_errors(row, {}, file_type)


@pytest.fixture
def manager(registry):  # noqa: F811
    return _make_manager(registry)


@pytest.fixture
def prod_manager(registry):  # noqa: F811
    from orb.providers.k8s.domain.template.k8s_template_aggregate import K8sTemplate
    from orb.providers.oci.domain.template import OCITemplate

    return _make_manager(registry, ("k8s", K8sTemplate), ("oci", OCITemplate))


# k8s and OCI rows with no provider type, API or name.


def test_k8s_row_without_type_is_judged_by_its_k8s_file(prod_manager) -> None:
    row = _bare(_k8s_rows()[0], "bare-k8s", namespace="Bad_NS")
    assert prod_manager._convert_template_dicts([row], file_types={"bare-k8s": "k8s"}) == []
    assert "DNS-1123" in prod_manager._rejections["bare-k8s"].reason


def test_oci_row_without_type_is_judged_by_its_oci_file(manager) -> None:
    row = _bare(_oci_rows()[0], "bare-oci", capacity_type="spot")
    assert manager._convert_template_dicts([row], file_types={"bare-oci": "oci"}) == []
    assert "capacity_type" in manager._rejections["bare-oci"].reason


def test_same_rows_in_the_generic_file_are_not_judged(prod_manager, manager) -> None:
    k8s = _bare(_k8s_rows()[0], "bare-k8s", namespace="Bad_NS")
    assert [t.template_id for t in prod_manager._convert_template_dicts([k8s])] == ["bare-k8s"]
    oci = _bare(_oci_rows()[0], "bare-oci", capacity_type="spot")
    assert [t.template_id for t in manager._convert_template_dicts([oci])] == ["bare-oci"]


def test_row_is_not_changed_by_the_file_type(prod_manager) -> None:
    row = _bare(_k8s_rows()[0], "bare-k8s")
    loaded = prod_manager._convert_template_dicts([row], file_types={"bare-k8s": "k8s"})
    assert not set(NAMING_KEYS) & set(row)
    assert loaded[0].provider_type is None


def test_row_survives_the_active_provider_filter_when_its_type_is_inactive(prod_manager) -> None:
    prod_manager._get_active_provider_type = lambda: "aws"  # type: ignore[method-assign]
    row = _bare(_k8s_rows()[0], "bare-k8s")
    assert prod_manager._filter_templates_by_active_providers([row]) == [row]


def test_a_declared_api_wins_over_the_file_type(manager) -> None:
    row = _bare(_azure_examples()[0], "vmss-in-k8s-file", providerApi="VMSS")
    row["location"], row["region"] = "eastus", "westus"
    assert "conflicting" in "".join(_judge(manager, row, "k8s"))


def test_a_declared_type_wins_over_the_file_type(manager) -> None:
    row = {**_bare(_azure_examples()[0], "azure-in-k8s-file"), "provider_type": "azure"}
    row["location"], row["region"] = "eastus", "westus"
    assert "conflicting" in "".join(_judge(manager, row, "k8s"))


def test_a_name_selecting_an_azure_instance_wins_over_the_file_type(manager) -> None:
    row = _bare(_azure_examples()[0], "named", provider_name="azure-1")
    row["location"], row["region"] = "eastus", "westus"
    assert "conflicting" in "".join(_judge(manager, row, "k8s"))


def test_a_name_selecting_a_k8s_instance_is_judged_by_k8s_not_the_file_type(manager) -> None:
    _set_instances(manager, [_instance("k8s-1", "k8s"), _instance("azure-1", "azure")])
    row = _bare(_azure_examples()[0], "named-k8s", provider_name="k8s-1")
    row["location"], row["region"] = "eastus", "westus"
    errors = "".join(_judge(manager, row, "azure"))
    assert "conflicting" not in errors
    assert "machine_image" in errors


@pytest.mark.parametrize(
    ("file_type", "bad"), [("k8s", {"namespace": "Bad_NS"}), ("oci", {"capacity_type": "spot"})]
)
def test_a_name_selecting_an_instance_of_the_file_type_is_judged_by_it(
    prod_manager, file_type, bad
) -> None:
    _set_instances(prod_manager, [_instance("inst-1", file_type)])
    base = _k8s_rows()[0] if file_type == "k8s" else _oci_rows()[0]
    row = _bare(base, "named", provider_name="inst-1", **bad)
    assert _judge(prod_manager, row, file_type)
    assert _judge(prod_manager, _bare(base, "bare", **bad), file_type)


@pytest.mark.parametrize(
    ("type_", "bad"), [("k8s", {"namespace": "Bad_NS"}), ("oci", {"capacity_type": "spot"})]
)
@pytest.mark.parametrize("file_type", [None, "aws"])
def test_a_name_selecting_a_k8s_or_oci_instance_is_judged_in_the_shared_file(
    prod_manager, type_, bad, file_type
) -> None:
    _set_instances(prod_manager, [_instance("inst-1", type_)])
    base = _k8s_rows()[0] if type_ == "k8s" else _oci_rows()[0]
    row = _bare(base, "named", provider_name="inst-1", **bad)
    assert _judge(prod_manager, row, file_type)
    assert prod_manager._convert_template_dicts([row]) == []
    assert _judge(prod_manager, _bare(base, "ok", provider_name="inst-1"), file_type) == []


def test_an_aws_file_type_is_not_applied(manager) -> None:
    assert _judge(manager, {"template_id": "x", "subnet_ids": ["bad"]}, "aws") == []


# Azure and GCP rows with no provider type or name.


def _azure_bad(provider_api: str, template_id: str) -> dict[str, Any]:
    row = _bare(_azure_examples()[0], template_id, location="eastus", region="westus")
    return {**row, "providerApi": provider_api}


@pytest.mark.parametrize("api", ["VMSS", "VMSSUniform", "CycleCloud"])
def test_azure_api_resolves_the_type_with_a_single_instance(manager, api) -> None:
    _set_instances(manager, [_instance("azure-1", "azure")])
    row = _azure_bad(api, "bad-azure")
    assert manager._convert_template_dicts([row]) == []
    assert "conflicting" in manager._rejections["bad-azure"].reason


def test_gcp_mig_row_is_judged_by_the_gcp_rules(manager) -> None:
    _set_instances(manager, [_instance("gcp-1", "gcp", GCP_CONFIG)])
    row = _bare(_gcp_examples()[0], "bad-mig", providerApi="MIG", key_name="my-key")
    errors = _judge(manager, row, None)
    assert "GCP does not support named SSH key pairs" in "".join(errors)
    assert manager._convert_template_dicts([row]) == []
    assert manager._rejections["bad-mig"].reason == "; ".join(errors)


def test_gcp_mig_row_in_a_multi_provider_deployment_is_judged_by_gcp(manager) -> None:
    row = _bare(_gcp_examples()[0], "bad-mig", providerApi="MIG", key_name="my-key")
    assert "GCP does not support" in "".join(_judge(manager, row, None))


@pytest.mark.parametrize("file_type", ["azure", "gcp"])
def test_single_vm_row_is_judged_by_its_file_type(manager, file_type) -> None:
    base = _azure_examples()[0] if file_type == "azure" else _gcp_examples()[0]
    row = _bare(base, "bad-vm", providerApi="SingleVM", max_machines=0)
    row.update({"location": "eastus", "region": "westus"} if file_type == "azure" else {})
    assert _judge(manager, row, file_type)


def test_single_vm_row_in_the_generic_file_is_not_judged(manager) -> None:
    row = _bare(_azure_examples()[0], "bad-vm", providerApi="SingleVM")
    row.update({"location": "eastus", "region": "westus", "max_machines": 0})
    assert _judge(manager, row, None) == []


# Which file belongs to which provider type.


def _strategy(cls: type, instances: list[Any]) -> Any:
    strategy = cls.__new__(cls)
    strategy._logger = MagicMock()
    strategy._config_manager = MagicMock()
    strategy._config_manager.get_provider_config.return_value = SimpleNamespace(
        get_active_providers=lambda: instances
    )
    return strategy


@pytest.mark.parametrize(
    ("cls", "name", "file"),
    [
        (DefaultSchedulerStrategy, "k8s-1", "/c/k8s_templates.json"),
        (HostFactorySchedulerStrategy, "k8s-1", "/c/k8s_templates.json"),
        (HostFactorySchedulerStrategy, "k8sprov", "/c/k8sprov_templates.json"),
        (SlurmSchedulerStrategy, "k8s-1", "/c/slurm_k8s_templates.json"),
    ],
)
def test_file_claimed_by_one_type(cls, name, file) -> None:
    strategy = _strategy(cls, [_instance(name, "k8s"), _instance("aws-1", "aws")])
    assert strategy.template_file_type(file) == "k8s"
    assert strategy.template_file_type("/c/templates.json") is None


def test_second_instance_file_is_claimed_by_its_type() -> None:
    strategy = _strategy(
        HostFactorySchedulerStrategy, [_instance("one", "aws"), _instance("two", "azure")]
    )
    assert strategy.template_file_type("/c/two_templates.json") == "azure"
    assert strategy.template_file_type("/c/one_templates.json") == "aws"


def test_name_shared_by_two_types_is_unclaimed() -> None:
    strategy = _strategy(
        HostFactorySchedulerStrategy, [_instance("shared", "k8s"), _instance("shared", "oci")]
    )
    assert strategy.template_file_type("/c/shared_templates.json") is None


# The rows read from the files.


def _reader(files: dict[str, tuple[str | None, list[dict[str, Any]]]]) -> Any:
    strategy = MagicMock()
    strategy.load_templates_from_path.side_effect = lambda path, _o: files[path][1]
    strategy.template_file_type.side_effect = lambda path: files[path][0]
    return strategy


def test_generic_row_seen_first_pins_the_id_untyped() -> None:
    files = {
        "templates.json": (None, [{"template_id": "same"}]),
        "k8s_templates.json": ("k8s", [{"template_id": "same"}, {"templateId": "only"}]),
    }
    _, types = load_rows(_reader(files), ["templates.json", "k8s_templates.json"], None)
    assert types == {"only": "k8s"}


def test_duplicate_id_in_a_typed_first_file_is_judged(prod_manager) -> None:
    bad = _bare(_k8s_rows()[0], "same", namespace="Bad_NS")
    files = {"k8s_templates.json": ("k8s", [bad]), "templates.json": (None, [dict(bad)])}
    strategy = _reader(files)
    prod_manager.scheduler_strategy = strategy
    strategy.get_template_paths.return_value = list(files)
    assert prod_manager._load_templates_sync() == []


def test_duplicate_id_in_an_untyped_first_file_takes_no_file_type() -> None:
    bad = _bare(_k8s_rows()[0], "same", namespace="Bad_NS")
    files = {"templates.json": (None, [bad]), "k8s_templates.json": ("k8s", [dict(bad)])}
    _, file_types = load_rows(_reader(files), list(files), None)
    assert file_types == {}


@pytest.mark.asyncio
async def test_async_and_sync_loads_both_skip(prod_manager) -> None:
    bad = _bare(_k8s_rows()[0], "bare-k8s", namespace="Bad_NS")
    strategy = _reader({"k8s_templates.json": ("k8s", [bad])})
    strategy.get_template_paths.return_value = ["k8s_templates.json"]
    prod_manager.scheduler_strategy = strategy
    prod_manager._batch_resolve_images = _done  # type: ignore[method-assign]
    prod_manager._filter_templates_by_active_providers = lambda rows, _o: rows  # type: ignore[method-assign]
    assert await prod_manager._load_templates_from_scheduler() == []
    assert "bare-k8s" in prod_manager._rejections
    assert prod_manager._load_templates_sync() == []


async def _done(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return rows


# Shipped and example rows stay clean when judged by their API or file alone.


@pytest.mark.parametrize(
    ("provider_type", "build"),
    [
        ("azure", _azure_examples),
        ("gcp", _gcp_examples),
        ("k8s", _k8s_rows),
        ("oci", _oci_rows),
    ],
)
def test_shipped_rows_pass_by_file_type_and_by_api_alone(
    prod_manager, provider_type, build
) -> None:
    rows = build()
    assert rows
    for original in rows:
        template_id = str(original.get("template_id") or original.get("templateId"))
        row = {k: v for k, v in original.items() if k not in ("provider_type", "providerType")}
        row = {k: v for k, v in row.items() if k not in NAME_KEYS}
        assert _judge(prod_manager, row, provider_type) == [], template_id
        api = original.get("provider_api") or original.get("providerApi")
        if api in ProviderTemplateRules.PROVIDER_API_TO_TYPE:
            assert _judge(prod_manager, row, None) == [], template_id
            assert prod_manager._convert_template_dicts([row]), template_id
