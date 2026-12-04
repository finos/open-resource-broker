"""Partial terminate on the fleet, ASG and RunInstances release paths."""

from typing import Any, cast
from unittest.mock import MagicMock, Mock, patch

import boto3
import pytest
from botocore.stub import Stubber

from orb.domain.base.operation_outcome import Failed
from orb.providers.aws.exceptions.aws_exceptions import AWSInfrastructureError
from orb.providers.aws.infrastructure.handlers.asg.capacity_manager import ASGCapacityManager
from orb.providers.aws.infrastructure.handlers.asg.handler import ASGHandler
from orb.providers.aws.infrastructure.handlers.ec2_fleet.handler import EC2FleetHandler
from orb.providers.aws.infrastructure.handlers.fleet_release_lock import FleetReleaseBusyError
from orb.providers.aws.infrastructure.handlers.run_instances.handler import RunInstancesHandler
from orb.providers.aws.infrastructure.handlers.spot_fleet.handler import SpotFleetHandler
from orb.providers.aws.utilities.aws_operations import AWSOperations
from orb.providers.aws.utilities.partial_terminate import PartialTerminateError
from tests.providers.aws.unit.infrastructure.handlers.test_fleet_release_weighted_capacity import (
    _fleet_details,
    _make_ec2_release_manager,
    _make_spot_release_manager,
    _spot_fleet_config,
)

pytestmark = pytest.mark.unit

# (handler class, per-group release method, grouping method)
HANDLERS = {
    "ec2_fleet": (
        EC2FleetHandler,
        "_release_hosts_for_single_ec2_fleet",
        "_group_instances_from_mapping",
    ),
    "spot_fleet": (
        SpotFleetHandler,
        "_release_hosts_for_single_spot_fleet",
        "_group_instances_from_mapping",
    ),
    "asg": (ASGHandler, "_release_hosts_for_single_asg", "_group_instances_by_asg_from_mapping"),
}


def _handler(kind: str, aws_ops: Any = None):
    cls = HANDLERS[kind][0]
    config_port = Mock()
    config_port.get_resource_prefix.return_value = ""
    aws_client = Mock()
    return cls(
        aws_client=aws_client,
        logger=Mock(),
        aws_ops=aws_ops or AWSOperations(aws_client=aws_client, logger=Mock()),
        launch_template_manager=Mock(),
        config_port=config_port,
    )


def _groups(kind: str, **groups: list[str]) -> dict:
    key = "asg_details" if kind == "asg" else "fleet_details"
    return {name: {"instance_ids": ids, key: {}} for name, ids in groups.items()}


def _release(kind: str, handler, groups: dict, group_release: Any, ids: list[str]):
    mapping = {i: ("x", 1) for i in ids}
    _, release_method, group_method = HANDLERS[kind]
    with (
        patch.object(handler, group_method, return_value=groups),
        patch.object(handler, release_method, side_effect=group_release),
    ):
        handler.release_hosts(ids, resource_mapping=mapping)


@pytest.mark.parametrize("kind", list(HANDLERS))
@pytest.mark.parametrize(
    "failure",
    [AWSInfrastructureError("boom"), FleetReleaseBusyError("busy")],
    ids=["error", "busy"],
)
def test_failing_group_does_not_stop_the_others(kind, failure):
    handler = _handler(kind)
    groups = _groups(kind, a=["i-1", "i-2"], b=["i-3"])
    calls: list[str] = []

    def release(name, ids, details):
        calls.append(name)
        if name == "a":
            raise failure

    with pytest.raises(PartialTerminateError) as raised:
        _release(kind, handler, groups, release, ["i-1", "i-2", "i-3"])

    assert calls == ["a", "b"]
    assert raised.value.successful_ids == ["i-3"]
    assert raised.value.failed_ids == ["i-1", "i-2"]


@pytest.mark.parametrize("kind", list(HANDLERS))
def test_partial_from_one_group_reports_only_its_unaccepted_ids(kind):
    handler = _handler(kind)
    groups = _groups(kind, a=["i-1", "i-2"], b=["i-3"])

    def release(name, ids, details):
        if name == "a":
            raise PartialTerminateError(["i-1"], ["i-2"])

    with pytest.raises(PartialTerminateError) as raised:
        _release(kind, handler, groups, release, ["i-1", "i-2", "i-3"])

    assert raised.value.successful_ids == ["i-1", "i-3"]
    assert raised.value.failed_ids == ["i-2"]


@pytest.mark.parametrize("kind", list(HANDLERS))
def test_non_group_instances_short_echo_is_reported(kind):
    aws_client = Mock()
    aws_ops = AWSOperations(aws_client=aws_client, logger=Mock())
    handler = _handler(kind, aws_ops)
    aws_ops.set_retry_method(
        MagicMock(return_value={"TerminatingInstances": [{"InstanceId": "i-1"}]})
    )
    groups = {None: {"instance_ids": ["i-1", "i-2"]}}

    with pytest.raises(PartialTerminateError) as raised:
        _release(kind, handler, groups, lambda *a: None, ["i-1", "i-2"])

    assert raised.value.successful_ids == ["i-1"]
    assert raised.value.failed_ids == ["i-2"]


def test_run_instances_short_echo_is_reported():
    aws_client = Mock()
    aws_ops = AWSOperations(aws_client=aws_client, logger=Mock())
    config_port = Mock()
    config_port.get_resource_prefix.return_value = ""
    handler = RunInstancesHandler(
        aws_client=aws_client,
        logger=Mock(),
        aws_ops=aws_ops,
        launch_template_manager=Mock(),
        config_port=config_port,
    )
    aws_ops.set_retry_method(
        MagicMock(return_value={"TerminatingInstances": [{"InstanceId": "i-1"}]})
    )
    with pytest.raises(PartialTerminateError) as raised:
        handler.release_hosts(["i-1", "i-2"])
    assert raised.value.failed_ids == ["i-2"]


# ---------------------------------------------------------------------------
# Capacity restore (maintain fleets) and request-fleet teardown on retry
# ---------------------------------------------------------------------------

OVERRIDES = [{"InstanceType": "c5.xlarge", "WeightedCapacity": 4}]
ACTIVE = [
    {"InstanceId": "i-aaa", "InstanceType": "c5.xlarge"},
    {"InstanceId": "i-bbb", "InstanceType": "c5.xlarge"},
]


def _ec2(active: list[dict], target: int, fleet_type: str = "maintain") -> MagicMock:
    ec2 = MagicMock()
    ec2.describe_fleet_instances.return_value = {"ActiveInstances": active}
    ec2.describe_fleets.return_value = {"Fleets": [_fleet_details(fleet_type, target, OVERRIDES)]}
    ec2.modify_fleet.return_value = {}
    ec2.delete_fleets.return_value = {
        "SuccessfulFleetDeletions": [],
        "UnsuccessfulFleetDeletions": [],
    }
    return ec2


def test_maintain_fleet_partial_terminate_gives_back_the_unaccepted_weight():
    ec2 = _ec2(ACTIVE, target=8)  # the mock reads 8 both before and after the reduction
    mgr = _make_ec2_release_manager(ec2_client_mock=ec2)
    cast(
        MagicMock, mgr._aws_ops.terminate_instances_with_fallback
    ).side_effect = PartialTerminateError(["i-aaa"], ["i-bbb"])

    with pytest.raises(PartialTerminateError):
        mgr.release("fleet-m", ["i-aaa", "i-bbb"], _fleet_details("maintain", 8, OVERRIDES))

    targets = [
        c.kwargs["TargetCapacitySpecification"]["TotalTargetCapacity"]
        for c in ec2.modify_fleet.call_args_list
    ]
    assert targets == [0, 12]  # reduced for both, then +4 for the unaccepted i-bbb on the 8 read
    ec2.delete_fleets.assert_not_called()


def test_spot_maintain_fleet_partial_terminate_gives_back_the_unaccepted_weight():
    ec2 = MagicMock()
    ec2.describe_spot_fleet_instances.return_value = {"ActiveInstances": ACTIVE}
    config = _spot_fleet_config(
        "maintain", 8, [{"InstanceType": "c5.xlarge", "WeightedCapacity": 4}]
    )
    ec2.describe_spot_fleet_requests.return_value = {
        "SpotFleetRequestConfigs": [{"SpotFleetRequestConfig": config}]
    }
    mgr = _make_spot_release_manager(ec2_client_mock=ec2)
    cast(
        MagicMock, mgr._aws_ops.terminate_instances_with_fallback
    ).side_effect = PartialTerminateError(["i-aaa"], ["i-bbb"])
    details = {"SpotFleetRequestConfig": {**config, "TargetCapacity": 8}}

    with pytest.raises(PartialTerminateError):
        mgr.release("sfr-m", ["i-aaa", "i-bbb"], details)

    targets = [c.kwargs["TargetCapacity"] for c in ec2.modify_spot_fleet_request.call_args_list]
    assert targets == [0, 12]  # the mock reads 8 both times; +4 for the unaccepted i-bbb


def test_failed_restore_raises_an_alert_and_still_raises_the_partial():
    ec2 = _ec2(ACTIVE, target=0)
    ec2.modify_fleet.side_effect = [{}, RuntimeError("throttled")]
    mgr = _make_ec2_release_manager(ec2_client_mock=ec2)
    cast(
        MagicMock, mgr._aws_ops.terminate_instances_with_fallback
    ).side_effect = PartialTerminateError(["i-aaa"], ["i-bbb"])

    with pytest.raises(PartialTerminateError):
        mgr.release("fleet-m", ["i-aaa", "i-bbb"], _fleet_details("maintain", 8, OVERRIDES))

    events = [
        c.kwargs.get("extra", {}).get("event")
        for c in cast(MagicMock, mgr._logger).error.call_args_list
    ]
    assert "aws.fleet_capacity_restore_failed" in events


def test_restore_gives_back_only_what_the_clamp_at_zero_subtracted():
    # Target 2 is below the returned weight (8): the reduction subtracts 2, not 8.
    ec2 = _ec2(ACTIVE, target=2)
    mgr = _make_ec2_release_manager(ec2_client_mock=ec2)
    cast(
        MagicMock, mgr._aws_ops.terminate_instances_with_fallback
    ).side_effect = PartialTerminateError(["i-aaa"], ["i-bbb"])

    with pytest.raises(PartialTerminateError):
        mgr.release("fleet-m", ["i-aaa", "i-bbb"], _fleet_details("maintain", 2, OVERRIDES))

    targets = [
        c.kwargs["TargetCapacitySpecification"]["TotalTargetCapacity"]
        for c in ec2.modify_fleet.call_args_list
    ]
    assert targets == [0, 4]  # 2 (re-read) + min(4 unaccepted weight, 2 subtracted) = 4, not 6


def test_spot_restore_gives_back_only_what_the_clamp_at_zero_subtracted():
    # Target 2 is below the returned weight (8): the reduction subtracts 2, not 8.
    ec2 = MagicMock()
    ec2.describe_spot_fleet_instances.return_value = {"ActiveInstances": ACTIVE}
    config = _spot_fleet_config(
        "maintain", 2, [{"InstanceType": "c5.xlarge", "WeightedCapacity": 4}]
    )
    ec2.describe_spot_fleet_requests.return_value = {
        "SpotFleetRequestConfigs": [{"SpotFleetRequestConfig": config}]
    }
    mgr = _make_spot_release_manager(ec2_client_mock=ec2)
    cast(
        MagicMock, mgr._aws_ops.terminate_instances_with_fallback
    ).side_effect = PartialTerminateError(["i-aaa"], ["i-bbb"])

    with pytest.raises(PartialTerminateError):
        mgr.release("sfr-m", ["i-aaa", "i-bbb"], {"SpotFleetRequestConfig": config})

    targets = [c.kwargs["TargetCapacity"] for c in ec2.modify_spot_fleet_request.call_args_list]
    assert targets == [0, 4]  # 2 (re-read) + min(4 unaccepted weight, 2 subtracted) = 4, not 6


def test_doubled_drift_does_not_delete_a_maintain_fleet_with_other_members():
    # The restore failed, so the target already sits at 0 and the retry lowers it again:
    # the arithmetic now says "full return" while i-ccc still runs.
    ec2 = _ec2(ACTIVE + [{"InstanceId": "i-ccc", "InstanceType": "c5.xlarge"}], target=0)
    mgr = _make_ec2_release_manager(ec2_client_mock=ec2)

    mgr.release("fleet-m", ["i-bbb"], _fleet_details("maintain", 0, OVERRIDES))

    ec2.delete_fleets.assert_not_called()


def _request_fleet_retry(
    listing: list[str] | None, states: dict[str, str]
) -> tuple[MagicMock, Any]:
    ec2 = _ec2(
        [{"InstanceId": i, "InstanceType": "c5.xlarge"} for i in listing or []], 8, "request"
    )
    ec2.describe_instances.return_value = {
        "Reservations": [
            {"Instances": [{"InstanceId": i, "State": {"Name": s}}]} for i, s in states.items()
        ]
    }
    mgr = _make_ec2_release_manager(ec2_client_mock=ec2)
    if listing is None:
        mgr._list_fleet_instance_ids = MagicMock(return_value=None)  # type: ignore[method-assign]
    mgr.release("fleet-r", ["i-bbb"], _fleet_details("request", 8, OVERRIDES))
    return ec2, mgr


def _skipped_alerts(mgr: Any) -> list:
    return [
        c
        for c in cast(MagicMock, mgr._logger).warning.call_args_list
        if c.kwargs.get("extra", {}).get("event") == "aws.fleet_teardown_skipped"
    ]


def test_request_fleet_retry_tears_down_when_the_accepted_ids_are_shutting_down():
    ec2, mgr = _request_fleet_retry(["i-aaa", "i-bbb"], {"i-aaa": "shutting-down"})
    ec2.delete_fleets.assert_called_once()
    assert _skipped_alerts(mgr) == []


@pytest.mark.parametrize(
    "listing", [[], ["i-zzz"], None], ids=["empty", "names-no-returned-id", "unreadable"]
)
def test_request_fleet_skipped_teardown_on_ambiguous_listing_is_alerted(listing):
    ec2, mgr = _request_fleet_retry(listing, {})

    ec2.delete_fleets.assert_not_called()
    alerts = _skipped_alerts(mgr)
    assert len(alerts) == 1
    assert "fleet-r" in alerts[0].args[1] and "i-bbb" in alerts[0].args[1]


def test_request_fleet_retry_keeps_the_fleet_while_another_member_runs():
    ec2, _ = _request_fleet_retry(["i-aaa", "i-bbb"], {"i-aaa": "running"})
    ec2.delete_fleets.assert_not_called()


# ---------------------------------------------------------------------------
# ASG
# ---------------------------------------------------------------------------


def _asg_manager(autoscaling: Any, aws_ops: MagicMock):
    def retry(fn, *args, **kwargs):
        kwargs.pop("operation_type", None)
        kwargs.pop("operation_name", None)
        kwargs.pop("preserve_client_error", None)
        return fn(*args, **kwargs)

    aws_client = MagicMock()
    aws_client.autoscaling_client = autoscaling
    cleanup = MagicMock()
    manager = ASGCapacityManager(
        aws_client=aws_client,
        aws_ops=aws_ops,
        request_adapter=None,
        cleanup_on_zero_capacity_fn=cleanup,
        logger=MagicMock(),
        retry_with_backoff=retry,
        chunk_list=lambda items, n: [items[i : i + n] for i in range(0, len(items), n)],
    )
    delete_fn = MagicMock()
    manager.set_delete_asg_fn(delete_fn)
    manager.delete_fn = delete_fn  # type: ignore[attr-defined]
    return manager, cleanup


def _members(*ids: str, state: str = "InService") -> dict:
    return {
        "AutoScalingInstances": [
            {
                "InstanceId": i,
                "AutoScalingGroupName": "asg-1",
                "LifecycleState": state,
                "AvailabilityZone": "eu-west-2a",
                "HealthStatus": "HEALTHY",
                "ProtectedFromScaleIn": False,
            }
            for i in ids
        ]
    }


def test_asg_api_rejection_is_reported_and_the_group_is_kept():
    autoscaling = boto3.client("autoscaling", region_name="eu-west-2")
    aws_ops = MagicMock()
    manager, cleanup = _asg_manager(autoscaling, aws_ops)
    with Stubber(autoscaling) as stub:
        stub.add_response("describe_auto_scaling_instances", _members("i-1", "i-2"))
        stub.add_response("terminate_instance_in_auto_scaling_group", {"Activity": _activity()})
        stub.add_client_error(
            "terminate_instance_in_auto_scaling_group",
            service_error_code="ScalingActivityInProgress",
            service_message="busy",
        )
        stub.add_response(
            "describe_auto_scaling_groups",
            {"AutoScalingGroups": [_group(desired=0)]},
        )
        with pytest.raises(PartialTerminateError) as raised:
            manager.release_instances("asg-1", ["i-1", "i-2"], {"DesiredCapacity": 2, "MinSize": 0})

    assert raised.value.successful_ids == ["i-1"]
    assert raised.value.failed_ids == ["i-2"]
    manager.delete_fn.assert_not_called()  # type: ignore[attr-defined]
    cleanup.assert_not_called()


def test_asg_non_member_validation_error_falls_back_to_a_direct_terminate():
    autoscaling = boto3.client("autoscaling", region_name="eu-west-2")
    aws_ops = MagicMock()
    manager, _ = _asg_manager(autoscaling, aws_ops)
    with Stubber(autoscaling) as stub:
        stub.add_response("describe_auto_scaling_instances", _members("i-1"))
        stub.add_client_error(
            "terminate_instance_in_auto_scaling_group",
            service_error_code="ValidationError",
            service_message="Instance Id not found - No managed instance found for instance ID 'i-1'",
        )
        stub.add_response(
            "describe_auto_scaling_groups", {"AutoScalingGroups": [_group(desired=1)]}
        )
        manager.release_instances("asg-1", ["i-1"], {"DesiredCapacity": 1, "MinSize": 0})

    aws_ops.terminate_instances_with_fallback.assert_called_once()
    assert aws_ops.terminate_instances_with_fallback.call_args.args[0] == ["i-1"]


def test_asg_pending_member_is_terminated_and_verified_directly():
    autoscaling = boto3.client("autoscaling", region_name="eu-west-2")
    aws_ops = MagicMock()
    aws_ops.terminate_instances_with_fallback.side_effect = PartialTerminateError([], ["i-2"])
    manager, _ = _asg_manager(autoscaling, aws_ops)
    with Stubber(autoscaling) as stub:
        stub.add_response(
            "describe_auto_scaling_instances",
            {
                "AutoScalingInstances": _members("i-1")["AutoScalingInstances"]
                + _members("i-2", state="Pending")["AutoScalingInstances"]
            },
        )
        stub.add_response("terminate_instance_in_auto_scaling_group", {"Activity": _activity()})
        stub.add_response(
            "describe_auto_scaling_groups", {"AutoScalingGroups": [_group(desired=1)]}
        )
        with pytest.raises(PartialTerminateError) as raised:
            manager.release_instances("asg-1", ["i-1", "i-2"], {"DesiredCapacity": 2, "MinSize": 0})

    assert raised.value.successful_ids == ["i-1"]
    assert raised.value.failed_ids == ["i-2"]


def test_asg_capacity_fallback_counts_only_instances_accepted_by_the_asg_api():
    autoscaling = boto3.client("autoscaling", region_name="eu-west-2")
    aws_ops = MagicMock()
    manager, _ = _asg_manager(autoscaling, aws_ops)
    with Stubber(autoscaling) as stub:
        stub.add_response("describe_auto_scaling_instances", _members("i-1", "i-2"))
        stub.add_client_error(
            "terminate_instance_in_auto_scaling_group",
            service_error_code="ValidationError",
            service_message="Instance Id not found",
        )
        stub.add_response("terminate_instance_in_auto_scaling_group", {"Activity": _activity()})
        stub.add_client_error("describe_auto_scaling_groups", service_error_code="Throttling")
        manager.release_instances("asg-1", ["i-1", "i-2"], {"DesiredCapacity": 2, "MinSize": 0})

    # Only i-2 went through the ASG API, so 2 - 1 = 1 remains: the group is not deleted.
    manager.delete_fn.assert_not_called()  # type: ignore[attr-defined]


def _activity() -> dict:
    return {
        "ActivityId": "a-1",
        "AutoScalingGroupName": "asg-1",
        "Cause": "x",
        "StartTime": "2026-01-01T00:00:00Z",
        "StatusCode": "InProgress",
    }


def _group(desired: int) -> dict:
    return {
        "AutoScalingGroupName": "asg-1",
        "MinSize": 0,
        "MaxSize": 5,
        "DesiredCapacity": desired,
        "DefaultCooldown": 300,
        "AvailabilityZones": ["eu-west-2a"],
        "HealthCheckType": "EC2",
        "CreatedTime": "2026-01-01T00:00:00Z",
    }


# ---------------------------------------------------------------------------
# Cancel paths: a partial terminate is an error result, not a silent success
# ---------------------------------------------------------------------------


def test_asg_cancel_reports_members_that_were_not_terminated():
    handler = _handler("asg")
    handler._describe_asg_groups = MagicMock(  # type: ignore[method-assign]
        return_value=[{"Instances": [{"InstanceId": "i-1"}, {"InstanceId": "i-2"}]}]
    )
    handler._scale_asg_to_zero = MagicMock()  # type: ignore[method-assign]
    handler._delete_asg = MagicMock()  # type: ignore[method-assign]
    handler.aws_ops.terminate_instances_with_fallback = MagicMock(  # type: ignore[method-assign]
        side_effect=PartialTerminateError(["i-1"], ["i-2"])
    )

    result = handler.cancel_resource("asg-1", "req-1")

    assert isinstance(result, Failed)
    assert "may still be running" in result.error and "i-2" in result.error


def test_run_instances_cancel_reports_instances_that_were_not_terminated():
    aws_client = Mock()
    aws_ops = MagicMock()
    aws_ops.terminate_instances_with_fallback.side_effect = PartialTerminateError(["i-1"], ["i-2"])
    config_port = Mock()
    config_port.get_resource_prefix.return_value = ""
    handler = RunInstancesHandler(
        aws_client=aws_client,
        logger=Mock(),
        aws_ops=aws_ops,
        launch_template_manager=Mock(),
        config_port=config_port,
    )

    with patch(
        "orb.providers.aws.infrastructure.handlers.run_instances.handler.wait_until_visible"
    ):
        result = handler.cancel_resource_with_members("r-1", "req-1", ["i-1", "i-2"])

    assert isinstance(result, Failed)
    assert "may still be running" in result.error and "i-2" in result.error
