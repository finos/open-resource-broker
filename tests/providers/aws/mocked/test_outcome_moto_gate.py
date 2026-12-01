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
    build_moto_strategy,
    create_operation,
    terminate_operation,
)

# row -> (template id, requires_async_polling the handler reports)
CREATE_ROWS = {
    "SpotFleet": ("SpotFleet-Request-LowestPrice", False),
    "EC2Fleet-request": ("EC2Fleet-Request-OnDemand", False),
    "RunInstances": ("RunInstances-OnDemand", True),
    "ASG": ("ASG-OnDemand", True),
}


@pytest.fixture
def strategy(orb_config_dir, moto_aws):
    from tests.providers.aws.mocked.test_cqrs_control_loop import _register_provider_instances

    _register_provider_instances()
    return build_moto_strategy()


@pytest.mark.asyncio
@pytest.mark.parametrize("row", sorted(CREATE_ROWS))
async def test_create_row_runs_under_moto(strategy, row):
    template_id, async_polling = CREATE_ROWS[row]
    result = await strategy.execute_operation(create_operation(template_id))
    assert result.success, result.error_message
    assert result.data.get("resource_ids"), result.data
    assert result.metadata["requires_async_polling"] is async_polling


async def _launch(strategy, count: int = 1) -> list[str]:
    created = await strategy.execute_operation(
        create_operation("RunInstances-OnDemand", count=count)
    )
    assert created.success, created.error_message
    return [i["instance_id"] for i in created.data["instances"]]


@pytest.fixture
def no_visibility_wait(monkeypatch):
    from orb.providers.aws.services import instance_operation_service

    monkeypatch.setattr(instance_operation_service, "wait_until_visible", lambda _ec2, ids: None)


def _adapter_fails(strategy, monkeypatch) -> None:
    adapter = strategy._get_instance_service()._provisioning_adapter

    def _boom(*_a, **_k):
        raise RuntimeError("release failed")

    monkeypatch.setattr(adapter, "release_resources", _boom)


# return row -> expected error code or None; each is run for real below
RETURN_ROWS = (
    "adapter-success",
    "direct-client-success",
    "direct-client-duplicate-ids",
    "TERMINATE_FLEET_ERROR",
    "TERMINATE_INSTANCES_ERROR",
)


@pytest.mark.asyncio
@pytest.mark.parametrize("row", RETURN_ROWS)
async def test_return_row_runs_under_moto(strategy, monkeypatch, no_visibility_wait, row):
    ids = await _launch(strategy)
    provider_api = "RunInstances"
    if row != "adapter-success":
        _adapter_fails(strategy, monkeypatch)
    if row == "TERMINATE_FLEET_ERROR":
        provider_api = "EC2Fleet"
    if row == "TERMINATE_INSTANCES_ERROR":
        from orb.providers.aws.services import instance_operation_service

        def _boom(*_a, **_k):
            raise RuntimeError("client failed")

        monkeypatch.setattr(instance_operation_service, "terminate_skipping_missing", _boom)
    if row == "direct-client-duplicate-ids":
        ids = [ids[0], ids[0]]

    result = await strategy.execute_operation(terminate_operation(ids, provider_api))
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
