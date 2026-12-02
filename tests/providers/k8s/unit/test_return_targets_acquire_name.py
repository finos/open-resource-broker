"""Regression test: k8s return must delete the acquire-time controller.

A return request carries its own request_id and no controller name in
provider_data.  Without threading the deprovisioning operation's resource_id
(the acquire-time controller name) and origin request_id into release, the
controller-backed handlers (Deployment/StatefulSet/Job) resolve the WRONG name,
the delete 404-no-ops, and the Deployment leaks.  This test pins that the
override reaches release_hosts.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from orb.domain.base.operation_outcome import Accepted
from orb.providers.base.strategy import ProviderOperation, ProviderOperationType
from orb.providers.k8s.configuration.config import K8sProviderConfig
from orb.providers.k8s.strategy.k8s_provider_strategy import K8sProviderStrategy


def _strategy_with_mock_handler() -> tuple[K8sProviderStrategy, MagicMock]:
    fake_client = MagicMock()
    fake_client.core_v1 = MagicMock()
    strategy = K8sProviderStrategy(
        config=K8sProviderConfig(),
        logger=MagicMock(),
        kubernetes_client=fake_client,
    )
    strategy.initialize()

    handler = MagicMock()
    handler.release_hosts = AsyncMock(return_value={"deleted": ["m-0"]})
    # Force the registry to resolve our mock handler for any provider_api.
    strategy._handler_registry.get_handler = MagicMock(return_value=handler)  # type: ignore[method-assign]
    strategy._handler_registry.resolve_provider_api = MagicMock(return_value="Deployment")  # type: ignore[method-assign]
    return strategy, handler


@pytest.mark.asyncio
async def test_terminate_threads_acquire_name_into_release() -> None:
    strategy, handler = _strategy_with_mock_handler()

    # The RETURN request: its own id, and NO controller name in provider_data.
    return_request = SimpleNamespace(
        request_id="req-RETURN-9999",
        provider_data={"namespace": "default"},
    )

    op = ProviderOperation(
        operation_type=ProviderOperationType.TERMINATE_INSTANCES,
        parameters={
            "machine_ids": ["m-0"],
            # deprovisioning supplies the acquire-time controller name + origin id
            "resource_id": "orb-ACQUIRE-abc123",
            "request_id": "req-ACQUIRE-abc123",
        },
        request=return_request,
    )

    result = await strategy._handle_terminate_instances(op)
    assert result.success

    handler.release_hosts.assert_awaited_once()
    _, provider_data = handler.release_hosts.await_args[0]
    # The acquire-time controller name must reach release, NOT the return id.
    assert provider_data["deployment_name"] == "orb-ACQUIRE-abc123"
    assert provider_data["request_id"] == "req-ACQUIRE-abc123"
    assert provider_data["request_id"] != "req-RETURN-9999"


@pytest.mark.asyncio
async def test_terminate_without_resource_id_leaves_provider_data_from_request() -> None:
    """No override supplied → falls back to the request's own provider_data."""
    strategy, handler = _strategy_with_mock_handler()
    return_request = SimpleNamespace(
        request_id="req-XYZ",
        provider_data={"namespace": "default", "deployment_name": "orb-XYZ"},
    )
    op = ProviderOperation(
        operation_type=ProviderOperationType.TERMINATE_INSTANCES,
        parameters={
            "machine_ids": ["m-0"],
        },
        request=return_request,
    )
    result = await strategy._handle_terminate_instances(op)
    assert result.success
    _, provider_data = handler.release_hosts.await_args[0]
    assert provider_data["deployment_name"] == "orb-XYZ"


@pytest.mark.asyncio
async def test_status_forwards_machine_coordinates() -> None:
    strategy, _ = _strategy_with_mock_handler()
    coordinates = {"m-0": {"provider_data": {"namespace": "orb-team-a"}, "request_id": "req-1"}}
    request = SimpleNamespace(request_id="req-RET", provider_data={})
    strategy._handler_registry.get_status = AsyncMock(  # type: ignore[method-assign]
        return_value=Accepted(request_id="req-RET", pending_resource_ids=["m-0"])
    )

    await strategy._handle_get_instance_status(
        ProviderOperation(
            operation_type=ProviderOperationType.GET_INSTANCE_STATUS,
            parameters={
                "instance_ids": ["m-0"],
                "machine_coordinates": coordinates,
            },
            request=request,
        )
    )

    assert (
        strategy._handler_registry.get_status.await_args_list[0].kwargs["machine_coordinates"]
        == coordinates
    )


@pytest.mark.asyncio
async def test_terminate_forwards_machine_coordinates() -> None:
    strategy, _ = _strategy_with_mock_handler()
    coordinates = {"m-0": {"provider_data": {"namespace": "orb-team-a"}, "request_id": "req-1"}}
    strategy._handler_registry.return_machines = AsyncMock(  # type: ignore[method-assign]
        return_value=Accepted(request_id="req-RET", pending_resource_ids=["m-0"])
    )

    await strategy._handle_terminate_instances(
        ProviderOperation(
            operation_type=ProviderOperationType.TERMINATE_INSTANCES,
            parameters={
                "machine_ids": ["m-0"],
                "machine_coordinates": coordinates,
            },
            request=SimpleNamespace(request_id="req-RET", provider_data={}),
        )
    )

    assert (
        strategy._handler_registry.return_machines.await_args_list[0].kwargs["machine_coordinates"]
        == coordinates
    )


_PLACEMENTS = {
    "m-good": {"provider_data": {"namespace": "orb-team-a"}, "request_id": "req-1"},
    "m-bad": {"provider_data": {"namespace": "Bad_NS"}, "request_id": "req-1"},
}


@pytest.mark.asyncio
async def test_return_with_invalid_stored_namespace_releases_only_the_rest() -> None:
    from orb.domain.base.operation_outcome import Failed

    strategy, handler = _strategy_with_mock_handler()
    handler.release_hosts = AsyncMock(return_value={"deleted": ["m-good"]})

    outcome = await strategy._handler_registry.return_machines(
        ["m-good", "m-bad"],
        SimpleNamespace(request_id="req-RET", provider_data={}),
        machine_coordinates=_PLACEMENTS,
    )

    handler.release_hosts.assert_awaited_once()
    released, provider_data = handler.release_hosts.await_args[0]
    assert released == ["m-good"]
    assert provider_data["namespace"] == "orb-team-a"
    assert isinstance(outcome, Failed)
    assert outcome.recoverable is False
    assert outcome.metadata["provider_data"]["successful_instance_ids"] == ["m-good"]
    assert outcome.metadata["provider_data"]["failed_instance_ids"] == ["m-bad"]


@pytest.mark.asyncio
async def test_status_read_reports_the_invalid_namespace_machine_separately() -> None:
    strategy, handler = _strategy_with_mock_handler()
    handler.read_pods_for_return = MagicMock(
        return_value=SimpleNamespace(instances=[], unreadable=set())
    )

    _, unreadable, invalid, fulfilment = await strategy._handler_registry._read_return_pods(
        handler,
        ["m-good", "m-bad"],
        SimpleNamespace(request_id="req-RET", provider_data={}),
        _PLACEMENTS,
    )

    assert unreadable == set()
    assert invalid == {"m-bad"}
    # The invalid machine is still on its way out: the read is not fulfilled.
    assert fulfilment.state == "in_progress"
    assert fulfilment.pending_count == 1
    handler.read_pods_for_return.assert_called_once_with("orb-team-a", "req-1", ["m-good"])


@pytest.mark.asyncio
async def test_return_with_invalid_namespace_and_failed_delete_stays_recoverable() -> None:
    from orb.domain.base.operation_outcome import Failed

    strategy, handler = _strategy_with_mock_handler()
    handler.release_hosts = AsyncMock(return_value={"deleted": [], "failed_deletes": ["m-good"]})

    outcome = await strategy._handler_registry.return_machines(
        ["m-good", "m-bad"],
        SimpleNamespace(request_id="req-RET", provider_data={}),
        machine_coordinates=_PLACEMENTS,
    )

    assert isinstance(outcome, Failed)
    assert outcome.recoverable is True
    assert sorted(outcome.metadata["provider_data"]["failed_instance_ids"]) == ["m-bad", "m-good"]
