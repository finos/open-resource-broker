"""Parity of AWSProviderStrategy.acquire/return_machines with the orchestrators, over moto.

Harness: the REAL ``AWSProviderStrategy.execute_operation`` runs exactly once per row
and its ProviderResult is captured. That same object is then replayed to the
orchestrator (through a stub provider port) and to the strategy method (through a
stubbed execute_operation). Two live runs are never compared: they create different
fleet and group ids.

Create rows compare Completed/Accepted exactly. Return rows compare the decision
(succeeded ids, failed ids, partial, terminated count) and are scoped to what the
strategy sends: it passes only instance_ids/template_id/provider_api, so the fleet and
ASG return inputs (resource_id, resource_mapping, machine_coordinates) are not
compared here. Return rows drive the orchestrator once against the real strategy with
its full parameter set; the strategy replay receives only the captured result.
Creating a SpotFleet/EC2Fleet request needs no instances, so SpotFleet and EC2Fleet
create rows have empty ``instances``.

Rows that cannot run under moto: MicroVM (no moto API; covered by the synthetic
fixture rows in tests/providers/aws/unit/strategy/test_outcome_parity.py).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import boto3
import pytest

from orb.domain.base.operation_outcome import Accepted, Completed, Failed
from orb.providers.base.strategy.provider_strategy import ProviderResult
from tests.providers.aws.mocked.outcome_moto_helpers import (
    RETURN_ROWS,
    create_operation,
    launch_instances,
    prepare_return_row,
    template_config_for,
)
from tests.providers.aws.outcome_parity_harness import (
    assert_create_parity,
    assert_terminate_parity,
    make_request,
    orchestrator_create,
)
from tests.unit.application.services.test_deprovisioning_orchestrator import (
    _make_machine,
    _make_orchestrator,
)

CREATE_ROWS = {
    "SpotFleet": ("SpotFleet-Request-LowestPrice", Completed),
    "EC2Fleet-request": ("EC2Fleet-Request-OnDemand", Completed),
    "RunInstances": ("RunInstances-OnDemand", Accepted),
    "ASG": ("ASG-OnDemand", Accepted),
}


def _replay_to(strategy, result: ProviderResult) -> None:
    strategy.execute_operation = AsyncMock(return_value=result)


@pytest.mark.asyncio
@pytest.mark.parametrize("row", sorted(CREATE_ROWS))
async def test_create_row(moto_strategy, row):
    template_id, expected_type = CREATE_ROWS[row]
    captured = await moto_strategy.execute_operation(create_operation(template_id))
    assert captured.success, captured.error_message

    orchestrator = await orchestrator_create(captured)
    _replay_to(moto_strategy, captured)
    outcome = await moto_strategy.acquire(make_request(), template_config_for(template_id), count=1)

    assert isinstance(outcome, expected_type)
    assert_create_parity(orchestrator, outcome)


@pytest.mark.asyncio
async def test_handler_failure_after_create_loses_the_fleet_id(moto_strategy):
    """The EC2Fleet handler fails after create_fleet: the fleet exists but no id is returned."""
    handler = moto_strategy._get_handler_registry()._handler_cache["EC2Fleet"]
    original = handler._create_fleet_internal

    def _create_then_break(request, template):
        created = original(request, template)
        created["metadata_updates"] = None
        return created

    with patch.object(handler, "_create_fleet_internal", _create_then_break):
        captured = await moto_strategy.execute_operation(
            create_operation("EC2Fleet-Request-OnDemand")
        )

    assert captured.success is False
    assert not (captured.data or {}).get("resource_ids")
    fleets = boto3.client("ec2", region_name="eu-west-2").describe_fleets()["Fleets"]
    assert len(fleets) == 1, "the fleet exists in the account, so its id was lost"

    orchestrator = await orchestrator_create(captured)
    _replay_to(moto_strategy, captured)
    outcome = await moto_strategy.acquire(
        make_request(), template_config_for("EC2Fleet-Request-OnDemand"), count=1
    )

    assert_create_parity(orchestrator, outcome)
    assert isinstance(outcome, Failed)
    assert outcome == orchestrator.outcome  # same function, so the string matches too


@pytest.mark.asyncio
@pytest.mark.parametrize("row", RETURN_ROWS)
async def test_return_row(moto_strategy, monkeypatch, no_visibility_wait, row):
    strategy = moto_strategy
    ids = await launch_instances(strategy)
    ids, provider_api = prepare_return_row(row, strategy, monkeypatch, ids)

    captured: list[ProviderResult] = []

    async def _forward(provider_name, operation):
        result = await strategy.execute_operation(operation)
        captured.append(result)
        return result

    orchestrator, port = _make_orchestrator()
    port.execute_operation = AsyncMock(side_effect=_forward)
    machines = [_make_machine(i) for i in ids]
    with patch(
        "orb.application.services.deprovisioning_orchestrator.load_machine_coordinates",
        return_value={},
    ):
        group = await orchestrator._process_resource_group(
            "aws", provider_api, "res-1", machines, MagicMock(request_id="ret-1")
        )
    assert len(captured) == 1

    _replay_to(strategy, captured[0])
    request = make_request()
    request.provider_api = provider_api
    outcome = await strategy.return_machines(ids, request)

    assert_terminate_parity(group, outcome)
    if row in ("adapter-success", "direct-client-success"):
        assert isinstance(outcome, Accepted)
        assert outcome.pending_resource_ids == ids
    if row in ("TERMINATE_FLEET_ERROR", "TERMINATE_INSTANCES_ERROR"):
        assert isinstance(outcome, Failed)
        assert outcome.metadata["failed_instance_ids"] == ids
        assert outcome.metadata["successful_instance_ids"] == []
    if row == "direct-client-duplicate-ids":
        # Duplicate ids collapse to one terminate call: the distinct instance is
        # terminated, so the result succeeds and every requested id is terminating.
        assert captured[0].data["success"] is True
        assert captured[0].data["terminated_count"] == 1
        assert isinstance(outcome, Accepted)
        assert outcome.pending_resource_ids == ids
