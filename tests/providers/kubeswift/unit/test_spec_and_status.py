"""SwiftSandbox spec building and status mapping."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from orb.providers.kubeswift.domain.template.kubeswift_template import KubeSwiftTemplate
from orb.providers.kubeswift.handlers.sandbox_spec import KubeSwiftTemplateError, build_spec
from orb.providers.kubeswift.handlers.sandbox_status import (
    fulfilment_for,
    reportable_ip,
    sandbox_machine_status,
)

pytestmark = pytest.mark.unit

_POOL = {
    "metadata": {"name": "workers"},
    "spec": {
        "image": "alpine:3.20",
        "cpu": 1,
        "memory": "512Mi",
        "network": {"mode": "restricted"},
        "rootfsMode": "block",
        "minWarm": 2,
    },
}


def _template(**fields: Any) -> KubeSwiftTemplate:
    base: dict[str, Any] = {
        "template_id": "ks",
        "provider_api": "KubeSwiftSandbox",
        "machine_image": "alpine:3.20",
    }
    base.update(fields)
    return KubeSwiftTemplate(**base)


# ---------------------------------------------------------------------------
# spec
# ---------------------------------------------------------------------------


def test_cold_boot_defaults() -> None:
    assert build_spec(_template(), None) == {
        "image": "alpine:3.20",
        "memory": "512Mi",
        "network": {"mode": "restricted"},
    }


def test_cold_boot_maps_every_typed_field() -> None:
    spec = build_spec(
        _template(
            cpu=2,
            memory="2Gi",
            network_mode="brokered",
            node_selector={"zone": "a"},
            image_pull_secret="pull",
            gpu_resource_claim={"resourceClaimName": "gpu"},
            scratch_disk={"blank": {"size": "10Gi"}},
            model={"imageRef": "ghcr.io/x/model:1"},
            command=["/bin/sh", "-c", "run"],
            args=["--fast"],
            env=[
                {"name": "MODE", "value": "x"},
                {"name": "TOKEN", "valueFrom": {"secretKeyRef": {"name": "s", "key": "k"}}},
            ],
            security_context={"runAsUser": 1000, "runAsNonRoot": True},
            timeout="1h",
            ttl="5m",
            working_dir="/work",
        ),
        None,
    )
    assert spec == {
        "image": "alpine:3.20",
        "memory": "2Gi",
        "network": {"mode": "brokered"},
        "cpu": 2,
        "nodeSelector": {"zone": "a"},
        "imagePullSecret": "pull",
        "gpuResourceClaim": {"resourceClaimName": "gpu", "tier": "pcie"},
        "scratchDisk": {"blank": {"size": "10Gi", "volumeMode": "Block"}},
        "model": {"imageRef": "ghcr.io/x/model:1"},
        "command": ["/bin/sh", "-c", "run"],
        "args": ["--fast"],
        "env": [
            {"name": "MODE", "value": "x"},
            {"name": "TOKEN", "valueFrom": {"secretKeyRef": {"name": "s", "key": "k"}}},
        ],
        "securityContext": {"runAsUser": 1000, "runAsNonRoot": True},
        "timeout": "1h",
        "ttl": "5m",
        "workingDir": "/work",
    }


def test_gpu_profile_and_pvc_scratch_disk_become_references() -> None:
    spec = build_spec(_template(gpu_profile="gtx", scratch_disk={"pvcRef": "data"}), None)
    assert spec["gpuProfileRef"] == {"name": "gtx"}
    assert spec["scratchDisk"] == {"pvcRef": {"name": "data"}}


def test_pooled_copies_the_slot_shape_and_names_the_pool() -> None:
    spec = build_spec(_template(pool="workers", command=["/bin/w"]), _POOL)
    assert spec == {
        "image": "alpine:3.20",
        "cpu": 1,
        "memory": "512Mi",
        "network": {"mode": "restricted"},
        "rootfsMode": "block",
        "poolRef": {"name": "workers"},
        "command": ["/bin/w"],
    }


def test_pooled_accepts_values_equal_to_the_pool() -> None:
    template = _template(pool="workers", cpu=1, memory="512Mi", network_mode="restricted")
    assert build_spec(template, _POOL)["poolRef"] == {"name": "workers"}


def test_pooled_accepts_the_pools_image_pull_secret() -> None:
    pool = {**_POOL, "spec": {**_POOL["spec"], "imagePullSecret": "pull"}}
    assert build_spec(_template(pool="workers", image_pull_secret="pull"), pool)["poolRef"] == {
        "name": "workers"
    }
    with pytest.raises(KubeSwiftTemplateError):
        build_spec(_template(pool="workers", image_pull_secret="pull"), _POOL)


@pytest.mark.parametrize(
    "fields",
    [
        {"machine_image": "busybox:1"},
        {"cpu": 4},
        {"memory": "1Gi"},
        {"network_mode": "open"},
        {"node_selector": {"zone": "b"}},
        {"image_pull_secret": "other"},
    ],
)
def test_pooled_refuses_a_different_shape(fields: dict[str, Any]) -> None:
    with pytest.raises(KubeSwiftTemplateError):
        build_spec(_template(pool="workers", **fields), _POOL)


def test_rule_violations_are_refused_at_build_time() -> None:
    with pytest.raises(KubeSwiftTemplateError, match="pod fields"):
        build_spec(_template(tolerations=[{"key": "k"}]), None)


def test_never_sets_pod_metadata() -> None:
    assert "podMetadata" not in build_spec(_template(annotations=None), None)


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------

_NOW = datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc)


def _sandbox(phase: str | None, *, guest: str | None = None, **extra: Any) -> dict[str, Any]:
    status: dict[str, Any] = {}
    if phase:
        status["phase"] = phase
    if guest is not None:
        status["conditions"] = [{"type": "GuestRunning", "status": guest, "message": "booting"}]
    status.update(extra.pop("status", {}))
    metadata = {"name": "sb", "creationTimestamp": extra.pop("created", "2030-01-01T11:59:00Z")}
    metadata.update(extra)
    return {"metadata": metadata, "status": status}


@pytest.mark.parametrize(
    ("obj", "expected"),
    [
        (_sandbox(None), "pending"),
        (_sandbox("Pending"), "pending"),
        (_sandbox("Materializing"), "pending"),
        (_sandbox("Running"), "launching"),
        (_sandbox("Running", guest="False"), "launching"),
        (_sandbox("Running", guest="True"), "running"),
        (_sandbox("Exporting"), "shutting-down"),
        (_sandbox("Running", guest="True", deletionTimestamp="x"), "shutting-down"),
        (_sandbox("Completed"), "terminated"),
        (_sandbox("Failed"), "failed"),
        (_sandbox("Weird"), "unknown"),
    ],
)
def test_machine_status(obj: dict[str, Any], expected: str) -> None:
    assert sandbox_machine_status(obj, start_timeout_seconds=300, now=_NOW)[0] == expected


@pytest.mark.parametrize("phase", ["Pending", "Materializing", "Running"])
def test_a_sandbox_still_starting_after_the_timeout_failed(phase: str) -> None:
    old = (_NOW - timedelta(seconds=301)).isoformat().replace("+00:00", "Z")
    status, reason = sandbox_machine_status(
        _sandbox(phase, created=old), start_timeout_seconds=300, now=_NOW
    )
    assert status == "failed"
    assert reason is not None and "not running after 300s" in reason


def test_a_running_sandbox_never_times_out() -> None:
    old = (_NOW - timedelta(hours=5)).isoformat()
    obj = _sandbox("Running", guest="True", created=old)
    assert sandbox_machine_status(obj, start_timeout_seconds=300, now=_NOW)[0] == "running"


def test_no_timeout_configured_keeps_waiting() -> None:
    obj = _sandbox("Pending", created="2020-01-01T00:00:00Z")
    assert sandbox_machine_status(obj, start_timeout_seconds=0, now=_NOW)[0] == "pending"


def test_only_a_network_scope_ip_is_reported() -> None:
    pod_scope = _sandbox("Running", status={"network": {"primaryIP": "172.16.0.10"}})
    assert reportable_ip(pod_scope) is None
    network = _sandbox(
        "Running", status={"network": {"primaryIP": "10.0.0.5", "primaryIPScope": "Network"}}
    )
    assert reportable_ip(network) == "10.0.0.5"


def _instance(status: str, reason: str | None = None) -> dict[str, Any]:
    return {"status": status, "status_reason": reason}


def test_fulfilment_states() -> None:
    assert fulfilment_for([_instance("running")] * 2, 2).state == "fulfilled"
    assert fulfilment_for([_instance("running"), _instance("pending")], 2).state == "in_progress"
    failed = fulfilment_for([_instance("failed", "boom")] * 2, 2)
    assert failed.state == "failed"
    assert failed.diagnostic is not None and "boom" in failed.diagnostic.summary
    assert fulfilment_for([_instance("running"), _instance("failed")], 2).state == "partial"
