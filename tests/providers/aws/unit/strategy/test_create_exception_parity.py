"""One create-exception mapping for the orchestrator and AWSProviderStrategy.acquire.

In the first class execute_operation is replaced by a stub that raises. The real strategy
turns such exceptions into an error result (second class), so these rows show the shared
mapping, not live acquire behaviour.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from orb.application.ports.resilience_port import CircuitBreakerOpenError
from orb.domain.base.exceptions import (
    OperationNotSupportedError,
    ProviderNotReadyError,
    QuotaExceededError,
)
from orb.domain.base.operation_outcome import Failed
from orb.domain.base.operations import Operation, OperationType
from tests.providers.aws.outcome_parity_harness import (
    assert_create_parity,
    make_request,
    make_strategy,
    orchestrator_create,
    strategy_create,
)

EXACT_ROWS = [
    (ProviderNotReadyError("aws"), True),
    (OperationNotSupportedError("aws", "create"), False),
    (QuotaExceededError("vcpu limit"), False),
    (RuntimeError("kaput"), False),
]
TIMEOUT_ROWS = [TimeoutError("slow"), asyncio.TimeoutError()]


@pytest.mark.unit
class TestSharedMappingWithRaisingStub:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(("exc", "recoverable"), EXACT_ROWS)
    async def test_error_and_recoverable_are_equal(self, exc, recoverable):
        orchestrator = await orchestrator_create(exc)
        outcome = await strategy_create(exc)

        assert isinstance(orchestrator.outcome, Failed)
        assert isinstance(outcome, Failed)
        assert orchestrator.outcome.recoverable is recoverable
        assert outcome.recoverable is recoverable
        assert outcome.error == orchestrator.outcome.error
        assert orchestrator.error_message == orchestrator.outcome.error
        assert_create_parity(orchestrator, outcome)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("exc", TIMEOUT_ROWS)
    async def test_timeout_is_recoverable_with_the_same_prefix(self, exc):
        orchestrator = await orchestrator_create(exc)
        outcome = await strategy_create(exc)

        assert isinstance(orchestrator.outcome, Failed)
        assert isinstance(outcome, Failed)
        assert orchestrator.outcome.recoverable is True
        assert outcome.recoverable is True
        assert orchestrator.outcome.error == "Dispatch timed out after 300s"
        assert outcome.error == "Dispatch timed out"
        assert_create_parity(orchestrator, outcome)

    @pytest.mark.asyncio
    async def test_orchestrator_still_propagates_an_open_circuit_breaker(self):
        with pytest.raises(CircuitBreakerOpenError):
            await orchestrator_create(CircuitBreakerOpenError("open"))


@pytest.mark.unit
class TestRealStrategyConvertsExceptionsInsideTheCall:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("exc", [ProviderNotReadyError("aws"), TimeoutError("slow")])
    async def test_acquire_returns_the_unprefixed_create_failure(self, exc):
        strategy = make_strategy()
        strategy._initialized = True
        with patch.object(strategy, "_execute_operation_internal", AsyncMock(side_effect=exc)):
            result = await strategy.execute_operation(_create_operation())
            outcome = await strategy.acquire(make_request(), {"provider_api": "x"}, count=1)

        assert result.success is False
        assert result.error_message is not None
        assert result.error_message.startswith("AWS operation failed: ")
        assert result.error_code == "OPERATION_FAILED"
        assert outcome == Failed(error=result.error_message, recoverable=False)


@pytest.mark.unit
class TestTimeoutCarveOutIsTimeoutOnly:
    @pytest.mark.asyncio
    async def test_non_timeout_row_with_a_different_error_fails_the_parity_check(self):
        exc = RuntimeError("kaput")
        orchestrator = await orchestrator_create(exc)
        outcome = await strategy_create(exc)
        assert isinstance(outcome, Failed)
        # Same prefix-only difference as the timeout row, on a row that must match exactly.
        longer = Failed(error=outcome.error + " after 10s", recoverable=outcome.recoverable)
        with pytest.raises(AssertionError):
            assert_create_parity(orchestrator, longer)

    @pytest.mark.asyncio
    async def test_timeout_row_accepts_the_shorter_text(self):
        exc = TimeoutError("slow")
        assert_create_parity(await orchestrator_create(exc), await strategy_create(exc))


def _create_operation() -> Operation:
    return Operation(
        operation_type=OperationType.CREATE_INSTANCES,
        parameters={"template_config": {}, "count": 1, "request_id": "req-parity-1"},
        context={},
    )
