"""StatefulSet-spec construction helpers.

Builds ``kubernetes.client.V1StatefulSet`` objects for the
``StatefulSet`` provider-API key.  The pod template embedded in
the StatefulSet is built from the same ORB ``Template`` / provider-config
plumbing as :mod:`orb.providers.k8s.utilities.deployment_spec` so
the pods are structurally identical to a Deployment pod (image +
resources + node-selector + tolerations + image-pull secret) except for
the controller-stamped names.

Unlike a Deployment, the StatefulSet controller assigns pod names
deterministically as ``<statefulset-name>-<ordinal>`` (``ordinal`` is
0-indexed).  The handler relies on this contract for the release path:
scale-down always evicts the highest-ordinal pods first.

Lives under ``providers/k8s/`` so the kubernetes SDK imports stay
confined to the provider tree (enforced by the
``test_k8s_leak_detection`` architecture test).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Optional

from orb.domain.base.ports import LoggingPort
from orb.domain.request.aggregate import Request
from orb.domain.template.template_aggregate import Template
from orb.providers.k8s.configuration.config import K8sNamingConfig, K8sProviderConfig
from orb.providers.k8s.domain.template.k8s_template_aggregate import (
    K8sTemplate,
    upcast_to_k8s_template,
)
from orb.providers.k8s.utilities.pod_spec import (
    _DEFAULT_LABEL_PREFIX,
    apply_pod_spec_override,
    build_container_env,
    build_container_probe,
    build_container_resources,
    build_container_volume_mounts,
    build_pod_labels,
    build_pod_security_context,
    build_pod_tolerations,
    build_pod_volumes,
    resolve_image_pull_secret_name,
    resolve_node_selector,
)

if TYPE_CHECKING:
    from kubernetes.client import V1StatefulSet

_logger = logging.getLogger(__name__)


_STATEFULSET_NAME_MAX_LEN = 57  # 63 - len("-99999")

_DEFAULT_STATEFULSET_UUID_CHARS = 8


def make_statefulset_name(
    request_id: str,
    naming: Optional[K8sNamingConfig] = None,
) -> str:
    """Build a deterministic StatefulSet name for an ORB request.

    When *naming* is ``None`` the historical ``orb-{uuid[:8]}`` pattern is
    reproduced for backward compatibility.
    """
    if naming is not None:
        pfx = naming.prefix
        n_chars = naming.uuid_chars
        max_len = naming.max_statefulset_name_len
    else:
        pfx = "orb"
        n_chars = _DEFAULT_STATEFULSET_UUID_CHARS
        max_len = _STATEFULSET_NAME_MAX_LEN
    rid = request_id or "unknown"
    # Strip a leading req- / req_ prefix so the uuid segment is pure hex.
    if rid.startswith(("req-", "req_")):
        rid = rid[4:]
    safe = rid.replace("-", "")
    uuid_seg = safe[:n_chars] if safe else "unknown"
    name = f"{pfx}-{uuid_seg}"
    if len(name) > max_len:  # pragma: no cover — defensive
        name = name[:max_len]
    return name


def _resolve_service_name(k8s_template: K8sTemplate, fallback: str) -> str:
    """Resolve the ``spec.serviceName`` for a StatefulSet.

    The StatefulSet API requires a non-empty governing service name even
    when no headless Service is actually deployed.  The ``service_name``
    field on :class:`K8sTemplate` is the dedicated override for this
    (operators deploying a custom headless Service should set it to the
    name of that Service); when unset we fall back to the StatefulSet's
    own name so the StatefulSet API accepts the spec without the operator
    needing to pre-create a Service.

    ``service_account`` is NOT used here — it is a different Kubernetes
    resource (``v1/ServiceAccount`` vs ``v1/Service``).  Using the
    ServiceAccount name as the Service name produced invalid pod DNS and
    was the root cause of the bug tracked in the adversarial review.
    """
    # getattr: K8sTemplate.service_name is Optional; a generic template has none
    if getattr(k8s_template, "service_name", None):
        return str(k8s_template.service_name)
    return fallback


def build_statefulset_spec(
    template: Template,
    request: Request,
    *,
    statefulset_name: str,
    namespace: str,
    replicas: int,
    provider_api: str = "StatefulSet",
    config: Optional[K8sProviderConfig] = None,
    logger: Optional[LoggingPort] = None,
) -> V1StatefulSet:
    """Build a ``V1StatefulSet`` for ``request`` with the given replica count."""
    from kubernetes.client import (
        V1Container,
        V1LabelSelector,
        V1LocalObjectReference,
        V1ObjectMeta,
        V1Pod,
        V1PodSpec,
        V1PodTemplateSpec,
        V1StatefulSet,
        V1StatefulSetSpec,
    )

    if replicas < 0:
        raise ValueError(f"replicas must be >= 0, got {replicas}")

    k8s_template = upcast_to_k8s_template(template)

    label_prefix = config.label_prefix if config is not None else _DEFAULT_LABEL_PREFIX
    emit_legacy_labels = config.emit_legacy_labels if config is not None else True

    operator_labels = k8s_template.resolve_pod_labels()

    statefulset_labels = build_pod_labels(
        request,
        machine_id=statefulset_name,
        provider_api=provider_api,
        label_prefix=label_prefix,
        emit_legacy_labels=emit_legacy_labels,
        extra_labels=operator_labels,
        instance_id=config.orb_instance_id if config is not None else None,
    )
    statefulset_labels.pop(f"{label_prefix}/machine-id", None)

    pod_template_labels = dict(statefulset_labels)

    selector_match_labels: dict[str, str] = {
        f"{label_prefix}/request-id": str(request.request_id),
        f"{label_prefix}/provider-api": provider_api,
    }

    image = k8s_template.resolve_container_image()
    resources = build_container_resources(k8s_template)
    env = build_container_env(k8s_template)
    volume_mounts = build_container_volume_mounts(k8s_template)
    readiness_probe = build_container_probe(k8s_template.readiness_probe)
    liveness_probe = build_container_probe(k8s_template.liveness_probe)

    container = V1Container(
        name="orb",
        image=image,
        command=k8s_template.command,
        args=k8s_template.args,
        resources=resources,
        env=env,
        volume_mounts=volume_mounts,
        readiness_probe=readiness_probe,
        liveness_probe=liveness_probe,
    )

    node_selector = resolve_node_selector(k8s_template, config=config)
    tolerations = build_pod_tolerations(k8s_template, config=config)
    pull_secret_name = resolve_image_pull_secret_name(k8s_template, config=config)
    image_pull_secrets = (
        [V1LocalObjectReference(name=pull_secret_name)] if pull_secret_name else None
    )
    volumes = build_pod_volumes(k8s_template)
    security_context = build_pod_security_context(k8s_template.security_context)

    # StatefulSet pods MUST use restartPolicy=Always — the Kubernetes API server
    # rejects any other value in a StatefulSet pod template.  If an operator set a
    # different value on the template, warn and ignore it rather than produce a
    # spec the apiserver will reject.
    if k8s_template.restart_policy not in (None, "Always"):
        (logger or _logger).warning(
            "restart_policy=%r on template %r is ignored for StatefulSet workloads; "
            "the Kubernetes API requires 'Always' for StatefulSet pod templates.",
            k8s_template.restart_policy,
            k8s_template.template_id,
        )
    pod_spec_kwargs: dict[str, Any] = {
        "containers": [container],
        "restart_policy": "Always",
    }
    if node_selector is not None:
        pod_spec_kwargs["node_selector"] = node_selector
    if tolerations is not None:
        pod_spec_kwargs["tolerations"] = tolerations
    if image_pull_secrets is not None:
        pod_spec_kwargs["image_pull_secrets"] = image_pull_secrets
    if volumes is not None:
        pod_spec_kwargs["volumes"] = volumes
    if k8s_template.service_account:
        pod_spec_kwargs["service_account_name"] = k8s_template.service_account
    if k8s_template.runtime_class:
        pod_spec_kwargs["runtime_class_name"] = k8s_template.runtime_class
    if k8s_template.priority_class_name:
        pod_spec_kwargs["priority_class_name"] = k8s_template.priority_class_name
    if k8s_template.termination_grace_period_seconds is not None:
        pod_spec_kwargs["termination_grace_period_seconds"] = (
            k8s_template.termination_grace_period_seconds
        )
    if security_context is not None:
        pod_spec_kwargs["security_context"] = security_context

    pod_template = V1PodTemplateSpec(
        metadata=V1ObjectMeta(
            labels=pod_template_labels,
            annotations=(dict(k8s_template.annotations) if k8s_template.annotations else None),
        ),
        spec=V1PodSpec(**pod_spec_kwargs),
    )

    if k8s_template.pod_spec_override:
        transient = V1Pod(spec=pod_template.spec)
        merged = apply_pod_spec_override(
            transient, k8s_template.pod_spec_override, expected_restart_policy="Always"
        )
        pod_template.spec = merged.spec

    service_name = _resolve_service_name(k8s_template, fallback=statefulset_name)

    statefulset_spec = V1StatefulSetSpec(
        replicas=replicas,
        selector=V1LabelSelector(match_labels=selector_match_labels),
        service_name=service_name,
        template=pod_template,
    )

    return V1StatefulSet(
        api_version="apps/v1",
        kind="StatefulSet",
        metadata=V1ObjectMeta(
            name=statefulset_name,
            namespace=namespace,
            labels=statefulset_labels,
        ),
        spec=statefulset_spec,
    )


def parse_statefulset_pod_ordinal(pod_name: str, statefulset_name: str) -> Optional[int]:
    """Extract the ordinal suffix from a StatefulSet pod name.

    StatefulSet pods are named ``<statefulset-name>-<ordinal>``.  Returns
    the integer ordinal or ``None`` when ``pod_name`` does not match the
    expected pattern.

    Uses ``rsplit("-", 1)`` rather than a regex to avoid regex compilation
    overhead on the hot status-check path (called once per pod per poll cycle).
    The suffix must be a non-negative decimal integer; non-numeric suffixes
    return ``None`` rather than raising.
    """
    if not pod_name or not statefulset_name:
        return None
    parts = pod_name.rsplit("-", 1)
    if len(parts) != 2:
        return None
    prefix, suffix = parts
    if prefix != statefulset_name:
        return None
    # A valid StatefulSet pod ordinal is a non-negative decimal integer
    # with no leading zeros and no sign character.  Reject anything else
    # (including "-1", "007", "1a", " 1 ", "1e0") before calling int().
    if not suffix or not suffix.isdigit():
        return None
    if len(suffix) > 1 and suffix[0] == "0":
        return None
    return int(suffix)


__all__ = [
    "build_statefulset_spec",
    "make_statefulset_name",
    "parse_statefulset_pod_ordinal",
    "_STATEFULSET_NAME_MAX_LEN",
]
