"""Parity of AWSProviderStrategy.acquire/return_machines with the orchestrators.

Rows here replay a SYNTHETIC ProviderResult (tests/providers/aws/fixtures/outcome_parity)
to both callers. The moto rows, which replay results captured from the real
execute_operation, are in tests/providers/aws/mocked/test_outcome_parity_moto.py.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from orb.domain.base.exceptions import OperationNotSupportedError, ProviderNotReadyError
from orb.domain.base.operation_outcome import Accepted, Completed, Failed
from orb.providers.base.strategy.provider_strategy import ProviderResult
from tests.providers.aws.outcome_parity_harness import (
    assert_create_parity,
    assert_terminate_parity,
    make_request,
    orchestrator_create,
    orchestrator_terminate,
    strategy_create,
    strategy_terminate,
    stub_strategy,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "outcome_parity"
CREATE_ROWS: dict[str, Any] = {
    k: v
    for k, v in json.loads((FIXTURES / "create_results.json").read_text()).items()
    if k[0] != "_"
}
_TERMINATE = json.loads((FIXTURES / "terminate_results.json").read_text())
DEFAULT_REQUESTED: list[str] = _TERMINATE["requested"]
TERMINATE_ROWS: dict[str, Any] = {
    k: v for k, v in _TERMINATE.items() if k not in ("_note", "requested")
}


@pytest.mark.unit
class TestCreateParity:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("row", sorted(CREATE_ROWS))
    async def test_fixture_row(self, row):
        result = ProviderResult(**CREATE_ROWS[row]["result"])
        orchestrator = await orchestrator_create(result)
        outcome = await strategy_create(result)

        assert type(outcome).__name__ == CREATE_ROWS[row]["expect"]
        assert_create_parity(orchestrator, outcome)
        if isinstance(outcome, Failed):
            # Same function on both sides, so the string is compared exactly.
            assert outcome.error == orchestrator.outcome.error  # type: ignore[union-attr]
        else:
            json.dumps(outcome.metadata)

    @pytest.mark.asyncio
    async def test_data_none_fails_in_both_callers(self):
        result = ProviderResult(success=True, data=None, metadata={})
        orchestrator = await orchestrator_create(result)
        outcome = await strategy_create(result)

        assert_create_parity(orchestrator, outcome)
        # The error strings differ by design and are asserted separately.
        assert isinstance(orchestrator.outcome, Failed)
        assert orchestrator.outcome.error.startswith("Provisioning failed: ")
        assert isinstance(outcome, Failed)
        assert "NoneType" in outcome.error
        assert outcome.metadata == {}

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("exc", "orchestrator_recoverable"),
        [(TimeoutError("slow"), True), (ProviderNotReadyError("aws"), True)],
    )
    async def test_exception_mapping_is_not_shared(self, exc, orchestrator_recoverable):
        """Create exceptions are mapped by the orchestrator only (tracked follow-up)."""
        orchestrator = await orchestrator_create(exc)
        outcome = await strategy_create(exc)

        assert isinstance(orchestrator.outcome, Failed)
        assert orchestrator.outcome.recoverable is orchestrator_recoverable
        assert isinstance(outcome, Failed)
        assert outcome.recoverable is False
        assert outcome.error == str(exc)

    @pytest.mark.asyncio
    async def test_failure_after_create_carries_the_created_ids(self):
        result = ProviderResult(
            success=True,
            data={
                "resource_ids": ["sfr-1"],
                "instances": [{"instance_id": "i-1"}, {"instance_id": "i-2"}],
            },
            metadata={"requires_async_polling": False},
        )
        with patch(
            "orb.providers.aws.strategy.aws_provider_strategy.create_outcome",
            side_effect=RuntimeError("derivation failed"),
        ):
            outcome = await stub_strategy(result).acquire(make_request(), {"x": 1})

        assert outcome == Failed(
            error="derivation failed",
            recoverable=False,
            metadata={"resource_ids": ["sfr-1"], "instance_ids": ["i-1", "i-2"]},
        )

    @pytest.mark.asyncio
    async def test_acquire_passes_template_config_and_count_to_the_operation(self):
        strategy = stub_strategy(ProviderResult(success=True, data={"resource_ids": []}))
        await strategy.acquire(make_request(count=5), {"provider_api": "EC2Fleet"}, count=2)
        operation = strategy.execute_operation.call_args.args[0]  # type: ignore[attr-defined]
        assert operation.parameters["template_config"] == {"provider_api": "EC2Fleet"}
        assert operation.parameters["count"] == 2

    @pytest.mark.asyncio
    async def test_count_defaults_to_the_requested_count(self):
        strategy = stub_strategy(ProviderResult(success=True, data={"resource_ids": []}))
        await strategy.acquire(make_request(count=5), {"x": 1})
        operation = strategy.execute_operation.call_args.args[0]  # type: ignore[attr-defined]
        assert operation.parameters["count"] == 5

    @pytest.mark.asyncio
    async def test_spot_and_request_fleets_are_not_reported_as_accepted(self):
        for row in ("SpotFleet request (async false, no instances)",):
            outcome = await strategy_create(ProviderResult(**CREATE_ROWS[row]["result"]))
            assert isinstance(outcome, Completed)
            assert not isinstance(outcome, Accepted)


@pytest.mark.unit
class TestTerminateParity:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("row", sorted(TERMINATE_ROWS))
    async def test_fixture_row(self, row):
        spec = TERMINATE_ROWS[row]
        requested = spec.get("requested", DEFAULT_REQUESTED)
        result = ProviderResult(**spec["result"])

        group = await orchestrator_terminate(result, requested)
        outcome = await strategy_terminate(result, requested)

        assert_terminate_parity(group, outcome)
        expected = spec["expect"]
        assert group["successful_instance_ids"] == expected["successful_instance_ids"]
        assert group["failed_instance_ids"] == expected["failed_instance_ids"]
        assert group["partial"] == expected["partial"]
        json.dumps(outcome.metadata)

    @pytest.mark.asyncio
    async def test_duplicate_ids_are_kept_on_success(self):
        spec = TERMINATE_ROWS["duplicate requested ids"]
        result = ProviderResult(**spec["result"])
        group = await orchestrator_terminate(result, spec["requested"])
        assert group["successful_instance_ids"] == ["i-1", "i-1"]
        assert group["terminated_instances"] == 2

    @pytest.mark.asyncio
    async def test_count_mismatch_is_reported_terminating(self):
        """Pins today's behaviour for #1033; the fix changes this row on purpose."""
        result = ProviderResult(**TERMINATE_ROWS["count mismatch (data.success false)"]["result"])
        group = await orchestrator_terminate(result, DEFAULT_REQUESTED)
        outcome = await strategy_terminate(result, DEFAULT_REQUESTED)
        assert group["successful_instance_ids"] == DEFAULT_REQUESTED
        assert outcome == Accepted(
            request_id="req-parity-1",
            pending_resource_ids=DEFAULT_REQUESTED,
            metadata={"method": "direct_client"},
        )

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("exc", "retryable"),
        [
            (ProviderNotReadyError("aws"), True),
            (OperationNotSupportedError("aws"), False),
            (RuntimeError("kaput"), None),
        ],
    )
    async def test_exception_rows(self, exc, retryable):
        group = await orchestrator_terminate(exc, DEFAULT_REQUESTED)
        outcome = await strategy_terminate(exc, DEFAULT_REQUESTED)

        assert_terminate_parity(group, outcome)
        assert group["successful_instance_ids"] == []
        assert group["failed_instance_ids"] == DEFAULT_REQUESTED
        # retryable and error_message are orchestrator presentation, not the decision.
        assert group.get("retryable") is retryable
