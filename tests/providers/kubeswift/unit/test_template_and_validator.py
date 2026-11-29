"""KubeSwiftTemplate typing and KubeSwiftTemplateValidator rules."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from orb.domain.template.template_aggregate import Template
from orb.providers.kubeswift.domain.template.kubeswift_template import KubeSwiftTemplate
from orb.providers.kubeswift.domain.template.kubeswift_template_dto_config import (
    KubeSwiftTemplateDTOConfig,
)
from orb.providers.kubeswift.validation.template_validator import (
    POD_ONLY_FIELDS,
    KubeSwiftTemplateValidator,
    create_kubeswift_validator,
    template_errors,
)

pytestmark = pytest.mark.unit


def _template(**fields: Any) -> KubeSwiftTemplate:
    base: dict[str, Any] = {
        "template_id": "ks",
        "provider_api": "KubeSwiftSandbox",
        "machine_image": "alpine:3.20",
    }
    base.update(fields)
    return KubeSwiftTemplate(**base)


# ---------------------------------------------------------------------------
# Typed fields
# ---------------------------------------------------------------------------


def test_defaults_to_the_kubeswift_provider_type() -> None:
    assert _template().provider_type == "kubeswift"


def test_typed_fields_accept_camel_case_sub_keys() -> None:
    template = _template(
        cpu=2,
        memory="1Gi",
        network_mode="proxied",
        scratch_disk={"blank": {"size": "10Gi", "storageClassName": "fast"}},
        model={"imageRef": "ghcr.io/x/model:1", "mountPath": "/weights"},
        gpu_resource_claim={"resourceClaimTemplateName": "gpu-claim"},
        timeout="1h30m",
        ttl="10m",
        working_dir="/work",
    )
    assert template.scratch_disk is not None and template.scratch_disk.blank is not None
    assert template.scratch_disk.blank.storage_class_name == "fast"
    assert template.model is not None and template.model.mount_path == "/weights"


def test_fields_inside_provider_config_are_promoted() -> None:
    template = _template(provider_config={"pool": "workers", "memory": "2Gi"}, memory=None)
    assert (template.pool, template.memory) == ("workers", "2Gi")


def test_a_top_level_value_wins_over_provider_config() -> None:
    assert _template(provider_config={"memory": "2Gi"}, memory="1Gi").memory == "1Gi"


@pytest.mark.parametrize(
    "fields",
    [
        {"command": "echo hi"},
        {"args": "x"},
        {"memory": "lots"},
        {"cpu": 0},
        {"timeout": "5 minutes"},
        {"network_mode": "wide"},
        {"working_dir": "relative"},
        {"pool": "Not_A_Name"},
        {"scratch_disk": {}},
        {"scratch_disk": {"blank": {"size": "1Gi"}, "pvcRef": "p"}},
        {"scratch_disk": {"blank": {"size": "big"}}},
        {"gpu_resource_claim": {"resourceClaimName": "a", "resourceClaimTemplateName": "b"}},
        {"gpu_resource_claim": {"resourceClaimName": "a", "tier": "hgx-full"}},
        {"model": {"imageRef": "x", "mountpath": "/m"}},
        {"model": {"imageRef": "x", "mountPath": "m"}},
    ],
)
def test_bad_values_are_refused(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _template(**fields)


def test_dto_config_carries_the_typed_fields() -> None:
    dto = KubeSwiftTemplateDTOConfig(
        pool="workers", network_mode="none", scratch_disk={"pvcRef": "data"}
    )
    assert dto.pool == "workers"
    assert dto.scratch_disk is not None and dto.scratch_disk.pvc_ref == "data"


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------


def test_a_good_template_has_no_errors() -> None:
    assert template_errors(_template(pool="workers", command=["/bin/sh"])) == []


def test_machine_image_is_required() -> None:
    assert any("machine_image" in e for e in template_errors(_template(machine_image=None)))


def test_another_provider_api_is_refused() -> None:
    assert any("provider_api" in e for e in template_errors(_template(provider_api="Pod")))


def test_cloud_init_is_refused() -> None:
    errors = template_errors(_template(machine_bootstrap="#cloud-config"))
    assert any("cloud-init" in e for e in errors)


@pytest.mark.parametrize(
    "fields",
    [
        {"tolerations": [{"key": "k"}]},
        {"resource_requests": {"cpu": "1"}},
        {"volumes": [{"name": "v"}]},
        {"service_account": "sa"},
        {"restart_policy": "Never"},
        {"native_spec": {"spec": {}}},
    ],
)
def test_pod_fields_are_refused(fields: dict[str, Any]) -> None:
    (error,) = template_errors(_template(**fields))
    assert "pod fields do not apply" in error
    assert next(iter(fields)) in error


def test_machine_role_is_named_when_it_sets_service_account() -> None:
    (error,) = template_errors(_template(machine_role="worker"))
    assert "machine_role sets service_account" in error


def test_every_pod_only_field_is_a_template_field() -> None:
    assert set(POD_ONLY_FIELDS) <= set(KubeSwiftTemplate.model_fields)


def test_security_context_keeps_only_sandbox_fields() -> None:
    assert template_errors(_template(security_context={"runAsUser": 1000})) == []
    errors = template_errors(_template(security_context={"fsGroup": 1}))
    assert any("security_context" in e for e in errors)


@pytest.mark.parametrize(
    ("value_from", "ok"),
    [
        ({"secretKeyRef": {"name": "s", "key": "k"}}, True),
        ({"secretKeyRef": {"name": "s"}}, False),
        ({"configMapKeyRef": {"name": "c", "key": "k"}}, False),
        ({"fieldRef": {"fieldPath": "metadata.name"}}, False),
    ],
)
def test_env_takes_a_value_from_a_secret_only(value_from: dict[str, Any], ok: bool) -> None:
    errors = template_errors(_template(env=[{"name": "TOKEN", "valueFrom": value_from}]))
    assert (errors == []) is ok


def test_gpu_backends_are_mutually_exclusive() -> None:
    errors = template_errors(
        _template(gpu_profile="gpu", gpu_resource_claim={"resourceClaimName": "c"})
    )
    assert any("mutually exclusive" in e for e in errors)


@pytest.mark.parametrize(
    "fields",
    [
        {"gpu_profile": "gpu"},
        {"model": {"imageRef": "x"}},
        {"scratch_disk": {"pvcRef": "data"}},
    ],
)
def test_a_pooled_sandbox_cannot_add_gpu_model_or_scratch_disk(fields: dict[str, Any]) -> None:
    assert template_errors(_template(pool="workers", **fields))


def test_namespace_must_be_a_namespace_name() -> None:
    assert template_errors(_template(namespace="Bad_NS"))


# ---------------------------------------------------------------------------
# Registered validator
# ---------------------------------------------------------------------------


def test_validator_factory_and_result_shape() -> None:
    validator = create_kubeswift_validator(None)
    assert isinstance(validator, KubeSwiftTemplateValidator)
    result = validator.validate(_template())
    assert result.valid and result.errors == []


def test_validator_accepts_a_raw_config_dict_with_cli_spellings() -> None:
    result = KubeSwiftTemplateValidator().validate(
        {
            "templateId": "ks",
            "imageId": "alpine:3.20",
            "providerApi": "KubeSwiftSandbox",
            "maxNumber": 3,
            "pool": "workers",
        }
    )
    assert result.valid, result.errors


def test_validator_reports_type_errors_and_rules_from_a_dict() -> None:
    typed = KubeSwiftTemplateValidator().validate({"template_id": "ks", "command": "echo hi"})
    assert not typed.valid
    assert any(e.startswith("command") for e in typed.errors)
    rules = KubeSwiftTemplateValidator().validate(
        {"template_id": "ks", "machine_image": "a:1", "tolerations": [{"key": "k"}]}
    )
    assert not rules.valid
    assert any("pod fields" in e for e in rules.errors)


def test_validator_upcasts_a_generic_template() -> None:
    generic = Template(template_id="ks", machine_image="alpine:3.20", provider_api="Pod")
    result = KubeSwiftTemplateValidator().validate(generic)
    assert any("provider_api" in e for e in result.errors)
