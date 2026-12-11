"""Rows that name no provider type or API are checked at load and only warned about."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from orb.infrastructure.template.provider_rules import (
    K8S_FIELDS,
    OCI_FIELDS,
    ProviderTemplateRules,
    inferred_type,
)
from tests.unit.infrastructure.template.test_load_file_type import _bare, _set_instances
from tests.unit.infrastructure.template.test_shipped_templates_pass_provider_rules import (
    _instance,
    _k8s_rows,
    _make_manager,
    _oci_rows,
    registry,  # noqa: F401  (fixture)
)


@pytest.fixture
def prod_manager(registry):  # noqa: F811
    from orb.providers.k8s.domain.template.k8s_template_aggregate import K8sTemplate
    from orb.providers.oci.domain.template import OCITemplate

    manager = _make_manager(registry, ("k8s", K8sTemplate), ("oci", OCITemplate))
    _set_instances(
        manager,
        [_instance("aws-1", "aws", {"region": "us-east-1"}), _instance("k8s-1", "k8s")],
    )
    return manager


def _warnings(manager, row: dict[str, Any], file_type: str | None = None) -> list[str]:
    rules = ProviderTemplateRules(manager._registry, manager.config_manager, MagicMock())
    return rules.load_warnings(row, {}, file_type)


def test_field_lists_name_real_model_fields() -> None:
    from orb.providers.k8s.domain.template.k8s_template_aggregate import K8sTemplate
    from orb.providers.oci.configuration.template_extension import OCITemplateExtensionConfig

    assert K8S_FIELDS <= set(K8sTemplate.model_fields)
    assert OCI_FIELDS <= set(OCITemplateExtensionConfig.model_fields)


def test_inferred_type_by_family_fields() -> None:
    assert inferred_type({"namespace": "x"}) == "k8s"
    assert inferred_type({"nodeSelector": {}}) == "k8s"
    assert inferred_type({"compartment_id": "c"}) == "oci"
    assert inferred_type({"compartmentId": "c"}) == "oci"
    assert inferred_type({"namespace": "x", "ocpus": 2}) is None
    assert inferred_type({"image_id": "ami"}) is None


def test_bare_k8s_row_warns_with_the_k8s_error_and_still_loads(prod_manager) -> None:
    row = _bare(_k8s_rows()[0], "bare-k8s", restart_policy="Sometimes")
    loaded = prod_manager._convert_template_dicts([row])
    assert [t.template_id for t in loaded] == ["bare-k8s"]
    assert not prod_manager._rejections
    messages = [str(c.args) for c in prod_manager.logger.warning.call_args_list]
    assert any(
        "bare-k8s" in m and "restart_policy" in m and "future release" in m for m in messages
    )


def test_bare_oci_row_warns_with_the_oci_error(prod_manager) -> None:
    row = _bare(_oci_rows()[0], "bare-oci", capacity_type="spot")
    warnings = _warnings(prod_manager, row)
    assert warnings
    assert "capacity_type" in "".join(warnings)
    assert warnings[0].startswith("oci rules")


def test_valid_bare_k8s_row_does_not_warn(prod_manager) -> None:
    assert _warnings(prod_manager, _bare(_k8s_rows()[0], "ok")) == []


def test_typed_row_and_file_typed_row_are_not_warned_about(prod_manager) -> None:
    typed = {**_bare(_k8s_rows()[0], "typed", restart_policy="Sometimes"), "provider_type": "k8s"}
    assert _warnings(prod_manager, typed) == []
    in_file = _bare(_k8s_rows()[0], "in-file", restart_policy="Sometimes")
    assert _warnings(prod_manager, in_file, "k8s") == []


def test_row_with_both_families_is_checked_against_every_instance(prod_manager) -> None:
    row = _bare(_k8s_rows()[0], "both", ocpus=2, restart_policy="Sometimes")
    assert inferred_type(row) is None
    warnings = _warnings(prod_manager, row)
    assert any(w.startswith("k8s-1 (k8s)") for w in warnings)


def test_row_invalid_for_every_instance_warns(prod_manager) -> None:
    row = _bare(_k8s_rows()[0], "none", restart_policy="Sometimes", ocpus=2)
    assert len(_warnings(prod_manager, row)) == 2


class _Registry:
    """Validators that accept a row only for instances configured with accept=True."""

    def create_validator(self, provider_type: str, config: Any = None) -> Any:
        accept = bool((config or {}).get("accept"))
        return SimpleNamespace(validate=lambda row: [] if accept else ["rejected"])


def _fake_rules(instances: list[Any]) -> ProviderTemplateRules:
    manager = MagicMock()
    manager.get_provider_config.return_value = SimpleNamespace(providers=instances)
    return ProviderTemplateRules(_Registry(), manager, MagicMock())


def test_no_warning_when_only_the_second_instance_accepts() -> None:
    rules = _fake_rules(
        [_instance("a1", "aws", {"accept": False}), _instance("a2", "aws", {"accept": True})]
    )
    assert rules.load_warnings({"template_id": "t"}, {}) == []


def test_row_naming_an_unknown_instance_is_still_checked_against_each() -> None:
    rules = _fake_rules(
        [_instance("a1", "aws", {"accept": False}), _instance("a2", "aws", {"accept": True})]
    )
    row = {"template_id": "t", "providerName": "missing"}
    assert rules.load_warnings(row, {}) == []
    assert row == {"template_id": "t", "providerName": "missing"}


def test_warning_when_no_instance_accepts() -> None:
    rules = _fake_rules([_instance("a1", "aws", {"accept": False}), _instance("a2", "aws", {})])
    warnings = rules.load_warnings({"template_id": "t"}, {})
    assert [w.split(":")[0] for w in warnings] == ["a1 (aws)", "a2 (aws)"]


def test_no_instances_no_warnings() -> None:
    assert _fake_rules([]).load_warnings({"template_id": "t"}, {}) == []
