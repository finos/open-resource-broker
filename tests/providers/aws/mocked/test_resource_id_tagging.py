"""Fleets, spot requests and RunInstances instances carry ``orb:resource-id``."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock, patch

import boto3
import pytest
from botocore.exceptions import ClientError

from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.infrastructure.handlers.shared.handler_outcomes import handler_result_of
from tests.providers.aws.mocked.conftest import (
    REGION,
    _make_config_port,
    _make_logger,
    _make_moto_aws_client,
    make_run_instances_handler,
)
from tests.providers.aws.mocked.test_cli_onmoto import _make_patched_initialize, _run_orb_cli
from tests.providers.aws.mocked.test_ec2fleet_price_types import (
    _ec2_fleet_template,
    _make_handler as _make_ec2_fleet_handler,
    _make_request,
)
from tests.providers.aws.mocked.test_run_instances_gaps import _run_instances_template
from tests.providers.aws.mocked.test_spot_fleet_gaps import (
    _base_template,
    _make_spot_fleet_handler,
)
from tests.shared.response_helpers import extract_request_id

pytestmark = pytest.mark.moto

TAG_KEY = "orb:resource-id"


def _tag_values(resource_id: str) -> dict[str, str]:
    tags = boto3.client("ec2", region_name=REGION).describe_tags(
        Filters=[{"Name": "resource-id", "Values": [resource_id]}]
    )["Tags"]
    return {t["Key"]: t["Value"] for t in tags}


def _deny_instance_tagging(real: Any) -> Any:
    def create_tags(**kwargs: Any) -> Any:
        if any(r.startswith(("i-", "sir-")) for r in kwargs["Resources"]):
            raise ClientError(
                {"Error": {"Code": "UnauthorizedOperation", "Message": "denied"}}, "CreateTags"
            )
        return real(**kwargs)

    return create_tags


@pytest.fixture
def run_instances_handler(moto_aws):
    return make_run_instances_handler(_make_moto_aws_client(), _make_logger(), _make_config_port())


def test_ec2_fleet_is_tagged_with_its_own_id(moto_vpc_resources):
    handler = _make_ec2_fleet_handler(moto_vpc_resources)
    template = _ec2_fleet_template(
        moto_vpc_resources["subnet_ids"][:1], moto_vpc_resources["sg_id"], fleet_type="maintain"
    )

    result = handler_result_of(handler.acquire_hosts(_make_request(), template))

    fleet_id = result["resource_ids"][0]
    assert _tag_values(fleet_id)[TAG_KEY] == fleet_id
    assert result["provider_data"]["tag_failure"] is None


def test_spot_fleet_request_is_tagged_with_its_own_id(moto_vpc_resources):
    handler = _make_spot_fleet_handler(_make_moto_aws_client(), _make_logger(), _make_config_port())
    template = _base_template(moto_vpc_resources["subnet_ids"][0], moto_vpc_resources["sg_id"])

    result = handler_result_of(handler.acquire_hosts(_make_request(), template))

    fleet_id = result["resource_ids"][0]
    assert _tag_values(fleet_id)[TAG_KEY] == fleet_id
    assert result["provider_data"]["tag_failure"] is None


@pytest.mark.parametrize("price_type", ["ondemand", "spot"])
def test_run_instances_are_tagged_with_the_reservation_id(
    run_instances_handler, moto_vpc_resources, price_type
):
    template = _run_instances_template(
        moto_vpc_resources["subnet_ids"][0], moto_vpc_resources["sg_id"], price_type=price_type
    )

    result = handler_result_of(run_instances_handler.acquire_hosts(_make_request(), template))

    reservation_id = result["resource_ids"][0]
    assert result["instance_ids"]
    for instance_id in result["instance_ids"]:
        assert _tag_values(instance_id)[TAG_KEY] == reservation_id
    assert result["provider_data"]["tag_failure"] is None


@pytest.mark.parametrize("mode", ["warn", "fail"])
def test_tagging_failure_keeps_the_launch_and_is_recorded(
    run_instances_handler, moto_vpc_resources, mode
):
    handler = run_instances_handler
    cast(
        MagicMock, handler.config_port
    ).get_provider_config.return_value.tagging.on_tag_failure = mode
    template = _run_instances_template(
        moto_vpc_resources["subnet_ids"][0], moto_vpc_resources["sg_id"]
    )
    ec2 = handler.aws_client.ec2_client

    with patch.object(ec2, "create_tags", side_effect=_deny_instance_tagging(ec2.create_tags)):
        result = handler_result_of(handler.acquire_hosts(_make_request(), template))

    assert result["success"] is True
    assert result["instance_ids"]
    assert result["resource_ids"][0].startswith("r-")
    assert result["provider_data"]["tag_failure"] == {
        "resource_ids": result["instance_ids"],
        "error": "UnauthorizedOperation",
    }


def test_request_is_persisted_with_its_ids_when_tagging_fails(orb_config_dir, moto_aws):
    from orb.bootstrap import Application

    aws_client = _make_moto_aws_client()
    initialize = _make_patched_initialize(aws_client, _make_logger())
    ec2 = aws_client.ec2_client

    def run(args: list[str]) -> dict:
        with patch.object(Application, "initialize", initialize):
            return _run_orb_cli(args)

    with patch.object(ec2, "create_tags", side_effect=_deny_instance_tagging(ec2.create_tags)):
        created = run(
            ["machines", "request", "--template", "RunInstances-OnDemand", "--count", "1"]
        )
    request_id = extract_request_id(created)
    assert request_id

    status = run(["requests", "status", request_id])["requests"][0]
    assert status["status"] == "complete"
    assert status["machines"]
    assert all(m["result"] == "succeed" for m in status["machines"])


def _spy_tags(ec2: Any) -> Any:
    return patch.object(ec2, "create_tags", wraps=ec2.create_tags)


def _tagged(spy: Any) -> list[list[str]]:
    return [call.kwargs["Resources"] for call in spy.call_args_list]


def test_run_instances_spot_requests_are_tagged_with_the_reservation_id(
    run_instances_handler, moto_vpc_resources
):
    template = _run_instances_template(
        moto_vpc_resources["subnet_ids"][0], moto_vpc_resources["sg_id"], price_type="spot"
    )
    ec2 = run_instances_handler.aws_client.ec2_client
    response = {
        "ReservationId": "r-0123",
        "Instances": [
            {"InstanceId": "i-1", "SpotInstanceRequestId": "sir-1"},
            {"InstanceId": "i-2", "SpotInstanceRequestId": "sir-2"},
        ],
    }

    with patch.object(ec2, "run_instances", return_value=response), _spy_tags(ec2) as spy:
        result = handler_result_of(run_instances_handler.acquire_hosts(_make_request(), template))

    assert result["success"] is True
    assert _tagged(spy)[-1:] == [["i-1", "i-2", "sir-1", "sir-2"]]
    assert spy.call_args.kwargs["Tags"] == [{"Key": TAG_KEY, "Value": "r-0123"}]


def _instant_fleet_template(moto_vpc_resources: dict) -> AWSTemplate:
    return _ec2_fleet_template(
        moto_vpc_resources["subnet_ids"][:1], moto_vpc_resources["sg_id"], fleet_type="instant"
    )


def test_instant_fleet_instances_are_tagged_with_the_fleet_id(moto_vpc_resources):
    handler = _make_ec2_fleet_handler(moto_vpc_resources)
    ec2 = handler.aws_client.ec2_client
    response = {"FleetId": "fleet-0123", "Instances": [{"InstanceIds": ["i-1", "i-2"]}]}

    with patch.object(ec2, "create_fleet", return_value=response), _spy_tags(ec2) as spy:
        result = handler_result_of(
            handler.acquire_hosts(_make_request(), _instant_fleet_template(moto_vpc_resources))
        )

    assert result["success"] is True
    assert _tagged(spy)[-1:] == [["fleet-0123", "i-1", "i-2"]]
    assert spy.call_args.kwargs["Tags"] == [{"Key": TAG_KEY, "Value": "fleet-0123"}]


def test_partially_failed_instant_fleet_still_tags_its_instances(moto_vpc_resources):
    handler = _make_ec2_fleet_handler(moto_vpc_resources)
    ec2 = handler.aws_client.ec2_client
    response = {
        "FleetId": "fleet-0123",
        "Instances": [{"InstanceIds": ["i-1"]}],
        "Errors": [{"ErrorCode": "InsufficientInstanceCapacity", "ErrorMessage": "none left"}],
    }

    with patch.object(ec2, "create_fleet", return_value=response), _spy_tags(ec2) as spy:
        result = handler_result_of(
            handler.acquire_hosts(_make_request(), _instant_fleet_template(moto_vpc_resources))
        )

    assert result["success"] is True
    assert _tagged(spy)[-1:] == [["fleet-0123", "i-1"]]


@pytest.mark.parametrize("mode", ["warn", "fail"])
def test_failed_instant_fleet_is_tagged_and_keeps_its_own_error(moto_vpc_resources, mode):
    handler = _make_ec2_fleet_handler(moto_vpc_resources)
    cast(
        MagicMock, handler.config_port
    ).get_provider_config.return_value.tagging.on_tag_failure = mode
    ec2 = handler.aws_client.ec2_client
    response = {
        "FleetId": "fleet-0123",
        "Instances": [],
        "Errors": [{"ErrorCode": "InsufficientInstanceCapacity", "ErrorMessage": "none left"}],
    }
    denied = ClientError({"Error": {"Code": "AccessDenied", "Message": "no"}}, "CreateTags")

    with (
        patch.object(ec2, "create_fleet", return_value=response),
        patch.object(ec2, "create_tags", side_effect=denied) as create_tags,
    ):
        result = handler_result_of(
            handler.acquire_hosts(_make_request(), _instant_fleet_template(moto_vpc_resources))
        )

    assert create_tags.call_count == 1
    assert result["success"] is False
    assert "InsufficientInstanceCapacity" in result["error_message"]
    assert "AccessDenied" not in result["error_message"]


def test_instant_fleet_tag_failure_is_recorded_with_the_fleet_ids(moto_vpc_resources):
    handler = _make_ec2_fleet_handler(moto_vpc_resources)
    ec2 = handler.aws_client.ec2_client
    response = {"FleetId": "fleet-0123", "Instances": [{"InstanceIds": ["i-1"]}]}
    denied = ClientError({"Error": {"Code": "AccessDenied", "Message": "no"}}, "CreateTags")

    with (
        patch.object(ec2, "create_fleet", return_value=response),
        patch.object(ec2, "create_tags", side_effect=denied),
    ):
        result = handler_result_of(
            handler.acquire_hosts(_make_request(), _instant_fleet_template(moto_vpc_resources))
        )

    assert result["success"] is True
    assert result["resource_ids"] == ["fleet-0123"]
    assert result["provider_data"]["tag_failure"] == {
        "resource_ids": ["fleet-0123", "i-1"],
        "error": "AccessDenied",
    }


def test_maintain_fleet_tags_only_the_fleet(moto_vpc_resources):
    handler = _make_ec2_fleet_handler(moto_vpc_resources)
    ec2 = handler.aws_client.ec2_client
    template = _ec2_fleet_template(
        moto_vpc_resources["subnet_ids"][:1], moto_vpc_resources["sg_id"], fleet_type="maintain"
    )

    with _spy_tags(ec2) as spy:
        result = handler_result_of(handler.acquire_hosts(_make_request(), template))

    assert _tagged(spy)[-1:] == [result["resource_ids"]]


def test_status_checks_never_tag(moto_vpc_resources):
    handler = _make_ec2_fleet_handler(moto_vpc_resources)
    ec2 = handler.aws_client.ec2_client
    template = _ec2_fleet_template(
        moto_vpc_resources["subnet_ids"][:1], moto_vpc_resources["sg_id"], fleet_type="maintain"
    )
    request = _make_request(
        resource_ids=handler_result_of(handler.acquire_hosts(_make_request(), template))[
            "resource_ids"
        ]
    )

    with patch.object(ec2, "create_tags") as create_tags:
        handler.check_hosts_status(request)

    create_tags.assert_not_called()


def test_spot_fleet_status_checks_never_tag(moto_vpc_resources):
    handler = _make_spot_fleet_handler(_make_moto_aws_client(), _make_logger(), _make_config_port())
    template = _base_template(moto_vpc_resources["subnet_ids"][0], moto_vpc_resources["sg_id"])
    fleet_ids = handler_result_of(handler.acquire_hosts(_make_request(), template))["resource_ids"]
    ec2 = handler.aws_client.ec2_client

    with patch.object(ec2, "create_tags") as create_tags:
        handler.check_hosts_status(_make_request(resource_ids=fleet_ids))

    create_tags.assert_not_called()


# ---------------------------------------------------------------------------
# Instances of maintain and request EC2 Fleets and of Spot Fleets
# ---------------------------------------------------------------------------


def _module_state() -> list[Any]:
    from orb.providers.aws.infrastructure.handlers.shared import resource_id_tags

    names = ("_denied", "_tagged", "_lookup_warned")
    return [getattr(resource_id_tags, n) for n in names if hasattr(resource_id_tags, n)]


@pytest.fixture(autouse=True)
def _fresh_permission_cache():
    for store in _module_state():
        store.clear()
    yield
    for store in _module_state():
        store.clear()


def _maintain_fleet(moto_vpc_resources: dict) -> tuple[Any, list[str]]:
    handler = _make_ec2_fleet_handler(moto_vpc_resources)
    template = _ec2_fleet_template(
        moto_vpc_resources["subnet_ids"][:1], moto_vpc_resources["sg_id"], fleet_type="maintain"
    )
    result = handler_result_of(handler.acquire_hosts(_make_request(), template))
    return handler, result["resource_ids"]


def _sync(handler: Any, provider_api: str, fleet_ids: list[str]) -> list[dict]:
    """What the command-side request sync does: read the status, then tag."""
    from orb.providers.aws.infrastructure.handlers.shared import handler_outcomes
    from orb.providers.aws.infrastructure.handlers.shared.resource_id_tags import (
        tag_launched_resources,
    )

    outcome = handler.check_hosts_status(_make_request(resource_ids=fleet_ids))
    instances, _ = handler_outcomes.status_payload(outcome)
    tag_launched_resources(handler, provider_api, instances)
    return instances


def _instance_tags(instance_id: str) -> dict[str, str]:
    return _tag_values(instance_id)


def _volume_ids(instance_id: str) -> list[str]:
    reservation = boto3.client("ec2", region_name=REGION).describe_instances(
        InstanceIds=[instance_id]
    )["Reservations"][0]
    return [
        m["Ebs"]["VolumeId"]
        for m in reservation["Instances"][0].get("BlockDeviceMappings", [])
        if "Ebs" in m
    ]


def test_maintain_fleet_instances_and_volumes_are_tagged_by_the_sync(moto_vpc_resources):
    handler, fleet_ids = _maintain_fleet(moto_vpc_resources)
    ec2 = handler.aws_client.ec2_client

    with _spy_tags(ec2) as spy:
        instances = _sync(handler, "EC2Fleet", fleet_ids)

    assert instances
    for instance in instances:
        assert _instance_tags(instance["instance_id"])[TAG_KEY] == fleet_ids[0]
        volumes = _volume_ids(instance["instance_id"])
        assert volumes
        for volume_id in volumes:
            assert _tag_values(volume_id)[TAG_KEY] == fleet_ids[0]
    # volumes first, instances last
    calls = _tagged(spy)
    assert all(r.startswith("vol-") for r in calls[0])
    assert all(r.startswith("i-") for r in calls[-1])


def test_pending_instances_are_left_alone_until_their_volumes_are_reported(moto_vpc_resources):
    from orb.providers.aws.infrastructure.handlers.shared import handler_outcomes
    from orb.providers.aws.infrastructure.handlers.shared.resource_id_tags import (
        tag_launched_resources,
    )

    handler, fleet_ids = _maintain_fleet(moto_vpc_resources)
    ec2 = handler.aws_client.ec2_client
    outcome = handler.check_hosts_status(_make_request(resource_ids=fleet_ids))
    details, _ = handler_outcomes.status_payload(outcome)
    real = ec2.describe_instances

    def pending(**kwargs: Any) -> Any:
        response = real(**kwargs)
        for reservation in response["Reservations"]:
            for instance in reservation["Instances"]:
                instance["State"] = {"Code": 0, "Name": "pending"}
                instance["BlockDeviceMappings"] = []
        return response

    with patch.object(ec2, "describe_instances", side_effect=pending), _spy_tags(ec2) as spy:
        tag_launched_resources(handler, "EC2Fleet", details)
    spy.assert_not_called()
    for detail in details:
        assert TAG_KEY not in _instance_tags(detail["instance_id"])

    with _spy_tags(ec2) as spy:
        tag_launched_resources(handler, "EC2Fleet", details)
    calls = _tagged(spy)
    assert all(r.startswith("vol-") for r in calls[0])
    assert all(r.startswith("i-") for r in calls[-1])
    for detail in details:
        assert _instance_tags(detail["instance_id"])[TAG_KEY] == fleet_ids[0]


def test_second_sync_makes_no_create_tags_call(moto_vpc_resources):
    handler, fleet_ids = _maintain_fleet(moto_vpc_resources)
    _sync(handler, "EC2Fleet", fleet_ids)

    with _spy_tags(handler.aws_client.ec2_client) as spy:
        _sync(handler, "EC2Fleet", fleet_ids)

    spy.assert_not_called()


def test_spot_fleet_instances_are_tagged_by_the_sync(moto_vpc_resources):
    handler = _make_spot_fleet_handler(_make_moto_aws_client(), _make_logger(), _make_config_port())
    template = _base_template(moto_vpc_resources["subnet_ids"][0], moto_vpc_resources["sg_id"])
    fleet_ids = handler_result_of(handler.acquire_hosts(_make_request(), template))["resource_ids"]

    instances = _sync(handler, "SpotFleet", fleet_ids)

    assert instances
    for instance in instances:
        assert _instance_tags(instance["instance_id"])[TAG_KEY] == fleet_ids[0]


def test_failed_volume_tagging_leaves_the_instance_for_the_next_sync(moto_vpc_resources):
    handler, fleet_ids = _maintain_fleet(moto_vpc_resources)
    ec2 = handler.aws_client.ec2_client
    real = ec2.create_tags
    state = {"volumes_fail": True}

    def flaky(**kwargs: Any) -> Any:
        if state["volumes_fail"] and any(r.startswith("vol-") for r in kwargs["Resources"]):
            raise ClientError(
                {"Error": {"Code": "InvalidParameterValue", "Message": "boom"}}, "CreateTags"
            )
        return real(**kwargs)

    with patch.object(ec2, "create_tags", side_effect=flaky):
        first = _sync(handler, "EC2Fleet", fleet_ids)
        assert TAG_KEY not in _instance_tags(first[0]["instance_id"])
        state["volumes_fail"] = False
        _sync(handler, "EC2Fleet", fleet_ids)

    for instance in first:
        assert _instance_tags(instance["instance_id"])[TAG_KEY] == fleet_ids[0]
        for volume_id in _volume_ids(instance["instance_id"]):
            assert _tag_values(volume_id)[TAG_KEY] == fleet_ids[0]


def test_instances_outside_the_fleet_and_terminated_ones_are_untouched(moto_vpc_resources):
    handler, fleet_ids = _maintain_fleet(moto_vpc_resources)
    ec2 = handler.aws_client.ec2_client
    other = boto3.client("ec2", region_name=REGION).run_instances(
        ImageId="ami-12345678", MinCount=1, MaxCount=1
    )["Instances"][0]["InstanceId"]
    fleet_instances = [i["instance_id"] for i in _sync_details(handler, fleet_ids)]
    boto3.client("ec2", region_name=REGION).terminate_instances(InstanceIds=[fleet_instances[0]])

    with _spy_tags(ec2) as spy:
        _sync(handler, "EC2Fleet", fleet_ids)

    tagged = {r for resources in _tagged(spy) for r in resources}
    assert other not in tagged
    assert fleet_instances[0] not in tagged
    assert TAG_KEY not in _instance_tags(other)


def _sync_details(handler: Any, fleet_ids: list[str]) -> list[dict]:
    from orb.providers.aws.infrastructure.handlers.shared import handler_outcomes

    outcome = handler.check_hosts_status(_make_request(resource_ids=fleet_ids))
    return handler_outcomes.status_payload(outcome)[0]


def test_run_instances_volumes_are_tagged_by_the_sync_and_instances_are_left_alone(
    run_instances_handler, moto_vpc_resources
):
    from orb.providers.aws.infrastructure.handlers.shared.resource_id_tags import (
        tag_launched_resources,
    )

    template = _run_instances_template(
        moto_vpc_resources["subnet_ids"][0], moto_vpc_resources["sg_id"]
    )
    result = handler_result_of(run_instances_handler.acquire_hosts(_make_request(), template))
    reservation_id = result["resource_ids"][0]
    details = [{"instance_id": i, "resource_id": reservation_id} for i in result["instance_ids"]]
    volumes = [v for i in result["instance_ids"] for v in _volume_ids(i)]
    assert volumes
    assert all(TAG_KEY not in _tag_values(v) for v in volumes)

    with _spy_tags(run_instances_handler.aws_client.ec2_client) as spy:
        tag_launched_resources(run_instances_handler, "RunInstances", details)
        tag_launched_resources(run_instances_handler, "RunInstances", details)

    assert all(_tag_values(v)[TAG_KEY] == reservation_id for v in volumes)
    assert _tagged(spy) == [volumes]


def _run_instances_details(handler: Any, moto_vpc_resources: dict) -> list[dict]:
    template = _run_instances_template(
        moto_vpc_resources["subnet_ids"][0], moto_vpc_resources["sg_id"]
    )
    result = handler_result_of(handler.acquire_hosts(_make_request(), template))
    return [
        {"instance_id": i, "resource_id": result["resource_ids"][0]} for i in result["instance_ids"]
    ]


def test_second_sync_of_fully_tagged_resources_makes_no_describe_calls(
    run_instances_handler, moto_vpc_resources
):
    from orb.providers.aws.infrastructure.handlers.shared.resource_id_tags import (
        tag_launched_resources,
    )

    details = _run_instances_details(run_instances_handler, moto_vpc_resources)
    ec2 = run_instances_handler.aws_client.ec2_client

    tag_launched_resources(run_instances_handler, "RunInstances", details)
    with (
        patch.object(ec2, "describe_volumes", wraps=ec2.describe_volumes) as volumes,
        patch.object(ec2, "describe_instances", wraps=ec2.describe_instances) as instances,
    ):
        tag_launched_resources(run_instances_handler, "RunInstances", details)

    volumes.assert_not_called()
    instances.assert_not_called()


def test_denied_volume_lookup_is_warned_and_attempted_once_across_syncs(
    run_instances_handler, moto_vpc_resources
):
    from orb.providers.aws.infrastructure.handlers.shared.resource_id_tags import (
        tag_launched_resources,
    )

    details = _run_instances_details(run_instances_handler, moto_vpc_resources)
    ec2 = run_instances_handler.aws_client.ec2_client
    denied = ClientError(
        {"Error": {"Code": "UnauthorizedOperation", "Message": "denied"}}, "DescribeVolumes"
    )
    logger = cast(MagicMock, run_instances_handler._logger)
    logger.warning.reset_mock()

    with patch.object(ec2, "describe_volumes", side_effect=denied) as volumes:
        tag_launched_resources(run_instances_handler, "RunInstances", details)
        tag_launched_resources(run_instances_handler, "RunInstances", details)

    assert volumes.call_count == 1
    assert logger.warning.call_count == 1


def test_non_permission_lookup_error_is_warned_once_per_resource(
    run_instances_handler, moto_vpc_resources
):
    from orb.providers.aws.infrastructure.handlers.shared.resource_id_tags import (
        tag_launched_resources,
    )

    details = _run_instances_details(run_instances_handler, moto_vpc_resources)
    ec2 = run_instances_handler.aws_client.ec2_client
    gone = ClientError(
        {"Error": {"Code": "InvalidInstanceID.NotFound", "Message": "gone"}}, "DescribeInstances"
    )
    logger = cast(MagicMock, run_instances_handler._logger)
    logger.warning.reset_mock()

    with patch.object(ec2, "describe_instances", side_effect=gone):
        tag_launched_resources(run_instances_handler, "RunInstances", details)
        tag_launched_resources(run_instances_handler, "RunInstances", details)

    assert logger.warning.call_count == 1


def test_asg_instances_are_never_tagged_by_the_sync(run_instances_handler, moto_vpc_resources):
    from orb.providers.aws.infrastructure.handlers.shared.resource_id_tags import (
        tag_launched_resources,
    )

    template = _run_instances_template(
        moto_vpc_resources["subnet_ids"][0], moto_vpc_resources["sg_id"]
    )
    result = handler_result_of(run_instances_handler.acquire_hosts(_make_request(), template))
    instance_ids = result["instance_ids"]
    boto3.client("ec2", region_name=REGION).delete_tags(
        Resources=instance_ids, Tags=[{"Key": TAG_KEY}]
    )
    details = [{"instance_id": i, "resource_id": "orb-asg-1"} for i in instance_ids]

    with _spy_tags(run_instances_handler.aws_client.ec2_client) as spy:
        tag_launched_resources(run_instances_handler, "ASG", details)

    assert all(TAG_KEY not in _instance_tags(i) for i in instance_ids)
    assert all(not r.startswith("i-") for resources in _tagged(spy) for r in resources)


def test_unrelated_provider_apis_are_not_touched(moto_vpc_resources):
    from orb.providers.aws.infrastructure.handlers.shared.resource_id_tags import (
        tag_launched_resources,
    )

    handler, fleet_ids = _maintain_fleet(moto_vpc_resources)

    with _spy_tags(handler.aws_client.ec2_client) as spy:
        tag_launched_resources(handler, "MicroVM", _sync_details(handler, fleet_ids))

    spy.assert_not_called()


def test_denied_tagging_is_attempted_once_across_syncs_and_handlers(moto_vpc_resources):
    handler, fleet_ids = _maintain_fleet(moto_vpc_resources)
    ec2 = handler.aws_client.ec2_client
    denied = ClientError(
        {"Error": {"Code": "UnauthorizedOperation", "Message": "denied"}}, "CreateTags"
    )
    second_handler = _make_ec2_fleet_handler(moto_vpc_resources)

    with patch.object(ec2, "create_tags", side_effect=denied) as create_tags:
        first = _sync(handler, "EC2Fleet", fleet_ids)
        _sync(handler, "EC2Fleet", fleet_ids)
        with patch.object(
            second_handler.aws_client.ec2_client, "create_tags", side_effect=denied
        ) as second:
            _sync(second_handler, "EC2Fleet", fleet_ids)

    assert create_tags.call_count == 1
    second.assert_not_called()
    assert handler._logger.warning.call_count >= 1
    assert [i["status"] for i in first] == [i["status"] for i in _sync_details(handler, fleet_ids)]


def test_the_fleet_sync_asks_the_provider_to_tag_and_plain_reads_do_not(moto_vpc_resources):
    from orb.application.services.machine_sync_service import MachineSyncService

    request = SimpleNamespace(
        request_type=SimpleNamespace(value="acquire"),
        resource_ids=["fleet-1"],
        provider_api="EC2Fleet",
        template_id="t",
        requested_count=1,
        request_id="req-1",
        provider_name="aws-default",
        machine_ids=[],
    )
    service = MachineSyncService(MagicMock(), MagicMock(), MagicMock(), MagicMock())
    seen: list[dict] = []

    async def capture(self_, request, db_machines, operation_type, parameters):
        seen.append(parameters)
        return [], {}

    import asyncio

    with patch.object(MachineSyncService, "_execute_provider_fetch", capture):
        asyncio.run(service.fetch_provider_machines(request, []))
        asyncio.run(service.fetch_provider_machines(request, [], tag_resources=True))

    assert [p["tag_resources"] for p in seen] == [False, True]


@pytest.mark.parametrize("tag_resources", [True, False])
def test_describe_operation_tags_only_when_asked(moto_vpc_resources, tag_resources):
    import asyncio

    from orb.providers.aws.strategy.aws_provider_strategy import AWSProviderStrategy
    from orb.providers.base.strategy import ProviderOperation, ProviderOperationType

    handler, fleet_ids = _maintain_fleet(moto_vpc_resources)
    strategy = object.__new__(AWSProviderStrategy)
    strategy._logger = MagicMock()  # type: ignore[attr-defined]
    strategy.get_handler = lambda api: handler  # type: ignore[method-assign]
    operation = ProviderOperation(
        operation_type=ProviderOperationType.DESCRIBE_RESOURCE_INSTANCES,
        parameters={
            "resource_ids": fleet_ids,
            "provider_api": "EC2Fleet",
            "template_id": "t",
            "requested_count": 1,
            "request_id": "req-00000000-0000-0000-0000-000000000001",
            "tag_resources": tag_resources,
        },
        context={},
    )

    result = asyncio.run(strategy._handle_describe_resource_instances(operation))

    assert result.success
    for instance in result.data["instances"]:
        assert (TAG_KEY in _instance_tags(instance["instance_id"])) is tag_resources
