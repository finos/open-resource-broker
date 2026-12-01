"""Drive the orchestrators and the AWS strategy's typed methods with one provider result.

Every comparison feeds the SAME ProviderResult object to both callers; two live runs
would create different fleet ids and prove nothing.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

from orb.application.services.provisioning_orchestration_service import (
    ProvisioningOrchestrationService,
    ProvisioningResult,
)
from orb.domain.base.operation_outcome import Accepted, Completed, Failed, OperationOutcome
from orb.domain.base.results import ProviderSelectionResult
from orb.providers.aws.configuration.config import AWSProviderConfig
from orb.providers.aws.strategy.aws_provider_strategy import AWSProviderStrategy
from orb.providers.base.strategy.provider_strategy import ProviderResult
from tests.unit.application.services.test_deprovisioning_orchestrator import (
    _make_machine,
    _make_orchestrator,
)

REQUEST_ID = "req-parity-1"


def make_request(count: int = 1) -> MagicMock:
    request = MagicMock()
    request.request_id = REQUEST_ID
    request.requested_count = count
    request.template_id = "tpl-1"
    request.provider_api = None
    request.metadata = {}
    return request


def make_strategy() -> AWSProviderStrategy:
    return AWSProviderStrategy(
        config=AWSProviderConfig(region="us-east-1"),  # type: ignore[call-arg]
        logger=MagicMock(),
        aws_client_resolver=lambda: MagicMock(),
        provider_name="aws-test",
    )


def stub_strategy(result: ProviderResult | BaseException) -> AWSProviderStrategy:
    """A strategy whose execute_operation returns (or raises) the given result."""
    strategy = make_strategy()
    if isinstance(result, BaseException):
        strategy.execute_operation = AsyncMock(side_effect=result)  # type: ignore[method-assign]
    else:
        strategy.execute_operation = AsyncMock(return_value=result)  # type: ignore[method-assign]
    return strategy


async def orchestrator_create(result: ProviderResult | BaseException) -> ProvisioningResult:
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
    if isinstance(result, BaseException):
        svc._provider_selection_port.execute_operation = AsyncMock(side_effect=result)
    else:
        svc._provider_selection_port.execute_operation = AsyncMock(return_value=result)
    selection = ProviderSelectionResult(
        provider_name="aws_x", provider_type="aws", selection_reason="t", confidence=1.0
    )
    return await svc._dispatch_single_attempt(MagicMock(), make_request(), selection, count=1)


async def strategy_create(result: ProviderResult | BaseException) -> OperationOutcome:
    return await stub_strategy(result).acquire(make_request(), {"provider_api": "x"}, count=1)


async def orchestrator_terminate(
    result: ProviderResult | BaseException, ids: list[str]
) -> dict[str, Any]:
    orchestrator, port = _make_orchestrator()
    if isinstance(result, BaseException):
        port.execute_operation = AsyncMock(side_effect=result)
    else:
        port.execute_operation = AsyncMock(return_value=result)
    machines = [_make_machine(i) for i in ids]
    return await orchestrator._process_resource_group(
        "aws", "RunInstances", "res-1", machines, MagicMock(request_id="ret-1")
    )


async def strategy_terminate(
    result: ProviderResult | BaseException, ids: list[str]
) -> OperationOutcome:
    return await stub_strategy(result).return_machines(ids, make_request())


TIMEOUT_PREFIX = "Dispatch timed out"


def assert_create_parity(orchestrator: ProvisioningResult, outcome: OperationOutcome) -> None:
    """Completed/Accepted compare exactly; Failed compares type, recoverable, error and ids.

    Both callers apply one exception mapping, so the error string is compared exactly.
    The one exception is the timeout row: the orchestrator appends its dispatch timeout
    ("Dispatch timed out after 10s") and acquire has none ("Dispatch timed out"), so those
    two compare as prefixes. The carve-out applies only when the expected string is a
    timeout string.
    """
    expected = orchestrator.outcome
    if isinstance(expected, (Completed, Accepted)):
        assert outcome == expected
        return
    assert isinstance(expected, Failed)
    assert isinstance(outcome, Failed)
    assert outcome.recoverable == expected.recoverable
    if expected.error.startswith(TIMEOUT_PREFIX):
        assert outcome.error.startswith(TIMEOUT_PREFIX)
    else:
        assert outcome.error == expected.error
    assert orchestrator.resource_ids == []
    assert set(outcome.metadata.get("resource_ids", [])) == set()
    assert set(outcome.metadata.get("instance_ids", [])) == set()


def assert_terminate_parity(group: dict[str, Any], outcome: OperationOutcome) -> None:
    """Compare the decision: succeeded ids, failed ids, partial and the terminated count."""
    if group["success"]:
        assert isinstance(outcome, Accepted)
        assert outcome.pending_resource_ids == group["successful_instance_ids"]
        assert group["failed_instance_ids"] == []
        assert group["terminated_instances"] == len(outcome.pending_resource_ids)
        return
    assert isinstance(outcome, Failed)
    assert outcome.metadata["successful_instance_ids"] == group["successful_instance_ids"]
    assert outcome.metadata["failed_instance_ids"] == group["failed_instance_ids"]
    assert outcome.metadata["partial"] == group["partial"]
    assert group["terminated_instances"] == len(group["successful_instance_ids"])
