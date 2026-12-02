"""Maintain-fleet target restore when the terminate call fails as a whole."""

from typing import Any, cast
from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from orb.providers.aws.infrastructure.handlers.shared.fleet_partial_terminate import (
    restore_capacity,
)
from orb.providers.aws.utilities.partial_terminate import PartialTerminateError
from tests.providers.aws.unit.infrastructure.handlers.test_fleet_release_weighted_capacity import (
    _fleet_details,
    _make_ec2_release_manager,
    _make_spot_release_manager,
    _spot_fleet_config,
)

pytestmark = pytest.mark.unit

IDS = ["i-aaa", "i-bbb"]
ACTIVE = [{"InstanceId": i, "InstanceType": "c5.xlarge"} for i in IDS]
OVERRIDES = [{"InstanceType": "c5.xlarge", "WeightedCapacity": 4}]
SPECS = [{"InstanceType": "c5.xlarge", "WeightedCapacity": 4}]
BOOM = ClientError(
    {"Error": {"Code": "RequestLimitExceeded", "Message": "slow"}}, "TerminateInstances"
)


class FakeFleets:
    """Stateful EC2 stub: modify writes the target that describe reads."""

    def __init__(self, target: int, on_demand: int = 0) -> None:
        self.target = target
        self.on_demand = on_demand
        self.modifies: list[tuple[int, int | None]] = []
        self.describe_fails = False
        self.describe_calls = 0
        self.ec2 = MagicMock()
        self.ec2.describe_fleet_instances.return_value = {"ActiveInstances": ACTIVE}
        self.ec2.describe_spot_fleet_instances.return_value = {"ActiveInstances": ACTIVE}
        self.ec2.describe_fleets.side_effect = self._describe_fleets
        self.ec2.describe_spot_fleet_requests.side_effect = self._describe_spot
        self.ec2.modify_fleet.side_effect = self._modify_fleet
        self.ec2.modify_spot_fleet_request.side_effect = self._modify_spot

    def _check(self) -> None:
        self.describe_calls += 1
        if self.describe_fails:
            raise RuntimeError("throttled")

    def _describe_fleets(self, **_: Any) -> dict:
        self._check()
        return {"Fleets": [_fleet_details("maintain", self.target, OVERRIDES)]}

    def _describe_spot(self, **_: Any) -> dict:
        self._check()
        config = {**_spot_fleet_config("maintain", self.target, SPECS)}
        config["OnDemandTargetCapacity"] = self.on_demand
        return {"SpotFleetRequestConfigs": [{"SpotFleetRequestConfig": config}]}

    def _modify_fleet(self, **kw: Any) -> dict:
        self.target = kw["TargetCapacitySpecification"]["TotalTargetCapacity"]
        self.modifies.append((self.target, None))
        return {}

    def _modify_spot(self, **kw: Any) -> dict:
        self.target = kw["TargetCapacity"]
        self.on_demand = kw["OnDemandTargetCapacity"]
        self.modifies.append((self.target, self.on_demand))
        return {}


def _manager(kind: str, fleet: FakeFleets, terminate: Any = BOOM):
    make = _make_ec2_release_manager if kind == "ec2" else _make_spot_release_manager
    mgr = make(ec2_client_mock=fleet.ec2)
    cast(MagicMock, mgr._aws_ops.terminate_instances_with_fallback).side_effect = terminate
    return mgr


def _details(kind: str, fleet: FakeFleets) -> dict:
    if kind == "ec2":
        return _fleet_details("maintain", fleet.target, OVERRIDES)
    config = _spot_fleet_config("maintain", fleet.target, SPECS)
    config["OnDemandTargetCapacity"] = fleet.on_demand
    return {"SpotFleetRequestConfig": config}


def _release(kind: str, fleet: FakeFleets, mgr: Any) -> None:
    mgr.release("fleet-m", IDS, _details(kind, fleet))


KINDS = ["ec2", "spot"]


@pytest.mark.parametrize("kind", KINDS)
def test_whole_call_failure_restores_the_original_target(kind):
    fleet = FakeFleets(target=8, on_demand=6 if kind == "spot" else 0)
    mgr = _manager(kind, fleet)

    with pytest.raises(ClientError):
        _release(kind, fleet, mgr)

    assert fleet.target == 8
    assert fleet.on_demand == (6 if kind == "spot" else 0)


@pytest.mark.parametrize("kind", KINDS)
def test_retry_after_a_restored_failure_lowers_the_target_once(kind):
    fleet = FakeFleets(target=16)
    mgr = _manager(kind, fleet)
    with pytest.raises(ClientError):
        _release(kind, fleet, mgr)

    cast(MagicMock, mgr._aws_ops.terminate_instances_with_fallback).side_effect = None
    mgr.release("fleet-m", ["i-bbb"], _details(kind, fleet))

    assert fleet.target == 12  # 16 - 4 for i-bbb, not lowered for the failed call as well


@pytest.mark.parametrize("kind", KINDS)
def test_whole_call_restore_is_capped_at_what_the_clamp_subtracted(kind):
    fleet = FakeFleets(target=2)
    mgr = _manager(kind, fleet)

    with pytest.raises(ClientError):
        _release(kind, fleet, mgr)

    assert [t for t, _ in fleet.modifies] == [0, 2]  # weight 8, subtracted 2: back to 2, not 10


@pytest.mark.parametrize("kind", KINDS)
def test_failed_whole_call_restore_alerts_and_raises_the_original_error(kind):
    fleet = FakeFleets(target=8)
    mgr = _manager(kind, fleet)
    modify = fleet.ec2.modify_fleet if kind == "ec2" else fleet.ec2.modify_spot_fleet_request
    real = modify.side_effect
    calls = {"n": 0}

    def flaky(**kw: Any) -> dict:
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("throttled")
        return real(**kw)

    modify.side_effect = flaky

    with pytest.raises(ClientError):
        _release(kind, fleet, mgr)

    errors = [c for c in cast(MagicMock, mgr._logger).error.call_args_list]
    alerts = [
        c
        for c in errors
        if c.kwargs.get("extra", {}).get("event") == "aws.fleet_capacity_restore_failed"
    ]
    assert len(alerts) == 1 and "the whole call" in alerts[0].args[1]


@pytest.mark.parametrize("kind", KINDS)
def test_restore_never_raises_the_target_above_the_original_when_the_reread_fails(kind):
    fleet = FakeFleets(target=8, on_demand=6 if kind == "spot" else 0)
    mgr = _manager(kind, fleet)
    reduced_reads = fleet.describe_calls

    def terminate_then_throttle(*_: Any, **__: Any) -> None:
        fleet.describe_fails = True  # reads fail from the terminate call on, including the restore
        raise BOOM

    cast(
        MagicMock, mgr._aws_ops.terminate_instances_with_fallback
    ).side_effect = terminate_then_throttle

    with pytest.raises(ClientError):
        _release(kind, fleet, mgr)

    assert fleet.describe_calls > reduced_reads
    assert fleet.modifies[0][0] == 0
    assert all(t <= 8 for t, _ in fleet.modifies)
    assert all(od <= t for t, od in fleet.modifies if od is not None)
    assert fleet.target == 8


@pytest.mark.parametrize("kind", KINDS)
def test_restore_after_a_concurrent_target_change_adds_only_what_was_subtracted(kind):
    # The re-read succeeds and sees a target another process changed meanwhile.
    fleet = FakeFleets(target=8)
    mgr = _manager(kind, fleet)

    def terminate_while_changed(*_: Any, **__: Any) -> None:
        fleet.target = 6  # another process lowered it after our reduction (0)
        raise BOOM

    cast(
        MagicMock, mgr._aws_ops.terminate_instances_with_fallback
    ).side_effect = terminate_while_changed

    with pytest.raises(ClientError):
        _release(kind, fleet, mgr)

    assert fleet.target == 14  # 6 as read + the 8 this call subtracted; the other change is kept


def test_spot_partial_terminate_restores_the_on_demand_share():
    fleet = FakeFleets(target=8, on_demand=6)
    mgr = _manager("spot", fleet, terminate=_partial())

    with pytest.raises(PartialTerminateError):
        mgr.release("fleet-m", ["i-bbb"], _details("spot", fleet))

    assert fleet.modifies == [(4, 4), (8, 6)]  # reduced by 4, then both targets given back


def test_spot_restore_never_exceeds_the_new_total_with_on_demand():
    fleet = FakeFleets(target=8, on_demand=6)
    mgr = _manager("spot", fleet, terminate=_partial())

    with pytest.raises(PartialTerminateError):
        _release("spot", fleet, mgr)

    assert all(od <= t for t, od in fleet.modifies if od is not None)


def test_spot_on_demand_before_comes_from_the_same_reread_as_the_target():
    fleet = FakeFleets(target=8, on_demand=6)  # the details passed in below are stale
    mgr = _manager("spot", fleet)
    stale = _details("spot", fleet)
    stale["SpotFleetRequestConfig"]["OnDemandTargetCapacity"] = 2
    stale["SpotFleetRequestConfig"]["TargetCapacity"] = 3

    with pytest.raises(ClientError):
        mgr.release("fleet-m", IDS, stale)

    assert (fleet.target, fleet.on_demand) == (8, 6)


def test_ec2_fleet_modify_never_carries_an_on_demand_field():
    fleet = FakeFleets(target=8)
    mgr = _manager("ec2", fleet)

    with pytest.raises(ClientError):
        _release("ec2", fleet, mgr)

    for call in fleet.ec2.modify_fleet.call_args_list:
        assert set(call.kwargs["TargetCapacitySpecification"]) == {"TotalTargetCapacity"}


def test_restore_without_a_recorded_reduction_does_nothing():
    mgr = MagicMock()
    decision = MagicMock(requires_capacity_reduction=True)

    restore_capacity(mgr, decision, "fleet-m", {}, BOOM, {})

    mgr._raise_target_capacity.assert_not_called()
    mgr._logger.error.assert_not_called()


def _partial() -> Exception:
    return PartialTerminateError(["i-aaa"], ["i-bbb"])
