"""Unit tests for GetMachineMetricsHandler (dispatch and result mapping)."""

from __future__ import annotations

from contextlib import contextmanager
from unittest.mock import AsyncMock, MagicMock

import pytest

from orb.application.dto.queries import GetMachineMetricsQuery
from orb.application.queries.machine_query_handlers import GetMachineMetricsHandler
from orb.domain.base.exceptions import EntityNotFoundError, OperationNotSupportedError
from orb.domain.base.operations import OperationType
from orb.providers.base.strategy import ProviderResult

pytestmark = pytest.mark.unit

_NAMES = ["cpu_percent", "memory_percent", "network_in_bytes", "network_out_bytes"]


def _machine(provider_name: str = "aws-prod"):
    m = MagicMock()
    m.machine_id = "i-1"
    m.provider_name = provider_name
    return m


def _handler(machine, registry):
    uow = MagicMock()
    uow.machines.get_by_id.return_value = machine

    @contextmanager
    def _create():
        yield uow

    factory = MagicMock()
    factory.create_unit_of_work.side_effect = _create
    return GetMachineMetricsHandler(
        uow_factory=factory,
        logger=MagicMock(),
        error_handler=MagicMock(),
        provider_registry_service=registry,
    )


def _registry(result=None, error: Exception | None = None):
    reg = MagicMock()
    reg.execute_operation = AsyncMock(return_value=result, side_effect=error)
    return reg


@pytest.mark.asyncio
async def test_unknown_machine_raises():
    with pytest.raises(EntityNotFoundError):
        await _handler(None, _registry()).execute_query(GetMachineMetricsQuery(machine_id="x"))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "rng, window, period",
    [("1h", 3600, 300), ("6h", 21600, 300), ("24h", 86400, 300), ("7d", 604800, 3600)],
)
async def test_dispatches_to_machine_provider_with_machine_and_window(rng, window, period):
    machine = _machine("aws-prod")
    reg = _registry(ProviderResult.success_result({"source": "cloudwatch", "series": {}}))

    await _handler(machine, reg).execute_query(GetMachineMetricsQuery(machine_id="i-1", range=rng))

    provider_name, operation = reg.execute_operation.await_args.args
    assert provider_name == "aws-prod"
    assert operation.operation_type == OperationType.GET_MACHINE_METRICS
    assert operation.parameters["machine"] is machine
    assert operation.parameters["window_seconds"] == window
    assert operation.parameters["period_seconds"] == period


@pytest.mark.asyncio
async def test_maps_provider_series_and_keeps_all_four_names():
    pts = [{"ts": "2026-01-01T00:00:00+00:00", "value": 1.0}]
    data = {
        "source": "cloudwatch",
        "series": {
            "cpu_percent": {"points": pts, "reason": None},
            "memory_percent": {"points": [], "reason": "no_agent"},
        },
    }
    result = await _handler(
        _machine(), _registry(ProviderResult.success_result(data))
    ).execute_query(GetMachineMetricsQuery(machine_id="i-1"))

    assert result.source == "cloudwatch"
    assert [s["name"] for s in result.series] == _NAMES
    cpu, mem, net_in, _ = result.series
    assert cpu["available"] is True and cpu["points"] == pts and cpu["reason"] is None
    assert mem["available"] is False and mem["reason"] == "no_agent"
    assert net_in["available"] is False and net_in["points"] == []


@pytest.mark.asyncio
async def test_non_aws_provider_is_unavailable_not_an_error():
    reg = _registry(error=OperationNotSupportedError("k8s-1", OperationType.GET_MACHINE_METRICS))

    result = await _handler(_machine("k8s-1"), reg).execute_query(
        GetMachineMetricsQuery(machine_id="i-1")
    )

    assert result.source == "unavailable"
    assert [s["name"] for s in result.series] == _NAMES
    assert all(s["available"] is False and s["points"] == [] for s in result.series)
    assert {s["reason"] for s in result.series} == {"provider_unsupported"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "result, error",
    [
        (ProviderResult.error_result("boom", "X"), None),
        (None, RuntimeError("provider down")),
    ],
)
async def test_provider_failure_is_unavailable_with_error_reason(result, error):
    out = await _handler(_machine(), _registry(result, error)).execute_query(
        GetMachineMetricsQuery(machine_id="i-1")
    )
    assert out.source == "unavailable"
    assert {s["reason"] for s in out.series} == {"error"}


@pytest.mark.asyncio
async def test_permission_reason_from_provider_is_kept():
    data = {
        "source": "unavailable",
        "reason": "permission",
        "series": {n: {"points": [], "reason": "permission"} for n in _NAMES},
    }
    out = await _handler(_machine(), _registry(ProviderResult.success_result(data))).execute_query(
        GetMachineMetricsQuery(machine_id="i-1")
    )
    assert out.source == "unavailable"
    assert {s["reason"] for s in out.series} == {"permission"}
