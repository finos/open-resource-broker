"""Validation of KubeSwift templates.

:func:`template_errors` holds the rules; the handler runs them again at
acquire time.  :class:`KubeSwiftTemplateValidator` is the registered validator
behind ``orb templates validate``: it accepts a raw template-config dict, a
generic ``Template`` or a :class:`KubeSwiftTemplate`, and reports type errors
from the typed fields alongside the rules.

A ``SwiftSandbox`` is not a pod.  Inherited Kubernetes fields that only shape a
pod are refused rather than silently ignored, so every value a template sets
reaches the sandbox spec or fails here.  That is also why the Kubernetes pod
security audit does not apply: no field a template can set expresses host
access (host namespaces, host paths, privileged containers, capabilities).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import ValidationError

from orb.domain.template.template_aggregate import Template
from orb.providers.k8s.utilities.dns_names import DNS_1123_LABEL_REGEX
from orb.providers.k8s.validation.template_validator import K8sTemplateValidationResult
from orb.providers.kubeswift.domain.template.kubeswift_template import KubeSwiftTemplate
from orb.providers.kubeswift.handlers import PROVIDER_API

#: Inherited ``K8sTemplate`` fields that shape a pod and mean nothing to a sandbox.
POD_ONLY_FIELDS: tuple[str, ...] = (
    "namespaces",
    "tolerations",
    "runtime_class",
    "resource_requests",
    "resource_limits",
    "volume_mounts",
    "volumes",
    "annotations",
    "completions",
    "parallelism",
    "service_account",
    "service_name",
    "priority_class_name",
    "termination_grace_period_seconds",
    "restart_policy",
    "readiness_probe",
    "liveness_probe",
    "ttl_seconds_after_finished",
    "active_deadline_seconds",
    "pod_spec_override",
    "native_spec",
    "native_spec_path",
)

# Template-config keys (CLI and HostFactory spellings) mapped to field names.
_CONFIG_KEY_ALIASES: dict[str, str] = {
    "templateId": "template_id",
    "imageId": "machine_image",
    "image_id": "machine_image",
    "providerApi": "provider_api",
    "maxNumber": "max_machines",
    "maxInstances": "max_machines",
    "max_instances": "max_machines",
}


def _is_set(value: Any) -> bool:
    return value not in (None, [], {}, "")


def _env_errors(env: Any) -> list[str]:
    """A ``SwiftSandbox`` takes a value from a Secret key, and from no other source."""
    source = env.value_from
    if source is None:
        return []
    if source.config_map_key_ref or source.field_ref or source.resource_field_ref:
        return [f"env {env.name!r}: a SwiftSandbox takes valueFrom.secretKeyRef only"]
    ref = source.secret_key_ref or {}
    if not ref.get("name") or not ref.get("key"):
        return [f"env {env.name!r}: valueFrom.secretKeyRef needs a name and a key"]
    return []


def template_errors(template: KubeSwiftTemplate) -> list[str]:
    """Return every rule *template* breaks (empty when it can become a ``SwiftSandbox``)."""
    errors: list[str] = []
    if template.provider_api not in (None, PROVIDER_API):
        errors.append(f"provider_api must be {PROVIDER_API!r}, got {template.provider_api!r}")
    if not template.machine_image:
        errors.append("machine_image is required (for a pooled sandbox, the pool's image)")
    if template.namespace and not DNS_1123_LABEL_REGEX.match(template.namespace):
        errors.append(f"namespace {template.namespace!r} is not a valid namespace name")
    if template.machine_bootstrap:
        errors.append("a SwiftSandbox has no cloud-init; unset machine_bootstrap")
    # getattr: names come from POD_ONLY_FIELDS, all of them K8sTemplate fields.
    pod_fields = [name for name in POD_ONLY_FIELDS if _is_set(getattr(template, name))]
    if pod_fields:
        hint = " (machine_role sets service_account)" if "service_account" in pod_fields else ""
        errors.append(f"pod fields do not apply to a SwiftSandbox: {', '.join(pod_fields)}{hint}")
    context = template.security_context
    if context is not None and (context.fs_group is not None or context.seccomp_profile):
        errors.append(
            "security_context supports run_as_user, run_as_group and run_as_non_root only"
        )
    for env in template.env or []:
        errors.extend(_env_errors(env))
    has_gpu = template.gpu_profile is not None or template.gpu_resource_claim is not None
    if template.gpu_profile and template.gpu_resource_claim:
        errors.append("gpu_profile and gpu_resource_claim are mutually exclusive")
    if template.pool:
        if has_gpu or template.model is not None:
            errors.append(
                "a pooled sandbox takes its GPU and model from the pool; "
                "unset gpu_profile, gpu_resource_claim and model"
            )
        if template.scratch_disk is not None:
            errors.append("a pooled sandbox cannot add a scratch disk; unset scratch_disk")
    return errors


def _normalise(config: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in config.items():
        out.setdefault(_CONFIG_KEY_ALIASES.get(key, key), value)
    return out


def _messages(exc: ValidationError) -> list[str]:
    return [
        f"{'.'.join(str(part) for part in err['loc']) or 'template'}: {err['msg']}"
        for err in exc.errors()
    ]


class KubeSwiftTemplateValidator:
    """Validator registered for the ``kubeswift`` provider type."""

    def validate(self, template: Any) -> K8sTemplateValidationResult:
        """Validate *template*: a dict, a generic ``Template`` or a ``KubeSwiftTemplate``."""
        try:
            typed = as_kubeswift_template(template)
        except ValidationError as exc:
            return K8sTemplateValidationResult(valid=False, errors=_messages(exc))
        errors = template_errors(typed)
        return K8sTemplateValidationResult(valid=not errors, errors=errors)


def as_kubeswift_template(template: Any) -> KubeSwiftTemplate:
    """Return *template* as a :class:`KubeSwiftTemplate`.

    Raises:
        ValidationError: When a field has the wrong type or value.
    """
    if isinstance(template, KubeSwiftTemplate):
        return template
    if isinstance(template, Template):
        return KubeSwiftTemplate.model_validate(template.model_dump())
    if isinstance(template, Mapping):
        return KubeSwiftTemplate.model_validate(_normalise(template))
    raise TypeError(f"cannot validate a {type(template).__name__} as a KubeSwift template")


def create_kubeswift_validator(provider_config: Any = None) -> KubeSwiftTemplateValidator:
    """Validator factory registered with the provider registry."""
    return KubeSwiftTemplateValidator()


__all__ = [
    "POD_ONLY_FIELDS",
    "KubeSwiftTemplateValidator",
    "as_kubeswift_template",
    "create_kubeswift_validator",
    "template_errors",
]
