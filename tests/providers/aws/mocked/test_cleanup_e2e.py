"""End-to-end cleanup verification tests against moto-mocked AWS.

Verifies the full cleanup chain for every resource type:
  acquire_hosts() -> cancel/release -> assert backing resource gone -> assert LT gone

One test per resource type:
  - ASG
  - EC2Fleet maintain
  - EC2Fleet request (parametrised over requested_count [1, 2])
  - EC2Fleet instant
  - SpotFleet maintain
  - SpotFleet request (parametrised over requested_count [1, 2])

The request-type fleets are exercised at requested_count=2 as well as 1 because
live failures at capacity=2 exposed a fleet-cancellation bug that only triggers
with 2+ instances; the count=2 variants guard the full-teardown path.

Moto limitations accounted for:
- SpotFleet: describe_spot_fleet_requests returns empty Tags/TagSpecifications, so
  _maybe_cleanup_launch_template cannot find orb:request-id from fleet tags.
  Workaround: call handler._delete_orb_launch_template(request_id) directly after
  cancel_resource to exercise that path end-to-end.
- EC2Fleet instant: moto does not auto-delete instant fleets (real AWS does).
  Only LT deletion is asserted; fleet state is not checked.
- Mock lt_manager tags every created LT with orb:request-id and orb:managed-by so
  _delete_orb_launch_template can find and verify ownership before deleting.
"""

from typing import Any
from unittest.mock import MagicMock

import boto3
import pytest

from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.infrastructure.aws_client import AWSClient
from orb.providers.aws.infrastructure.aws_handler_factory import AWSHandlerFactory
from orb.providers.aws.infrastructure.handlers.asg.handler import ASGHandler
from orb.providers.aws.infrastructure.handlers.ec2_fleet.handler import EC2FleetHandler
from orb.providers.aws.infrastructure.handlers.shared.handler_outcomes import handler_result_of
from orb.providers.aws.infrastructure.handlers.spot_fleet.handler import SpotFleetHandler
from orb.providers.aws.infrastructure.launch_template.manager import (
    AWSLaunchTemplateManager,
    LaunchTemplateResult,
)
from orb.providers.aws.utilities.aws_operations import AWSOperations

pytestmark = [pytest.mark.moto]

REGION = "eu-west-2"
SPOT_FLEET_ROLE = (
    "arn:aws:iam::123456789012:role/aws-service-role/"
    "spotfleet.amazonaws.com/AWSServiceRoleForEC2SpotFleet"
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_logger() -> Any:
    logger = MagicMock()
    logger.debug = MagicMock()
    logger.info = MagicMock()
    logger.warning = MagicMock()
    logger.error = MagicMock()
    return logger


def _make_cleanup_config_port(prefix: str = "") -> Any:
    """Config port with cleanup fully enabled — distinct from the disabled default."""
    from orb.config.schemas.cleanup_schema import CleanupConfig
    from orb.config.schemas.provider_strategy_schema import ProviderDefaults

    config_port = MagicMock()
    config_port.get_resource_prefix.return_value = prefix
    provider_defaults = ProviderDefaults(
        cleanup=CleanupConfig(
            enabled=True,
            delete_launch_template=True,
            dry_run=False,
        ).model_dump()
    )
    provider_config = MagicMock()
    provider_config.provider_defaults = {"aws": provider_defaults}
    config_port.get_provider_config.return_value = provider_config
    return config_port


def _make_aws_client(region: str = REGION) -> AWSClient:
    aws_client = MagicMock(spec=AWSClient)
    aws_client.ec2_client = boto3.client("ec2", region_name=region)
    aws_client.autoscaling_client = boto3.client("autoscaling", region_name=region)
    aws_client.sts_client = boto3.client("sts", region_name=region)
    return aws_client


def _make_request(
    request_id: str = "req-cleanup-001",
    requested_count: int = 1,
    resource_ids: list[str] | None = None,
    provider_data: dict | None = None,
) -> Any:
    req = MagicMock()
    req.request_id = request_id
    req.requested_count = requested_count
    req.template_id = "tpl-cleanup"
    req.metadata = {}
    req.resource_ids = resource_ids or []
    req.provider_data = provider_data or {}
    req.provider_api = None
    return req


def _make_tagged_lt_manager(aws_client: AWSClient, logger: Any) -> AWSLaunchTemplateManager:
    """Mock LT manager that tags every created LT with orb:request-id and orb:managed-by.

    The tags are required so _delete_orb_launch_template can find the LT via
    describe_launch_templates(Filters=[tag:orb:request-id]) and verify ownership
    via the orb:managed-by tag before deleting.
    """
    lt_manager = MagicMock(spec=AWSLaunchTemplateManager)

    def _create_or_update(template: AWSTemplate, request: Any) -> LaunchTemplateResult:
        lt_name = f"{request.request_id}-{template.template_id}"
        try:
            resp = aws_client.ec2_client.create_launch_template(
                LaunchTemplateName=lt_name,
                LaunchTemplateData={
                    "ImageId": template.image_id or "ami-12345678",
                    "InstanceType": (
                        next(iter(template.machine_types.keys()))
                        if template.machine_types
                        else "t3.medium"
                    ),
                    "NetworkInterfaces": [
                        {
                            "DeviceIndex": 0,
                            "SubnetId": template.subnet_ids[0] if template.subnet_ids else "",
                            "Groups": template.security_group_ids or [],
                            "AssociatePublicIpAddress": False,
                        }
                    ],
                },
                TagSpecifications=[
                    {
                        "ResourceType": "launch-template",
                        "Tags": [
                            {"Key": "orb:request-id", "Value": str(request.request_id)},
                            {"Key": "orb:managed-by", "Value": "open-resource-broker"},
                        ],
                    }
                ],
            )
            lt_id = resp["LaunchTemplate"]["LaunchTemplateId"]
            version = str(resp["LaunchTemplate"]["LatestVersionNumber"])
        except Exception:
            lt_id = "lt-mock"
            version = "1"
        return LaunchTemplateResult(
            template_id=lt_id,
            version=version,
            template_name=lt_name,
            is_new_template=True,
        )

    lt_manager.create_or_update_launch_template.side_effect = _create_or_update
    return lt_manager


def _make_factory(aws_client: AWSClient, logger: Any, config_port: Any) -> AWSHandlerFactory:
    """Build an AWSHandlerFactory with tagged LT manager and SpotFleet moto patch."""
    from orb.providers.aws.domain.template.value_objects import ProviderApi
    from orb.providers.aws.infrastructure.handlers.run_instances.handler import RunInstancesHandler

    lt_manager = _make_tagged_lt_manager(aws_client, logger)
    aws_ops = AWSOperations(aws_client, logger, config_port)

    factory = AWSHandlerFactory(aws_client=aws_client, logger=logger, config=config_port)

    factory._handlers[ProviderApi.ASG.value] = ASGHandler(
        aws_client=aws_client,
        logger=logger,
        aws_ops=aws_ops,
        launch_template_manager=lt_manager,
        config_port=config_port,
    )
    factory._handlers[ProviderApi.EC2_FLEET.value] = EC2FleetHandler(
        aws_client=aws_client,
        logger=logger,
        aws_ops=aws_ops,
        launch_template_manager=lt_manager,
        config_port=config_port,
    )
    factory._handlers[ProviderApi.RUN_INSTANCES.value] = RunInstancesHandler(
        aws_client=aws_client,
        logger=logger,
        aws_ops=aws_ops,
        launch_template_manager=lt_manager,
        config_port=config_port,
    )

    spot_handler = SpotFleetHandler(
        aws_client=aws_client,
        logger=logger,
        aws_ops=aws_ops,
        launch_template_manager=lt_manager,
        config_port=config_port,
    )
    # Strip instance TagSpecifications that moto rejects, and ensure AllocationStrategy present
    original_build = spot_handler._config_builder.build

    def _patched_spot_build(
        template: AWSTemplate,
        request: Any,
        lt_id: str,
        lt_version: str,
    ) -> dict[str, Any]:
        config = original_build(
            template=template, request=request, lt_id=lt_id, lt_version=lt_version
        )
        tag_specs = config.get("TagSpecifications", [])
        config["TagSpecifications"] = [
            ts for ts in tag_specs if ts.get("ResourceType") != "instance"
        ]
        if "AllocationStrategy" not in config:
            config["AllocationStrategy"] = "lowestPrice"
        return config

    spot_handler._config_builder.build = _patched_spot_build  # type: ignore[method-assign]
    factory._handlers[ProviderApi.SPOT_FLEET.value] = spot_handler

    return factory


def _assert_no_lt_for_request(ec2_client: Any, request_id: str) -> None:
    """Assert that no launch template tagged with orb:request-id=<request_id> exists."""
    resp = ec2_client.describe_launch_templates(
        Filters=[{"Name": "tag:orb:request-id", "Values": [request_id]}]
    )
    templates = resp.get("LaunchTemplates", [])
    assert templates == [], (
        f"Expected 0 launch templates for request {request_id!r}, "
        f"found {len(templates)}: {[t['LaunchTemplateName'] for t in templates]}"
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def aws_client(moto_aws):
    return _make_aws_client()


@pytest.fixture
def subnet_id(moto_vpc_resources):
    return moto_vpc_resources["subnet_ids"][0]


@pytest.fixture
def sg_id(moto_vpc_resources):
    return moto_vpc_resources["sg_id"]


@pytest.fixture
def ec2(moto_aws):
    return boto3.client("ec2", region_name=REGION)


@pytest.fixture
def autoscaling(moto_aws):
    return boto3.client("autoscaling", region_name=REGION)


# ---------------------------------------------------------------------------
# Template factories
# ---------------------------------------------------------------------------


def _asg_template(subnet_id: str, sg_id: str) -> AWSTemplate:
    return AWSTemplate(
        template_id="tpl-asg-cleanup",
        name="test-asg-cleanup",
        provider_api="ASG",
        machine_types={"t3.micro": 1},
        image_id="ami-12345678",
        max_instances=5,
        price_type="ondemand",
        subnet_ids=[subnet_id],
        security_group_ids=[sg_id],
        tags={"Environment": "test"},
    )


def _ec2_fleet_template(subnet_id: str, sg_id: str, fleet_type: str) -> AWSTemplate:
    return AWSTemplate(
        template_id=f"tpl-fleet-{fleet_type}-cleanup",
        name=f"test-fleet-{fleet_type}-cleanup",
        provider_api="EC2Fleet",
        machine_types={"t3.micro": 1},
        image_id="ami-12345678",
        max_instances=5,
        price_type="ondemand",
        fleet_type=fleet_type,
        subnet_ids=[subnet_id],
        security_group_ids=[sg_id],
        tags={"Environment": "test"},
    )


def _spot_fleet_template(subnet_id: str, sg_id: str, fleet_type: str) -> AWSTemplate:
    return AWSTemplate(
        template_id=f"tpl-spot-{fleet_type}-cleanup",
        name=f"test-spot-{fleet_type}-cleanup",
        provider_api="SpotFleet",
        machine_types={"t3.micro": 1},
        image_id="ami-12345678",
        max_instances=5,
        price_type="spot",
        fleet_type=fleet_type,
        fleet_role=SPOT_FLEET_ROLE,
        allocation_strategy="lowest_price",
        subnet_ids=[subnet_id],
        security_group_ids=[sg_id],
        tags={"Environment": "test"},
    )


# ---------------------------------------------------------------------------
# ASG cleanup
# ---------------------------------------------------------------------------


def test_asg_cleanup_deletes_asg_and_lt(aws_client, subnet_id, sg_id, autoscaling, ec2):
    """acquire + cancel_resource deletes the ASG and its launch template."""
    req_id = "cleanup-asg-001"
    logger = _make_logger()
    config_port = _make_cleanup_config_port()
    factory = _make_factory(aws_client, logger, config_port)

    handler = factory.create_handler("ASG")
    template = _asg_template(subnet_id, sg_id)
    request = _make_request(request_id=req_id, requested_count=1)

    # Acquire
    result: dict = handler_result_of(handler.acquire_hosts(request, template))  # type: ignore[assignment]
    assert result["success"] is True
    asg_name = result["resource_ids"][0]

    # Verify ASG exists
    resp = autoscaling.describe_auto_scaling_groups(AutoScalingGroupNames=[asg_name])
    assert len(resp["AutoScalingGroups"]) == 1

    # Verify LT exists
    lt_resp = ec2.describe_launch_templates(
        Filters=[{"Name": "tag:orb:request-id", "Values": [req_id]}]
    )
    assert len(lt_resp["LaunchTemplates"]) == 1

    # Cancel (deletes ASG + LT)
    cancel_result = handler_result_of(handler.cancel_resource(asg_name, req_id))
    assert cancel_result["status"] == "success"

    # Assert ASG gone
    resp = autoscaling.describe_auto_scaling_groups(AutoScalingGroupNames=[asg_name])
    assert resp["AutoScalingGroups"] == [], f"ASG {asg_name!r} still exists after cancel_resource"

    # Assert LT gone
    _assert_no_lt_for_request(ec2, req_id)


# ---------------------------------------------------------------------------
# EC2Fleet maintain cleanup
# ---------------------------------------------------------------------------


def test_ec2_fleet_maintain_cleanup_deletes_fleet_and_lt(aws_client, subnet_id, sg_id, ec2):
    """acquire + cancel_resource deletes a maintain-type EC2 Fleet and its LT."""
    req_id = "cleanup-fleet-maintain-001"
    logger = _make_logger()
    config_port = _make_cleanup_config_port()
    factory = _make_factory(aws_client, logger, config_port)

    handler = factory.create_handler("EC2Fleet")
    template = _ec2_fleet_template(subnet_id, sg_id, fleet_type="maintain")
    request = _make_request(request_id=req_id, requested_count=1)

    # Acquire
    result: dict = handler_result_of(handler.acquire_hosts(request, template))  # type: ignore[assignment]
    assert result["success"] is True
    fleet_id = result["resource_ids"][0]

    # Verify fleet exists and is active
    resp = ec2.describe_fleets(FleetIds=[fleet_id])
    assert len(resp["Fleets"]) == 1
    assert resp["Fleets"][0]["FleetState"] in ("active", "modifying", "submitted")

    # Verify LT exists
    lt_resp = ec2.describe_launch_templates(
        Filters=[{"Name": "tag:orb:request-id", "Values": [req_id]}]
    )
    assert len(lt_resp["LaunchTemplates"]) == 1

    # Cancel (deletes fleet + LT via _maybe_cleanup_launch_template reading fleet Tags)
    cancel_result = handler_result_of(handler.cancel_resource(fleet_id, req_id))
    assert cancel_result["status"] == "success"

    # Assert fleet deleted
    resp = ec2.describe_fleets(FleetIds=[fleet_id])
    fleet_states = [f["FleetState"] for f in resp["Fleets"]]
    assert all(s in ("deleted", "deleted_running", "deleted_terminating") for s in fleet_states), (
        f"Fleet {fleet_id!r} not in deleted state after cancel_resource; states: {fleet_states}"
    )

    # Assert LT gone
    _assert_no_lt_for_request(ec2, req_id)


# ---------------------------------------------------------------------------
# EC2Fleet request cleanup
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("requested_count", [1, 2])
def test_ec2_fleet_request_cleanup_deletes_fleet_and_lt(
    aws_client, subnet_id, sg_id, ec2, requested_count
):
    """acquire + cancel_resource deletes a request-type EC2 Fleet and its LT.

    Parametrised over requested_count [1, 2]: live failures at capacity=2 exposed
    the fleet-cancellation bug that only triggers with 2+ instances, so the
    count=2 variant guards that a full cancel still tears the fleet down.
    """
    req_id = f"cleanup-fleet-request-{requested_count:03d}"
    logger = _make_logger()
    config_port = _make_cleanup_config_port()
    factory = _make_factory(aws_client, logger, config_port)

    handler = factory.create_handler("EC2Fleet")
    template = _ec2_fleet_template(subnet_id, sg_id, fleet_type="request")
    request = _make_request(request_id=req_id, requested_count=requested_count)

    # Acquire
    result: dict = handler_result_of(handler.acquire_hosts(request, template))  # type: ignore[assignment]
    assert result["success"] is True
    fleet_id = result["resource_ids"][0]

    # Verify fleet exists and requested TotalTargetCapacity matches requested_count
    resp = ec2.describe_fleets(FleetIds=[fleet_id])
    assert len(resp["Fleets"]) == 1
    assert (
        resp["Fleets"][0]["TargetCapacitySpecification"]["TotalTargetCapacity"] == requested_count
    )

    # Verify LT exists
    lt_resp = ec2.describe_launch_templates(
        Filters=[{"Name": "tag:orb:request-id", "Values": [req_id]}]
    )
    assert len(lt_resp["LaunchTemplates"]) == 1

    # Cancel
    cancel_result = handler_result_of(handler.cancel_resource(fleet_id, req_id))
    assert cancel_result["status"] == "success"

    # Assert fleet fully torn down: deleted state OR target capacity driven to 0
    resp = ec2.describe_fleets(FleetIds=[fleet_id])
    for fleet in resp["Fleets"]:
        state = fleet["FleetState"]
        target = fleet.get("TargetCapacitySpecification", {}).get("TotalTargetCapacity")
        assert state in ("deleted", "deleted_running", "deleted_terminating") or target == 0, (
            f"Fleet {fleet_id!r} not torn down; state={state!r}, TotalTargetCapacity={target!r}"
        )

    # Assert LT gone
    _assert_no_lt_for_request(ec2, req_id)


# ---------------------------------------------------------------------------
# EC2Fleet instant cleanup
# ---------------------------------------------------------------------------


def test_ec2_fleet_instant_cleanup_deletes_lt(aws_client, subnet_id, sg_id, ec2):
    """acquire + cancel_resource for an instant fleet deletes the LT.

    Moto does not auto-delete instant fleets (real AWS does), so fleet state
    is not asserted — only LT deletion is verified.
    """
    req_id = "cleanup-fleet-instant-001"
    logger = _make_logger()
    config_port = _make_cleanup_config_port()
    factory = _make_factory(aws_client, logger, config_port)

    handler = factory.create_handler("EC2Fleet")
    template = _ec2_fleet_template(subnet_id, sg_id, fleet_type="instant")
    request = _make_request(request_id=req_id, requested_count=1)

    # Acquire
    result: dict = handler_result_of(handler.acquire_hosts(request, template))  # type: ignore[assignment]
    assert result["success"] is True
    fleet_id = result["resource_ids"][0]

    # Verify LT exists
    lt_resp = ec2.describe_launch_templates(
        Filters=[{"Name": "tag:orb:request-id", "Values": [req_id]}]
    )
    assert len(lt_resp["LaunchTemplates"]) == 1

    # Cancel — for instant fleets the release_manager skips fleet deletion and
    # only cleans up the LT (fleet_details will be empty dict from cancel_resource)
    cancel_result = handler_result_of(handler.cancel_resource(fleet_id, req_id))
    assert cancel_result["status"] == "success"

    # Assert LT gone (primary assertion for instant fleet cleanup)
    _assert_no_lt_for_request(ec2, req_id)


# ---------------------------------------------------------------------------
# SpotFleet maintain cleanup
# ---------------------------------------------------------------------------


def test_spot_fleet_maintain_cleanup_cancels_fleet_and_deletes_lt(
    aws_client, subnet_id, sg_id, ec2
):
    """acquire + cancel_resource + _delete_orb_launch_template cancels a maintain
    SpotFleet and deletes its LT.

    Moto does not populate Tags on describe_spot_fleet_requests responses, so
    _maybe_cleanup_launch_template cannot find orb:request-id from fleet tags.
    We call handler._delete_orb_launch_template(req_id) directly after
    cancel_resource to exercise the full LT cleanup path end-to-end.
    """
    req_id = "cleanup-spot-maintain-001"
    logger = _make_logger()
    config_port = _make_cleanup_config_port()
    factory = _make_factory(aws_client, logger, config_port)

    handler = factory.create_handler("SpotFleet")
    template = _spot_fleet_template(subnet_id, sg_id, fleet_type="maintain")
    request = _make_request(request_id=req_id, requested_count=1)

    # Acquire
    result: dict = handler_result_of(handler.acquire_hosts(request, template))  # type: ignore[assignment]
    assert result["success"] is True
    fleet_id = result["resource_ids"][0]
    assert fleet_id.startswith("sfr-")

    # Verify fleet exists
    resp = ec2.describe_spot_fleet_requests(SpotFleetRequestIds=[fleet_id])
    assert len(resp["SpotFleetRequestConfigs"]) == 1

    # Verify LT exists
    lt_resp = ec2.describe_launch_templates(
        Filters=[{"Name": "tag:orb:request-id", "Values": [req_id]}]
    )
    assert len(lt_resp["LaunchTemplates"]) == 1

    # Cancel fleet (moto tag-reading gap means LT cleanup is skipped inside cancel_resource)
    cancel_result = handler_result_of(handler.cancel_resource(fleet_id, req_id))
    assert cancel_result["status"] == "success"

    # Assert fleet cancelled
    resp = ec2.describe_spot_fleet_requests(SpotFleetRequestIds=[fleet_id])
    fleet_states = [c["SpotFleetRequestState"] for c in resp["SpotFleetRequestConfigs"]]
    assert all(
        s in ("cancelled", "cancelled_running", "cancelled_terminating") for s in fleet_states
    ), f"SpotFleet {fleet_id!r} not cancelled; states: {fleet_states}"

    # Directly exercise the LT cleanup path (workaround for moto tag gap)
    handler._delete_orb_launch_template(req_id)

    # Assert LT gone
    _assert_no_lt_for_request(ec2, req_id)


# ---------------------------------------------------------------------------
# SpotFleet request cleanup
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("requested_count", [1, 2])
def test_spot_fleet_request_cleanup_cancels_fleet_and_deletes_lt(
    aws_client, subnet_id, sg_id, ec2, requested_count
):
    """acquire + cancel_resource + _delete_orb_launch_template cancels a request
    SpotFleet and deletes its LT.

    Parametrised over requested_count [1, 2]: the count=2 variant guards the
    weighted-capacity cancel path that only real AWS (and capacity>=2) exercises.
    Same moto tag-reading workaround as the maintain variant.
    """
    req_id = f"cleanup-spot-request-{requested_count:03d}"
    logger = _make_logger()
    config_port = _make_cleanup_config_port()
    factory = _make_factory(aws_client, logger, config_port)

    handler = factory.create_handler("SpotFleet")
    template = _spot_fleet_template(subnet_id, sg_id, fleet_type="request")
    request = _make_request(request_id=req_id, requested_count=requested_count)

    # Acquire
    result: dict = handler_result_of(handler.acquire_hosts(request, template))  # type: ignore[assignment]
    assert result["success"] is True
    fleet_id = result["resource_ids"][0]
    assert fleet_id.startswith("sfr-")

    # Verify fleet exists with the requested target capacity
    resp = ec2.describe_spot_fleet_requests(SpotFleetRequestIds=[fleet_id])
    assert len(resp["SpotFleetRequestConfigs"]) == 1
    assert (
        resp["SpotFleetRequestConfigs"][0]["SpotFleetRequestConfig"]["TargetCapacity"]
        == requested_count
    )

    # Verify LT exists
    lt_resp = ec2.describe_launch_templates(
        Filters=[{"Name": "tag:orb:request-id", "Values": [req_id]}]
    )
    assert len(lt_resp["LaunchTemplates"]) == 1

    # Cancel fleet
    cancel_result = handler_result_of(handler.cancel_resource(fleet_id, req_id))
    assert cancel_result["status"] == "success"

    # Assert fleet cancelled
    resp = ec2.describe_spot_fleet_requests(SpotFleetRequestIds=[fleet_id])
    fleet_states = [c["SpotFleetRequestState"] for c in resp["SpotFleetRequestConfigs"]]
    assert all(
        s in ("cancelled", "cancelled_running", "cancelled_terminating") for s in fleet_states
    ), f"SpotFleet {fleet_id!r} not cancelled; states: {fleet_states}"

    # Directly exercise the LT cleanup path (workaround for moto tag gap)
    handler._delete_orb_launch_template(req_id)

    # Assert LT gone
    _assert_no_lt_for_request(ec2, req_id)


# ---------------------------------------------------------------------------
# Fixtures for CQRS-based tests
# ---------------------------------------------------------------------------


@pytest.fixture
def orb_config_dir_cqrs(orb_config_dir):
    """Extend orb_config_dir with moto-compatible patches for CQRS tests.

    Removes the AWS profile so boto3 uses env-var credentials (intercepted by
    moto) and replaces any SSM-path image_id with a literal AMI ID.
    """
    import json as _json

    config_path = orb_config_dir / "config.json"
    if config_path.exists():
        cfg = _json.loads(config_path.read_text())
        try:
            for provider in cfg["provider"]["providers"]:
                provider.get("config", {}).pop("profile", None)
        except (KeyError, TypeError):
            pass  # config structure may vary; profile removal is best-effort

    default_cfg_path = orb_config_dir / "default_config.json"
    if default_cfg_path.exists():
        cfg = _json.loads(default_cfg_path.read_text())
        try:
            cfg["provider"]["provider_defaults"]["aws"]["template_defaults"]["image_id"] = (
                "ami-12345678"
            )
        except (KeyError, TypeError):
            pass  # default config may not have this path; image_id override is best-effort

    return orb_config_dir


@pytest.fixture
def cqrs_buses(orb_config_dir_cqrs):
    """Resolve CommandBusPort and QueryBusPort from the booted DI container."""
    from orb.infrastructure.di.container import get_container

    container = get_container()

    from orb.domain.base.ports.configuration_port import ConfigurationPort
    from orb.providers.registry import get_provider_registry

    registry = get_provider_registry()
    registry._config_port = container.get(ConfigurationPort)
    try:
        provider_config = registry._config_port.get_provider_config()
        if provider_config:
            for instance in provider_config.get_active_providers():
                registry.ensure_provider_instance_registered_from_config(instance)
    except Exception:
        pass  # provider registration is best-effort in test setup; missing config is non-fatal

    from orb.application.ports.command_bus_port import CommandBusPort
    from orb.application.ports.query_bus_port import QueryBusPort

    command_bus = container.get(CommandBusPort)
    query_bus = container.get(QueryBusPort)
    return {"command_bus": command_bus, "query_bus": query_bus}


@pytest.fixture
def run_instances_template_id(orb_config_dir_cqrs):
    """Return the template_id of the first RunInstances template in the config."""
    import asyncio as _asyncio

    from orb.infrastructure.di.container import get_container
    from orb.infrastructure.template.configuration_manager import TemplateConfigurationManager

    container = get_container()
    manager = container.get(TemplateConfigurationManager)
    templates = _asyncio.run(manager.get_all_templates())
    run_templates = [
        t for t in templates if str(getattr(t, "provider_api", "")).upper() == "RUNINSTANCES"
    ]
    assert run_templates, "No RunInstances template found in test config"
    return str(run_templates[0].template_id)


# ---------------------------------------------------------------------------
# Full return via CQRS (RunInstances)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# External LT not deleted on cancel
# ---------------------------------------------------------------------------


def test_external_lt_not_deleted_on_cancel(aws_client, subnet_id, sg_id, ec2):
    """External LT (no orb tags) must survive cancel_resource.

    Creates a launch template directly in moto without any ORB tags, builds an
    AWSTemplate with launch_template_id pointing at it, acquires instances via
    RunInstancesHandler with the REAL AWSLaunchTemplateManager (not the tagged
    mock), cancels the resource, then asserts the external LT still exists.

    The real manager calls _use_existing_template_strategy which never writes
    orb:request-id to the external LT, so _delete_orb_launch_template cannot
    find it and must leave it alone.
    """
    from moto import mock_aws

    @mock_aws
    def _run():
        import boto3 as _boto3

        region = REGION
        ec2_client = _boto3.client("ec2", region_name=region)
        autoscaling_client = _boto3.client("autoscaling", region_name=region)
        sts_client = _boto3.client("sts", region_name=region)

        # Create VPC/subnet/sg for the external LT
        vpc = ec2_client.create_vpc(CidrBlock="10.0.0.0/16")
        vpc_id = vpc["Vpc"]["VpcId"]
        subnet = ec2_client.create_subnet(VpcId=vpc_id, CidrBlock="10.0.1.0/24")
        ext_subnet_id = subnet["Subnet"]["SubnetId"]
        sg = ec2_client.create_security_group(
            GroupName="ext-lt-sg", Description="ext lt sg", VpcId=vpc_id
        )
        ext_sg_id = sg["GroupId"]

        # Create external LT directly — no ORB tags
        ext_lt_resp = ec2_client.create_launch_template(
            LaunchTemplateName="external-lt-no-orb-tags",
            LaunchTemplateData={
                "ImageId": "ami-12345678",
                "InstanceType": "t3.micro",
                "NetworkInterfaces": [
                    {
                        "DeviceIndex": 0,
                        "SubnetId": ext_subnet_id,
                        "Groups": [ext_sg_id],
                        "AssociatePublicIpAddress": False,
                    }
                ],
            },
        )
        ext_lt_id = ext_lt_resp["LaunchTemplate"]["LaunchTemplateId"]

        # Build AWSTemplate referencing the external LT
        # Build AWSTemplate referencing the external LT.
        # No subnet_ids/security_group_ids: the external LT already defines
        # NetworkInterfaces, so injecting at RunInstances level would collide.
        template = AWSTemplate(
            template_id="tpl-ext-lt",
            name="test-ext-lt",
            provider_api="RunInstances",
            machine_types={"t3.micro": 1},
            image_id="ami-12345678",
            max_instances=1,
            price_type="ondemand",
            launch_template_id=ext_lt_id,
        )

        # Wire up real dependencies
        from unittest.mock import MagicMock

        aws_client_obj = MagicMock(spec=AWSClient)
        aws_client_obj.ec2_client = ec2_client
        aws_client_obj.autoscaling_client = autoscaling_client
        aws_client_obj.sts_client = sts_client

        logger = _make_logger()
        config_port = _make_cleanup_config_port()

        # Use the REAL AWSLaunchTemplateManager — not the tagged mock
        real_lt_manager = AWSLaunchTemplateManager(
            aws_client=aws_client_obj,
            logger=logger,
            config_port=config_port,
        )

        from orb.providers.aws.infrastructure.handlers.run_instances.handler import (
            RunInstancesHandler,
        )
        from orb.providers.aws.utilities.aws_operations import AWSOperations

        aws_ops = AWSOperations(aws_client_obj, logger, config_port)
        handler = RunInstancesHandler(
            aws_client=aws_client_obj,
            logger=logger,
            aws_ops=aws_ops,
            launch_template_manager=real_lt_manager,
            config_port=config_port,
        )

        req_id = "cleanup-ext-lt-001"
        request = _make_request(request_id=req_id, requested_count=1)

        # Acquire — uses _use_existing_template_strategy, no orb tag written to ext LT
        result: dict = handler_result_of(handler.acquire_hosts(request, template))  # type: ignore[assignment]
        assert result["success"] is True

        # Verify external LT still has no orb:request-id tag
        lt_check = ec2_client.describe_launch_templates(LaunchTemplateIds=[ext_lt_id])
        lt_tags = {t["Key"]: t["Value"] for t in lt_check["LaunchTemplates"][0].get("Tags", [])}
        assert "orb:request-id" not in lt_tags, (
            "External LT must not have orb:request-id tag after acquire"
        )

        # Cancel — _delete_orb_launch_template must not delete the external LT
        cancel_result = handler_result_of(
            handler.cancel_resource(result["resource_ids"][0], req_id)
        )
        assert cancel_result["status"] == "success"

        # Assert external LT still exists
        surviving = ec2_client.describe_launch_templates(LaunchTemplateIds=[ext_lt_id])
        assert len(surviving["LaunchTemplates"]) == 1, (
            f"External LT {ext_lt_id!r} was deleted by cancel_resource — it must not be"
        )

    _run()


class TestCleanupViaOrchestrator:
    """Verify that the full acquire -> return cycle via CQRS buses terminates
    instances and deletes the associated launch template in moto."""

    def test_full_return_via_cqrs_deletes_lt_run_instances(
        self,
        cqrs_buses,
        run_instances_template_id,
        ec2_client,
    ):
        """Acquire via CreateRequestCommand, return via CreateReturnRequestCommand,
        then assert the instance is terminated and its LT is deleted."""
        import asyncio

        from orb.application.dto.commands import CreateRequestCommand, CreateReturnRequestCommand
        from orb.application.dto.queries import SyncAndGetRequestQuery

        command_bus = cqrs_buses["command_bus"]
        query_bus = cqrs_buses["query_bus"]

        # --- Arrange: acquire one RunInstances machine ---
        create_cmd = CreateRequestCommand(template_id=run_instances_template_id, requested_count=1)
        asyncio.run(command_bus.execute(create_cmd))
        assert create_cmd.created_request_id, "CreateRequestCommand did not set created_request_id"
        request_id = create_cmd.created_request_id

        # --- Act: poll request to get machine IDs ---
        request_dto = asyncio.run(query_bus.execute(SyncAndGetRequestQuery(request_id=request_id)))
        assert request_dto is not None

        machine_ids = getattr(request_dto, "machine_ids", None) or []
        if not machine_ids:
            refs = getattr(request_dto, "machine_references", None) or []
            for m in refs:
                mid = m.get("machine_id") if isinstance(m, dict) else getattr(m, "machine_id", None)
                if mid:
                    machine_ids.append(mid)
        assert machine_ids, f"No machine IDs found in request {request_id} after acquire"
        instance_id = machine_ids[0]

        # Verify instance is running before return
        pre_resp = ec2_client.describe_instances(InstanceIds=[instance_id])
        pre_states = [i["State"]["Name"] for r in pre_resp["Reservations"] for i in r["Instances"]]
        assert all(s in ("pending", "running") for s in pre_states), (
            f"Instance not running before return: {pre_states}"
        )

        # Verify LT exists before return (tagged with orb:request-id)
        lt_before = ec2_client.describe_launch_templates(
            Filters=[{"Name": "tag:orb:request-id", "Values": [request_id]}]
        )
        assert len(lt_before.get("LaunchTemplates", [])) >= 1, (
            f"Expected at least one LT tagged orb:request-id={request_id} before return"
        )

        # --- Act: dispatch return request ---
        return_cmd = CreateReturnRequestCommand(machine_ids=[instance_id])
        asyncio.run(command_bus.execute(return_cmd))
        assert return_cmd.created_request_ids, (
            "CreateReturnRequestCommand produced no return request IDs"
        )
        return_request_id = return_cmd.created_request_ids[0]

        # Poll return request status
        return_dto = asyncio.run(
            query_bus.execute(SyncAndGetRequestQuery(request_id=return_request_id))
        )
        assert return_dto is not None
        return_status = getattr(return_dto, "status", None)
        assert return_status in ("complete", "completed", "failed", "running", "in_progress"), (
            f"Unexpected return request status: {return_status}"
        )

        # --- Assert: instance terminated ---
        post_resp = ec2_client.describe_instances(InstanceIds=[instance_id])
        post_states = [
            i["State"]["Name"] for r in post_resp["Reservations"] for i in r["Instances"]
        ]
        assert all(s in ("shutting-down", "terminated") for s in post_states), (
            f"Instance {instance_id!r} not terminated after return: {post_states}"
        )

        # --- Assert: LT deleted ---
        _assert_no_lt_for_request(ec2_client, request_id)
