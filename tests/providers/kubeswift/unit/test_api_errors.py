"""API failures through KubeSwiftStrategy: create retries and errors, lingering sandboxes,
an unreadable return past its wait, and an invalid stored namespace."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from orb.domain.base.operation_outcome import Accepted, Failed
from orb.providers.k8s.exceptions.k8s_exceptions import K8sAuthorizationError, K8sConflictError
from orb.providers.k8s.utilities.pod_spec import make_pod_name
from tests.providers.kubeswift.fake_api import FakeK8sClient
from tests.providers.kubeswift.unit.test_lifecycle import (
    ACQUIRE_ID,
    PREFIX,
    _request,
    _return_request,
    _strategy,
)

pytestmark = pytest.mark.unit


def _names(count: int = 2) -> list[str]:
    return [make_pod_name(ACQUIRE_ID, seq) for seq in range(count)]


def _put(client: FakeK8sClient, name: str, request_id: str) -> None:
    client.custom_objects_api.objects[("swiftsandboxes", "ns", name)] = {
        "metadata": {
            "name": name,
            "namespace": "ns",
            "labels": {f"{PREFIX}/managed": "true", f"{PREFIX}/request-id": request_id},
        },
        "status": {},
    }


def _statuses(outcome: Any) -> list[str]:
    return [i["status"] for i in outcome.metadata["instances"]]


# ---------------------------------------------------------------------------
# create
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_retried_create_that_already_landed_counts_as_created() -> None:
    client = FakeK8sClient()
    first, second = _names()
    _put(client, first, ACQUIRE_ID)  # a create whose response was lost
    outcome = await _strategy(client, max_retries=0).acquire(_request())
    assert isinstance(outcome, Accepted)
    assert list(outcome.pending_resource_ids) == [first, second]
    assert outcome.metadata["provider_data"]["failed_sandbox_names"] == []


@pytest.mark.asyncio
async def test_our_sandbox_being_deleted_is_a_failed_create() -> None:
    client = FakeK8sClient()
    first, second = _names()
    _put(client, first, ACQUIRE_ID)
    client.custom_objects_api.objects[("swiftsandboxes", "ns", first)]["metadata"][
        "deletionTimestamp"
    ] = "2030-01-01T00:01:00Z"
    outcome = await _strategy(client, max_retries=0).acquire(_request())
    assert isinstance(outcome, Accepted)
    assert list(outcome.pending_resource_ids) == [second]
    assert outcome.metadata["provider_data"]["failed_sandbox_names"] == [first]


@pytest.mark.asyncio
async def test_a_name_taken_by_another_request_is_a_failed_create() -> None:
    client = FakeK8sClient()
    first, second = _names()
    _put(client, first, "req-someone-else")
    outcome = await _strategy(client, max_retries=0).acquire(_request())
    assert isinstance(outcome, Accepted)
    assert list(outcome.pending_resource_ids) == [second]
    assert outcome.metadata["provider_data"]["failed_sandbox_names"] == [first]


@pytest.mark.asyncio
async def test_a_forbidden_create_fails_the_acquire_with_the_api_error() -> None:
    client = FakeK8sClient()
    for name in _names():
        client.custom_objects_api.create_errors[name] = 403
    outcome = await _strategy(client, max_retries=0).acquire(_request())
    assert isinstance(outcome, Failed)
    assert "403" in outcome.error or "forbidden" in outcome.error.lower()
    assert client.custom_objects_api.sandboxes() == {}


@pytest.mark.asyncio
async def test_a_partial_create_reports_the_sandboxes_that_exist() -> None:
    client = FakeK8sClient()
    first, second = _names()
    client.custom_objects_api.create_errors[second] = 403
    outcome = await _strategy(client, max_retries=0).acquire(_request())
    assert isinstance(outcome, Accepted)
    assert list(outcome.pending_resource_ids) == [first]
    provider_data = outcome.metadata["provider_data"]
    assert provider_data["pod_names"] == [first]
    assert provider_data["failed_sandbox_names"] == [second]
    assert set(client.custom_objects_api.sandboxes()) == {first}


def test_create_errors_are_classified() -> None:
    client = FakeK8sClient()
    strategy = _strategy(client, max_retries=0)
    handler = strategy._handler_registry.get_handler("KubeSwiftSandbox")
    labels = {f"{PREFIX}/request-id": ACQUIRE_ID}
    client.custom_objects_api.create_errors["denied"] = 403
    with pytest.raises(K8sAuthorizationError):
        handler._create("ns", "denied", labels, {})
    _put(client, "taken", "req-someone-else")
    with pytest.raises(K8sConflictError):
        handler._create("ns", "taken", labels, {})


# ---------------------------------------------------------------------------
# return
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("phase", ["Completed", "SomethingNew"])
async def test_a_listed_sandbox_is_never_gone(phase: str) -> None:
    client = FakeK8sClient()
    strategy = _strategy(client)
    names = list((await strategy.acquire(_request())).pending_resource_ids)  # type: ignore[union-attr]
    client.custom_objects_api.delete_namespaced_custom_object = (  # type: ignore[method-assign]
        lambda **_: {}  # a delete that never takes effect
    )
    for obj in client.custom_objects_api.sandboxes().values():
        obj["status"] = {"phase": phase}

    await strategy.return_machines(names, _return_request(names))
    outcome = await strategy.get_status(names, _return_request(names), machine_coordinates={})
    assert isinstance(outcome, Accepted)
    assert set(_statuses(outcome)) == {"shutting-down"}
    reasons = {i["status_reason"] for i in outcome.metadata["instances"]}  # type: ignore[union-attr]
    assert reasons == {f"SwiftSandbox still exists (phase {phase})"}


@pytest.mark.asyncio
async def test_an_unreadable_return_fails_after_its_wait() -> None:
    client = FakeK8sClient()
    strategy = _strategy(client, max_retries=0, return_unreadable_timeout_seconds=60)
    names = list((await strategy.acquire(_request())).pending_resource_ids)  # type: ignore[union-attr]
    client.custom_objects_api.fail_list = True
    now = datetime.now(timezone.utc)

    young = _return_request(names, created_at=now - timedelta(seconds=5))
    waiting = await strategy.get_status(names, young, machine_coordinates={})
    assert isinstance(waiting, Accepted)
    assert "failed" not in _statuses(waiting)

    old = _return_request(names, created_at=now - timedelta(seconds=120))
    timed_out = await strategy.get_status(names, old, machine_coordinates={})
    assert _statuses(timed_out) == ["failed", "failed"]
    assert timed_out.metadata["return_unreadable_timed_out"] is True  # type: ignore[union-attr]


@pytest.mark.asyncio
async def test_an_invalid_stored_namespace_is_never_used() -> None:
    client = FakeK8sClient()
    strategy = _strategy(client)
    names = list((await strategy.acquire(_request())).pending_resource_ids)  # type: ignore[union-attr]
    good, bad = names
    coordinates = {
        good: {"provider_data": {"namespace": "ns"}, "request_id": ACQUIRE_ID},
        bad: {"provider_data": {"namespace": "Bad_NS"}, "request_id": ACQUIRE_ID},
    }
    request = _return_request(names)

    outcome = await strategy.return_machines(names, request, machine_coordinates=coordinates)
    assert isinstance(outcome, Failed)
    assert outcome.metadata["provider_data"]["failed_instance_ids"] == [bad]
    assert set(client.custom_objects_api.sandboxes()) == {bad}

    status = await strategy.get_status(names, request, machine_coordinates=coordinates)
    metadata = status.metadata  # type: ignore[union-attr]
    assert metadata["invalid_placement_resource_ids"] == [bad]
    assert "unreadable_resource_ids" not in metadata
    assert {i["resource_id"]: i["status"] for i in metadata["instances"]}[bad] == "failed"
    assert client.calls == []
