"""Characterization of the create and terminate decisions the orchestrators make.

These rows pin what ProvisioningOrchestrationService._dispatch_single_attempt and
DeprovisioningOrchestrator._process_resource_group decide for a given provider
result. They are the reference the shared decision rules must reproduce exactly.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from orb.application.ports.resilience_port import CircuitBreakerOpenError
from orb.application.services.provisioning_orchestration_service import (
    ProvisioningOrchestrationService,
)
from orb.domain.base.exceptions import (
    OperationNotSupportedError,
    ProviderNotReadyError,
    QuotaError,
)
from orb.domain.base.operation_outcome import Accepted, Completed, Failed
from orb.domain.base.results import ProviderSelectionResult
from orb.providers.base.strategy.provider_strategy import ProviderResult
from tests.unit.application.services.test_deprovisioning_orchestrator import (
    _make_machine,
    _make_orchestrator,
)

# ---------------------------------------------------------------------------
# create decision
# ---------------------------------------------------------------------------


def _service() -> ProvisioningOrchestrationService:
    config_port = MagicMock()
    config_port.get_request_config.return_value = {"dispatch_timeout_seconds": 10.0}
    scheduler = MagicMock()
    scheduler.format_template_for_provider.return_value = {}
    breaker = MagicMock()
    breaker.has_state.return_value = False
    svc = ProvisioningOrchestrationService(
        uow_factory=MagicMock(),
        scheduler=scheduler,
        logger=MagicMock(),
        provider_selection_port=MagicMock(),
        provider_config_port=MagicMock(),
        config_port=config_port,
        circuit_breaker_factory=MagicMock(return_value=breaker),
    )
    return svc


async def _dispatch(result: ProviderResult):
    svc = _service()
    svc._provider_selection_port.execute_operation = AsyncMock(return_value=result)
    request = MagicMock()
    request.request_id = "req-1"
    request.metadata = {}
    selection = ProviderSelectionResult(
        provider_name="aws_x", provider_type="aws", selection_reason="t", confidence=1.0
    )
    return await svc._dispatch_single_attempt(MagicMock(), request, selection, count=1)


def _ok(data: Any, metadata: dict | None = None, routing_info: dict | None = None):
    return ProviderResult(
        success=True, data=data, metadata=metadata or {}, routing_info=routing_info
    )


class TestCreateDecision:
    @pytest.mark.asyncio
    async def test_sync_result_is_completed(self):
        res = await _dispatch(_ok({"resource_ids": ["fleet-1"], "instances": []}))
        assert res.outcome == Completed(
            resource_ids=["fleet-1"], metadata={"capacity_constrained": False}
        )

    @pytest.mark.asyncio
    async def test_async_polling_result_is_accepted(self):
        res = await _dispatch(
            _ok({"resource_ids": ["r-1"]}, metadata={"requires_async_polling": True})
        )
        assert res.outcome == Accepted(
            request_id="req-1",
            pending_resource_ids=["r-1"],
            metadata={"requires_async_polling": True, "capacity_constrained": False},
        )

    @pytest.mark.asyncio
    async def test_success_with_no_resource_ids_is_still_completed(self):
        res = await _dispatch(_ok({}))
        assert res.outcome == Completed(resource_ids=[], metadata={"capacity_constrained": False})

    @pytest.mark.asyncio
    async def test_metadata_wins_over_data_provider_data_and_routing_wins_over_both(self):
        res = await _dispatch(
            _ok(
                {"resource_ids": ["f"], "provider_data": {"a": "data", "b": "data", "c": "data"}},
                metadata={"a": "meta", "b": "meta"},
                routing_info={"a": "route"},
            )
        )
        assert isinstance(res.outcome, Completed)
        assert res.outcome.metadata == {
            "a": "route",
            "b": "meta",
            "c": "data",
            "capacity_constrained": False,
        }

    @pytest.mark.asyncio
    async def test_capacity_constrained_flag_is_surfaced(self):
        res = await _dispatch(_ok({"resource_ids": ["f"]}, metadata={"capacity_constrained": 1}))
        assert isinstance(res.outcome, Completed)
        assert res.outcome.metadata["capacity_constrained"] is True

    @pytest.mark.asyncio
    @pytest.mark.parametrize("legacy", ["text", ["x"], 5, None, {}])
    async def test_non_dict_or_empty_data_provider_data_is_ignored(self, legacy):
        res = await _dispatch(_ok({"resource_ids": ["f"], "provider_data": legacy}))
        assert res.outcome == Completed(
            resource_ids=["f"], metadata={"capacity_constrained": False}
        )

    @pytest.mark.asyncio
    async def test_failure_result_is_failed_not_recoverable(self):
        res = await _dispatch(
            ProviderResult(success=False, error_message="no capacity", metadata={"k": "v"})
        )
        assert res.outcome == Failed(error="no capacity", recoverable=False)
        assert res.provider_data == {"k": "v"}

    @pytest.mark.asyncio
    async def test_data_none_reaches_generic_except_and_is_failed(self):
        res = await _dispatch(_ok(None))
        assert res.success is False
        assert isinstance(res.outcome, Failed)
        assert res.outcome.recoverable is False
        assert res.outcome.error.startswith("Provisioning failed: ")
        assert res.outcome.metadata == {}
        assert res.resource_ids == []

    @pytest.mark.asyncio
    async def test_handler_failure_carries_no_ids(self):
        res = await _dispatch(
            ProviderResult(
                success=False, error_message="post-create step failed", data=None, metadata={}
            )
        )
        assert res.outcome == Failed(error="post-create step failed", recoverable=False)
        assert res.resource_ids == []

    @pytest.mark.asyncio
    async def test_outcome_metadata_is_json_safe(self):
        res = await _dispatch(
            _ok({"resource_ids": ["f"]}, metadata={"requires_async_polling": True, "n": [1, "a"]})
        )
        assert isinstance(res.outcome, Accepted)
        json.dumps(res.outcome.metadata)


# ---------------------------------------------------------------------------
# terminate decision
# ---------------------------------------------------------------------------


class TestCreateExceptionDecision:
    """What the orchestrator decides when the provider call raises."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("exc", "error", "recoverable", "counts_as_provider_failure"),
        [
            (TimeoutError("slow"), "Dispatch timed out after 10s", True, True),
            (
                ProviderNotReadyError("aws"),
                "Provider not ready: Provider 'aws' is not ready",
                True,
                False,
            ),
            (
                OperationNotSupportedError("aws", "create"),
                "Operation not supported: Provider 'aws' does not support operation 'create'",
                False,
                False,
            ),
            (QuotaError("vcpu limit"), "Quota exceeded: vcpu limit", False, True),
            (RuntimeError("kaput"), "Provisioning failed: kaput", False, True),
        ],
    )
    async def test_exception_outcome(self, exc, error, recoverable, counts_as_provider_failure):
        svc = _service()
        svc._provider_selection_port.execute_operation = AsyncMock(side_effect=exc)
        request = MagicMock()
        request.request_id = "req-1"
        request.metadata = {}
        selection = ProviderSelectionResult(
            provider_name="aws_x", provider_type="aws", selection_reason="t", confidence=1.0
        )
        res = await svc._dispatch_single_attempt(
            MagicMock(), request, selection, count=1, dispatch_timeout_seconds=10.0
        )
        assert res.success is False
        assert res.error_message == error
        assert res.outcome == Failed(error=error, recoverable=recoverable)
        assert res.counts_as_provider_failure is counts_as_provider_failure

    @pytest.mark.asyncio
    async def test_open_circuit_breaker_propagates(self):
        svc = _service()
        svc._provider_selection_port.execute_operation = AsyncMock(
            side_effect=CircuitBreakerOpenError("open")
        )
        request = MagicMock()
        request.request_id = "req-1"
        request.metadata = {}
        selection = ProviderSelectionResult(
            provider_name="aws_x", provider_type="aws", selection_reason="t", confidence=1.0
        )
        with pytest.raises(CircuitBreakerOpenError):
            await svc._dispatch_single_attempt(MagicMock(), request, selection, count=1)


async def _terminate(result: Any, ids: list[str]) -> dict[str, Any]:
    orchestrator, _ = _make_orchestrator(provider_selection_result=result)
    request = MagicMock(request_id="req-correlation")
    machines = [_make_machine(i) for i in ids]
    return await orchestrator._process_resource_group(
        "aws", "RunInstances", "res-1", machines, request
    )


class TestTerminateDecision:
    @pytest.mark.asyncio
    async def test_success_marks_every_requested_id_terminating(self):
        out = await _terminate(MagicMock(success=True, error_message=None), ["i-1", "i-2"])
        assert out == {
            "success": True,
            "partial": False,
            "terminated_instances": 2,
            "successful_instance_ids": ["i-1", "i-2"],
            "failed_instance_ids": [],
        }

    @pytest.mark.asyncio
    async def test_success_keeps_duplicate_requested_ids(self):
        out = await _terminate(MagicMock(success=True, error_message=None), ["i-1", "i-1"])
        assert out["successful_instance_ids"] == ["i-1", "i-1"]
        assert out["terminated_instances"] == 2

    @pytest.mark.asyncio
    async def test_success_ignores_data_success_false(self):
        # direct-client count mismatch: result.success True, data.success False.
        result = ProviderResult(
            success=True,
            data={"success": False, "terminated_count": 1},
            metadata={"method": "direct_client"},
        )
        out = await _terminate(result, ["i-1", "i-2"])
        assert out["success"] is True
        assert out["successful_instance_ids"] == ["i-1", "i-2"]
        assert out["failed_instance_ids"] == []

    @pytest.mark.asyncio
    async def test_failure_without_reported_ids_fails_every_requested_id(self):
        result = ProviderResult(
            success=False, error_message="fleet down", error_code="TERMINATE_FLEET_ERROR"
        )
        out = await _terminate(result, ["i-1", "i-2"])
        assert out == {
            "success": False,
            "partial": False,
            "terminated_instances": 0,
            "successful_instance_ids": [],
            "failed_instance_ids": ["i-1", "i-2"],
            "error_message": "fleet down",
        }

    @pytest.mark.asyncio
    async def test_failure_reporting_all_ok_is_trusted_as_failure(self):
        result = ProviderResult(
            success=False,
            error_message="boom",
            metadata={"provider_data": {"successful_instance_ids": ["i-1", "i-2"]}},
        )
        out = await _terminate(result, ["i-1", "i-2"])
        assert out["success"] is False
        assert out["partial"] is False
        assert out["successful_instance_ids"] == []
        assert out["failed_instance_ids"] == ["i-1", "i-2"]

    @pytest.mark.asyncio
    async def test_failure_with_only_foreign_ids_fails_every_requested_id(self):
        result = ProviderResult(
            success=False,
            error_message="boom",
            metadata={"provider_data": {"failed_instance_ids": ["i-zzz"]}},
        )
        out = await _terminate(result, ["i-1"])
        assert out["failed_instance_ids"] == ["i-1"]
        assert out["successful_instance_ids"] == []

    @pytest.mark.asyncio
    async def test_partial_with_foreign_ids_ignores_them(self):
        result = ProviderResult(
            success=False,
            error_message="partial",
            metadata={
                "provider_data": {
                    "successful_instance_ids": ["i-1", "i-foreign"],
                    "failed_instance_ids": ["i-2"],
                }
            },
        )
        out = await _terminate(result, ["i-1", "i-2"])
        assert out["partial"] is True
        assert out["successful_instance_ids"] == ["i-1"]
        assert out["failed_instance_ids"] == ["i-2"]
        assert out["terminated_instances"] == 1

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("exc", "retryable"),
        [
            (ProviderNotReadyError("aws", "not ready"), True),
            (OperationNotSupportedError("nope"), False),
        ],
    )
    async def test_not_ready_and_unsupported_fail_every_id(self, exc, retryable):
        orchestrator, port = _make_orchestrator()
        port.execute_operation = AsyncMock(side_effect=exc)
        out = await orchestrator._process_resource_group(
            "aws",
            "RunInstances",
            "res-1",
            [_make_machine("i-1"), _make_machine("i-2")],
            MagicMock(request_id="r"),
        )
        assert out["success"] is False
        assert out["partial"] is False
        assert out["successful_instance_ids"] == []
        assert out["failed_instance_ids"] == ["i-1", "i-2"]
        assert out["terminated_instances"] == 0
        assert out["retryable"] is retryable
        assert out["error_message"] == exc.message

    @pytest.mark.asyncio
    async def test_generic_exception_fails_every_id(self):
        orchestrator, port = _make_orchestrator()
        port.execute_operation = AsyncMock(side_effect=RuntimeError("kaput"))
        out = await orchestrator._process_resource_group(
            "aws",
            "RunInstances",
            "res-1",
            [_make_machine("i-1")],
            MagicMock(request_id="r"),
        )
        assert out["failed_instance_ids"] == ["i-1"]
        assert out["error_message"] == "kaput"
        assert "retryable" not in out
