"""Feasibility gate: each outcome parity row must run under moto.

Every create row runs the real ``AWSProviderStrategy.execute_operation`` and asserts
the result is a success whose fulfilment flag selects Completed or Accepted. Every
return row runs a real terminate. A row that cannot run under moto is not skipped:
it becomes an explicit fixture-only row with its reason. Every row below runs, so
there are none. Two return rows need a patch: TERMINATE_INSTANCES_ERROR replaces the
terminate helper with one that raises, and the direct-client rows make the
provisioning adapter's release fail so the RunInstances fallback runs.
"""

from __future__ import annotations

import pytest

from tests.providers.aws.mocked.outcome_moto_helpers import (
    RETURN_ROWS,
    create_operation,
    launch_instances,
    prepare_return_row,
    terminate_operation,
)

# row -> (template id, requires_async_polling the handler reports)
CREATE_ROWS = {
    "SpotFleet": ("SpotFleet-Request-LowestPrice", False),
    "EC2Fleet-request": ("EC2Fleet-Request-OnDemand", False),
    "RunInstances": ("RunInstances-OnDemand", True),
    "ASG": ("ASG-OnDemand", True),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("row", sorted(CREATE_ROWS))
async def test_create_row_runs_under_moto(moto_strategy, row):
    template_id, async_polling = CREATE_ROWS[row]
    result = await moto_strategy.execute_operation(create_operation(template_id))
    assert result.success, result.error_message
    assert result.data.get("resource_ids"), result.data
    assert result.metadata["requires_async_polling"] is async_polling


@pytest.mark.asyncio
@pytest.mark.parametrize("row", RETURN_ROWS)
async def test_return_row_runs_under_moto(moto_strategy, monkeypatch, no_visibility_wait, row):
    ids = await launch_instances(moto_strategy)
    ids, provider_api = prepare_return_row(row, moto_strategy, monkeypatch, ids)

    result = await moto_strategy.execute_operation(terminate_operation(ids, provider_api))
    expected = {
        "TERMINATE_FLEET_ERROR": "TERMINATE_FLEET_ERROR",
        "TERMINATE_INSTANCES_ERROR": "TERMINATE_INSTANCES_ERROR",
    }.get(row)
    if expected:
        assert not result.success
        assert result.error_code == expected
    else:
        assert result.success, result.error_message
    if row == "direct-client-duplicate-ids":
        assert result.data["success"] is False and result.data["terminated_count"] == 1
