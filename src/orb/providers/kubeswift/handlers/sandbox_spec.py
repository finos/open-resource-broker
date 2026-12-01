"""Build a ``SwiftSandbox`` spec from a :class:`KubeSwiftTemplate`.

Every typed field maps onto one spec field.  A pooled checkout copies the
slot shape (image, CPU, memory, network, node selector, rootfs mode) from its
``SwiftSandboxPool``: a checkout whose shape differs from the pool's would
boot cold instead of taking a warm slot, so a template that contradicts the
pool is refused.
"""

from __future__ import annotations

from typing import Any, Optional

from orb.providers.kubeswift.domain.template.kubeswift_template import KubeSwiftTemplate
from orb.providers.kubeswift.validation.template_validator import template_errors

#: Fields a pooled checkout inherits from its pool.
POOL_SHAPE_KEYS: tuple[str, ...] = (
    "image",
    "cpu",
    "memory",
    "network",
    "nodeSelector",
    "rootfsMode",
)

DEFAULT_MEMORY = "512Mi"
DEFAULT_NETWORK_MODE = "restricted"


class KubeSwiftTemplateError(ValueError):
    """The template cannot be turned into a ``SwiftSandbox``."""


def _dump(model: Any) -> dict[str, Any]:
    return model.model_dump(by_alias=True, exclude_none=True)


def _pooled(template: KubeSwiftTemplate, pool: dict[str, Any]) -> dict[str, Any]:
    pool_spec = pool.get("spec") or {}
    spec = {key: pool_spec[key] for key in POOL_SHAPE_KEYS if key in pool_spec}
    if template.machine_image != pool_spec.get("image"):
        raise KubeSwiftTemplateError(
            f"machine_image {template.machine_image!r} differs from the pool image "
            f"{pool_spec.get('image')!r}"
        )
    pool_mode = (pool_spec.get("network") or {}).get("mode") or DEFAULT_NETWORK_MODE
    checks = {
        "cpu": (template.cpu, pool_spec.get("cpu")),
        "memory": (template.memory, pool_spec.get("memory")),
        "network_mode": (template.network_mode, pool_mode),
        "node_selector": (template.node_selector, pool_spec.get("nodeSelector")),
        # The slot pulled its image with the pool's secret; a checkout cannot change it.
        "image_pull_secret": (template.image_pull_secret, pool_spec.get("imagePullSecret")),
    }
    for name, (wanted, actual) in checks.items():
        if wanted is not None and wanted != actual:
            raise KubeSwiftTemplateError(
                f"{name} {wanted!r} differs from the pool's {actual!r}; "
                "a checkout cannot change the slot shape"
            )
    spec["poolRef"] = {"name": pool["metadata"]["name"]}
    return spec


def _cold(template: KubeSwiftTemplate) -> dict[str, Any]:
    spec: dict[str, Any] = {
        "image": template.machine_image,
        "memory": template.memory or DEFAULT_MEMORY,
        "network": {"mode": template.network_mode or DEFAULT_NETWORK_MODE},
    }
    if template.cpu is not None:
        spec["cpu"] = template.cpu
    if template.node_selector:
        spec["nodeSelector"] = dict(template.node_selector)
    if template.image_pull_secret:
        spec["imagePullSecret"] = template.image_pull_secret
    if template.gpu_profile:
        spec["gpuProfileRef"] = {"name": template.gpu_profile}
    if template.gpu_resource_claim is not None:
        spec["gpuResourceClaim"] = _dump(template.gpu_resource_claim)
    if template.scratch_disk is not None:
        disk = template.scratch_disk
        spec["scratchDisk"] = (
            {"pvcRef": {"name": disk.pvc_ref}} if disk.pvc_ref else {"blank": _dump(disk.blank)}
        )
    if template.model is not None:
        spec["model"] = _dump(template.model)
    return spec


def build_spec(template: KubeSwiftTemplate, pool: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Return the ``SwiftSandbox`` spec for one machine.

    Args:
        template: The KubeSwift template.
        pool: The ``SwiftSandboxPool`` named by ``template.pool``, or ``None``
            for a cold boot.

    Raises:
        KubeSwiftTemplateError: When the template cannot be honoured.
    """
    errors = template_errors(template)
    if errors:
        raise KubeSwiftTemplateError("; ".join(errors))
    spec = _pooled(template, pool) if pool is not None else _cold(template)
    if template.command:
        spec["command"] = list(template.command)
    if template.args:
        spec["args"] = list(template.args)
    if template.env:
        spec["env"] = [_dump(env) for env in template.env]
    if template.security_context is not None:
        context = {
            "runAsUser": template.security_context.run_as_user,
            "runAsGroup": template.security_context.run_as_group,
            "runAsNonRoot": template.security_context.run_as_non_root,
        }
        spec["securityContext"] = {k: v for k, v in context.items() if v is not None}
    if template.timeout:
        spec["timeout"] = template.timeout
    if template.ttl:
        spec["ttl"] = template.ttl
    if template.working_dir:
        spec["workingDir"] = template.working_dir
    # Never set spec.podMetadata labels: KubeSwift copies them onto the
    # launcher pod, which ORB must not mistake for one of its own machines.
    return spec


__all__ = [
    "DEFAULT_MEMORY",
    "DEFAULT_NETWORK_MODE",
    "POOL_SHAPE_KEYS",
    "KubeSwiftTemplateError",
    "build_spec",
]
