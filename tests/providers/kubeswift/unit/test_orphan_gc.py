"""Orphan cleanup of SwiftSandbox objects through the GC the strategy builds.

The fake client refuses every pod, apps and batch call, so these tests also
show the GC sweeps sandboxes only.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from orb.providers.k8s.reconciliation.orphan_gc import OrphanGarbageCollector
from orb.providers.kubeswift.configuration.config import KubeSwiftProviderConfig
from orb.providers.kubeswift.strategy.kubeswift_strategy import KubeSwiftStrategy
from tests.providers.kubeswift.fake_api import FakeK8sClient
from tests.providers.kubeswift.unit.test_lifecycle import ACQUIRE_ID, _request

pytestmark = pytest.mark.unit


def _strategy(client: FakeK8sClient, known: list[str], **config: Any) -> KubeSwiftStrategy:
    settings: dict[str, Any] = {
        "namespace": "ns",
        "orb_instance_id": "orb-a",
        "orphan_gc_enabled": True,
        "auto_cleanup_orphans": True,
        "orphan_min_age_seconds": 0,
    }
    settings.update(config)
    strategy = KubeSwiftStrategy(
        config=KubeSwiftProviderConfig(**settings),
        logger=MagicMock(),
        kubernetes_client=client,  # type: ignore[arg-type]  # a fake with the used surface
        known_request_ids=lambda: list(known),
    )
    assert strategy.initialize()
    return strategy


async def _gc(strategy: KubeSwiftStrategy) -> OrphanGarbageCollector:
    lifecycle = strategy._reconciliation_lifecycle
    lifecycle.maybe_start_orphan_gc()
    assert lifecycle.orphan_gc is not None
    return lifecycle.orphan_gc


@pytest.fixture(autouse=True)
def _no_background_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    # Sweeps run only when a test calls run_once.
    monkeypatch.setattr(OrphanGarbageCollector, "start", lambda self: None)


def test_the_strategy_sweeps_sandboxes_only() -> None:
    assert KubeSwiftStrategy._DAEMON_SERVICES == frozenset({"orphan_gc"})
    assert [str(kind) for kind in KubeSwiftStrategy._ORPHAN_GC_KINDS] == [
        "swiftsandboxes.sandbox.kubeswift.io/v1alpha1"
    ]


@pytest.mark.asyncio
async def test_a_sandbox_of_an_unknown_request_is_deleted() -> None:
    client = FakeK8sClient()
    strategy = _strategy(client, known=["req-other"])
    await strategy.acquire(_request())
    assert len(client.custom_objects_api.sandboxes()) == 2

    gc = await _gc(strategy)
    orphans = await gc.run_once()

    assert len(orphans) == 2
    assert client.custom_objects_api.sandboxes() == {}
    assert gc.stats.total_orphans_deleted == 2
    assert client.calls == []


@pytest.mark.asyncio
async def test_a_sandbox_of_a_known_request_is_kept() -> None:
    client = FakeK8sClient()
    strategy = _strategy(client, known=[ACQUIRE_ID])
    await strategy.acquire(_request())

    gc = await _gc(strategy)
    assert await gc.run_once() == []
    assert len(client.custom_objects_api.sandboxes()) == 2
    assert client.calls == []


@pytest.mark.asyncio
async def test_without_auto_cleanup_orphans_are_only_reported() -> None:
    client = FakeK8sClient()
    strategy = _strategy(client, known=["req-other"], auto_cleanup_orphans=False)
    await strategy.acquire(_request())

    gc = await _gc(strategy)
    assert len(await gc.run_once()) == 2
    assert len(client.custom_objects_api.sandboxes()) == 2


@pytest.mark.asyncio
async def test_another_installations_sandboxes_are_never_touched() -> None:
    client = FakeK8sClient()
    other = _strategy(client, known=[ACQUIRE_ID], orb_instance_id="orb-b")
    await other.acquire(_request())

    gc = await _gc(_strategy(client, known=["req-other"]))
    assert await gc.run_once() == []
    assert len(client.custom_objects_api.sandboxes()) == 2


@pytest.mark.asyncio
async def test_a_sandbox_recreated_after_the_list_is_kept() -> None:
    client = FakeK8sClient()
    strategy = _strategy(client, known=["req-other"])
    await strategy.acquire(_request())
    gc = await _gc(strategy)
    api = client.custom_objects_api
    delete = api.delete_namespaced_custom_object

    def _recreate_then_delete(**kwargs: Any) -> dict[str, Any]:
        # Between the list and the delete the sandbox is replaced by a new one.
        key = (kwargs["plural"], kwargs["namespace"], kwargs["name"])
        api.objects[key] = {**api.objects[key], "metadata": {**api.objects[key]["metadata"]}}
        api.objects[key]["metadata"]["uid"] = "a-new-uid"
        return delete(**kwargs)

    api.delete_namespaced_custom_object = _recreate_then_delete  # type: ignore[method-assign]
    await gc.run_once()
    assert len(api.sandboxes()) == 2
    assert gc.stats.delete_failures == 0


def test_capabilities_say_whether_unrecorded_sandboxes_are_deleted() -> None:
    off = KubeSwiftStrategy(
        config=KubeSwiftProviderConfig(namespace="ns"),
        logger=MagicMock(),
        kubernetes_client=MagicMock(),
    )
    on = KubeSwiftStrategy(
        config=KubeSwiftProviderConfig(
            namespace="ns",
            orb_instance_id="orb-a",
            orphan_gc_enabled=True,
            auto_cleanup_orphans=True,
        ),
        logger=MagicMock(),
        kubernetes_client=MagicMock(),
    )
    flag = "deletes_pods_without_request_record"  # set for any kind the GC deletes
    assert not off.get_capabilities().features.get(flag)
    assert on.get_capabilities().features.get(flag)
