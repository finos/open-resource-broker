"""Acquire, status, return and cancel through KubeSwiftStrategy against a fake SwiftSandbox API.

The fake client refuses every pod, apps and batch call, so these tests also
show the provider needs no permission beyond SwiftSandbox resources.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from orb.domain.base.operation_outcome import Accepted
from orb.providers.kubeswift.configuration.config import KubeSwiftProviderConfig
from orb.providers.kubeswift.domain.template.kubeswift_template import KubeSwiftTemplate
from orb.providers.kubeswift.strategy.kubeswift_strategy import KubeSwiftStrategy
from tests.providers.kubeswift.fake_api import FakeK8sClient

pytestmark = pytest.mark.unit

ACQUIRE_ID = "req-11111111-aaaa"
RETURN_ID = "req-22222222-bbbb"
PREFIX = "kubeswift.orb.io"


def _strategy(client: FakeK8sClient, **config: Any) -> KubeSwiftStrategy:
    settings: dict[str, Any] = {"namespace": "ns", "orb_instance_id": "orb-a"}
    settings.update(config)
    strategy = KubeSwiftStrategy(
        config=KubeSwiftProviderConfig(**settings),
        logger=MagicMock(),
        kubernetes_client=client,  # type: ignore[arg-type]  # a fake with the used surface
    )
    assert strategy.initialize()
    return strategy


def _request(request_id: str = ACQUIRE_ID, count: int = 2, **extra: Any) -> Any:
    template = extra.pop(
        "template",
        KubeSwiftTemplate(
            template_id="ks",
            provider_api="KubeSwiftSandbox",
            machine_image="alpine:3.20",
            command=["/bin/sh", "-c", "sleep infinity"],
        ),
    )
    values: dict[str, Any] = {
        "request_id": request_id,
        "requested_count": count,
        "template_id": "ks",
        "provider_api": "KubeSwiftSandbox",
        "metadata": {"template": template},
        "provider_data": {},
        "request_type": SimpleNamespace(value="acquire"),
    }
    values.update(extra)
    return SimpleNamespace(**values)


def _return_request(names: list[str], **extra: Any) -> Any:
    return _request(
        request_id=RETURN_ID,
        request_type=SimpleNamespace(value="return"),
        provider_data={"pod_names": names, "request_id": ACQUIRE_ID, "namespace": "ns"},
        **extra,
    )


def _run(client: FakeK8sClient, name: str, *, guest: bool) -> None:
    obj = client.custom_objects_api.sandboxes()[name]
    obj["status"] = {
        "phase": "Running",
        "conditions": [{"type": "GuestRunning", "status": "True" if guest else "False"}],
    }


@pytest.mark.asyncio
async def test_acquire_creates_labelled_sandboxes() -> None:
    client = FakeK8sClient()
    accepted = await _strategy(client).acquire(_request())
    assert isinstance(accepted, Accepted)
    names = list(accepted.pending_resource_ids)
    assert len(names) == 2
    assert accepted.metadata["provider_data"]["pod_names"] == names
    sandboxes = client.custom_objects_api.sandboxes()
    assert set(sandboxes) == set(names)
    obj = sandboxes[names[0]]
    assert obj["kind"] == "SwiftSandbox"
    assert obj["apiVersion"] == "sandbox.kubeswift.io/v1alpha1"
    assert obj["spec"]["command"] == ["/bin/sh", "-c", "sleep infinity"]
    assert obj["metadata"]["labels"] == {
        f"{PREFIX}/managed": "true",
        f"{PREFIX}/request-id": ACQUIRE_ID,
        f"{PREFIX}/machine-id": names[0],
        f"{PREFIX}/provider-api": "KubeSwiftSandbox",
        f"{PREFIX}/orb-instance": "orb-a",
    }
    assert client.calls == []


@pytest.mark.asyncio
async def test_status_follows_the_guest() -> None:
    client = FakeK8sClient()
    strategy = _strategy(client)
    names = list((await strategy.acquire(_request())).pending_resource_ids)  # type: ignore[union-attr]
    _run(client, names[0], guest=True)
    _run(client, names[1], guest=False)
    outcome = await strategy.get_status(names, _request(provider_data={"namespace": "ns"}))
    by_id = {i["instance_id"]: i["status"] for i in outcome.metadata["instances"]}  # type: ignore[union-attr]
    assert by_id == {names[0]: "running", names[1]: "launching"}
    assert client.calls == []


@pytest.mark.asyncio
async def test_a_pooled_request_reads_the_pool() -> None:
    client = FakeK8sClient()
    client.custom_objects_api.create_namespaced_custom_object(
        group="sandbox.kubeswift.io",
        version="v1alpha1",
        namespace="ns",
        plural="swiftsandboxpools",
        body={
            "metadata": {"name": "workers"},
            "spec": {"image": "alpine:3.20", "cpu": 1, "memory": "512Mi"},
        },
    )
    template = KubeSwiftTemplate(
        template_id="ks",
        provider_api="KubeSwiftSandbox",
        machine_image="alpine:3.20",
        pool="workers",
    )
    await _strategy(client).acquire(_request(count=1, template=template))
    (obj,) = client.custom_objects_api.sandboxes().values()
    assert obj["spec"]["poolRef"] == {"name": "workers"}


@pytest.mark.asyncio
async def test_return_completes_only_once_each_sandbox_is_gone() -> None:
    client = FakeK8sClient()
    client.custom_objects_api.slow_delete = True
    strategy = _strategy(client)
    names = list((await strategy.acquire(_request())).pending_resource_ids)  # type: ignore[union-attr]

    await strategy.return_machines(names, _return_request(names))
    # Deleted but still present (finalizers, launcher shutdown): not gone yet.
    lingering = await strategy.get_status(names, _return_request(names), machine_coordinates={})
    assert isinstance(lingering, Accepted)
    statuses = {i["status"] for i in lingering.metadata["instances"]}  # type: ignore[union-attr]
    assert statuses == {"shutting-down"}

    client.custom_objects_api.objects.clear()
    gone = await strategy.get_status(names, _return_request(names), machine_coordinates={})
    assert not isinstance(gone, Accepted)
    assert {i["status"] for i in gone.metadata["instances"]} == {"terminated"}  # type: ignore[union-attr]
    assert client.calls == []


@pytest.mark.asyncio
async def test_return_read_failure_is_not_taken_as_gone() -> None:
    client = FakeK8sClient()
    strategy = _strategy(client, max_retries=0)
    names = list((await strategy.acquire(_request())).pending_resource_ids)  # type: ignore[union-attr]
    client.custom_objects_api.fail_list = True
    outcome = await strategy.get_status(names, _return_request(names), machine_coordinates={})
    assert isinstance(outcome, Accepted)


@pytest.mark.asyncio
async def test_cancel_deletes_the_requests_sandboxes() -> None:
    client = FakeK8sClient()
    strategy = _strategy(client)
    await strategy.acquire(_request())
    await strategy.acquire(_request(request_id="req-other", count=1))
    result = await strategy.cancel_resource(ACQUIRE_ID)
    assert result.status == "success"
    assert len(result.deleted) == 2
    assert all(entry.startswith("SwiftSandbox/") for entry in result.deleted)
    remaining = client.custom_objects_api.sandboxes().values()
    assert [o["metadata"]["labels"][f"{PREFIX}/request-id"] for o in remaining] == ["req-other"]
    assert client.calls == []


@pytest.mark.asyncio
async def test_no_background_service_starts() -> None:
    client = FakeK8sClient()
    strategy = _strategy(
        client, orphan_gc_enabled=True, auto_cleanup_orphans=True, watch_enabled=True
    )
    await strategy.start_daemon_services()
    assert strategy._orphan_gc is None
    assert strategy._startup_reconciler is None
    assert strategy._watch_manager is None
    assert client.calls == []
