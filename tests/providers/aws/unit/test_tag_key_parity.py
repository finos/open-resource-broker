"""Every AWS provisioning path sends the same tag keys on the resources it creates.

The keys are read from the tags each create call carries, from both the default
native specs and the non-spec builders. ``orb:resource-id`` is not in the common
set: EC2 Fleet, Spot Fleet and RunInstances only learn the id after the create
call and add it with a follow-up tagging call (covered in test_resource_id_tagging).
"""

from typing import Any
from unittest.mock import MagicMock

import pytest

from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.infrastructure.handlers.asg.handler import ASGHandler
from orb.providers.aws.infrastructure.handlers.run_instances.config_builder import (
    RunInstancesConfigBuilder,
)
from orb.providers.aws.infrastructure.launch_template.manager import AWSLaunchTemplateManager
from tests.providers.aws.template_defaults_support import (
    DefaultSpecService,
    fake_request,
    fleet_payloads,
)

COMMON_TAG_KEYS = {
    "Name",
    "Env",  # a user tag from the template
    "orb:managed-by",
    "orb:request-id",
    "orb:template-id",
    "orb:provider-api",
    "orb:created-at",
}

# Keys the RunInstances and launch template specs wrote before the orb: keys existed;
# kept so existing tag filters keep matching.
UNPREFIXED_KEYS = {"RequestId", "TemplateId", "CreatedBy", "CreatedAt"}

# Keys a path adds on top of the common set, each with the reason.
ALLOWED_EXTRA_KEYS: dict[str, dict[str, str]] = {
    "asg": {"orb:resource-id": "the group name is known before the create call"},
    "launch-template": {"orb:resource-id": "the template name is known before the create call"},
    "ec2-fleet-instant-instance": {
        "orb:fleet-type": "status and release read the fleet type of an instant fleet"
    },
}


def _config_port() -> Any:
    port = MagicMock()
    port.get_resource_prefix.return_value = "orb-"
    port.get_package_info.return_value = {"name": "open-resource-broker"}
    return port


def _template(api: str, price_type: str = "ondemand") -> AWSTemplate:
    return AWSTemplate.model_validate(
        dict(
            template_id="tpl-1",
            name="tpl",
            provider_api=api,
            machine_types={"t3.micro": 1},
            machine_image="ami-12345678",
            max_machines=5,
            price_type=price_type,
            subnet_ids=["subnet-1"],
            security_group_ids=["sg-1"],
            tags={"Env": "test"},
        )
    )


def _keys(tags: list[dict[str, Any]]) -> set[str]:
    return {t.get("Key") or t["key"] for t in tags}


def _spec_tag_sets(payload: dict[str, Any]) -> dict[str, set[str]]:
    """Tag keys per resource type of a TagSpecifications or ASG Tags payload."""
    sets = {
        spec["ResourceType"]: _keys(spec["Tags"]) for spec in payload.get("TagSpecifications", [])
    }
    if "Tags" in payload:
        sets["auto-scaling-group"] = _keys(payload["Tags"])
    return sets


def _run_instances_sets(service: Any, price_type: str) -> dict[str, set[str]]:
    builder = RunInstancesConfigBuilder(service, _config_port(), MagicMock(), MagicMock())
    payload = builder.build(_template("RunInstances", price_type), fake_request(2), "lt-1", "1")
    return _spec_tag_sets(payload)


def _launch_template_sets(service: Any) -> dict[str, set[str]]:
    manager = AWSLaunchTemplateManager(
        MagicMock(),
        MagicMock(),
        _config_port(),
        service,
        config_sections_port=_config_port(),
    )
    template = _template("EC2Fleet")
    request = fake_request(2)
    if service is None:
        data = manager._create_launch_template_data_legacy(template, request)
    else:
        data = service.render_default_spec(
            "launch-template", manager._prepare_template_context(template, request)
        )
    resource_tags = manager._create_launch_template_tags(template, request, resource_id="lt-name")
    return {**_spec_tag_sets(data), "launch-template": _keys(resource_tags)}


@pytest.mark.parametrize("service", [None, DefaultSpecService()], ids=["legacy", "default-spec"])
@pytest.mark.parametrize("price_type", ["ondemand", "spot"])
def test_run_instances_tags(service, price_type):
    sets = _run_instances_sets(service, price_type)

    expected_types = {"instance"} | ({"spot-instances-request"} if price_type == "spot" else set())
    assert set(sets) == expected_types
    expected = COMMON_TAG_KEYS | (UNPREFIXED_KEYS if service is not None else set())
    for keys in sets.values():
        assert keys == expected


@pytest.mark.parametrize("service", [None, DefaultSpecService()], ids=["legacy", "default-spec"])
def test_launch_template_tags(service):
    sets = _launch_template_sets(service)

    assert sets["instance"] == COMMON_TAG_KEYS | (UNPREFIXED_KEYS if service is not None else set())
    # The launch template resource itself carries no user tags.
    assert sets["launch-template"] == (COMMON_TAG_KEYS - {"Env"}) | set(
        ALLOWED_EXTRA_KEYS["launch-template"]
    )


@pytest.mark.parametrize("api", ["EC2Fleet", "SpotFleet"])
@pytest.mark.parametrize("variant", [0, 1], ids=["legacy", "default-spec"])
def test_fleet_tags(api, variant):
    sets = _spec_tag_sets(fleet_payloads(_template(api), fake_request(2))[api][variant])

    assert sets, "the create payload carries no tags"
    for resource_type, keys in sets.items():
        assert keys == COMMON_TAG_KEYS, resource_type


def test_asg_tags_in_the_default_spec():
    sets = _spec_tag_sets(fleet_payloads(_template("ASG"), fake_request(2))["ASG"][1])

    # The group Name tag is set after the create call (_tag_asg), not by the spec.
    assert sets == {
        "auto-scaling-group": (COMMON_TAG_KEYS - {"Name"}) | set(ALLOWED_EXTRA_KEYS["asg"])
    }


def test_asg_default_spec_keeps_a_single_user_name_tag():
    template = AWSTemplate.model_validate(
        {**_template("ASG").model_dump(), "tags": {"Name": "mine"}}
    )
    payload = fleet_payloads(template, fake_request(2))["ASG"][1]

    assert [t["Value"] for t in payload["Tags"] if t["Key"] == "Name"] == ["mine"]


def test_asg_tags_sent_after_the_legacy_create():
    handler: Any = ASGHandler(
        aws_client=MagicMock(),
        logger=MagicMock(),
        aws_ops=MagicMock(),
        launch_template_manager=MagicMock(),
        config_port=_config_port(),
        config_sections_port=_config_port(),
    )
    handler._retry_with_backoff = MagicMock()

    handler._tag_asg("orb-asg-1", _template("ASG"), "req-1")

    tags = handler._retry_with_backoff.call_args[1]["Tags"]
    assert _keys(tags) == COMMON_TAG_KEYS | set(ALLOWED_EXTRA_KEYS["asg"])


def test_instant_ec2_fleet_instances_carry_the_fleet_type():
    template = AWSTemplate.model_validate(
        {**_template("EC2Fleet").model_dump(), "fleet_type": "instant"}
    )
    payload = fleet_payloads(template, fake_request(2))["EC2Fleet"][0]

    sets = _spec_tag_sets(payload)

    assert sets["fleet"] == COMMON_TAG_KEYS
    assert sets["instance"] == COMMON_TAG_KEYS | set(
        ALLOWED_EXTRA_KEYS["ec2-fleet-instant-instance"]
    )


def test_system_tags_carry_both_the_orb_keys_and_the_unprefixed_keys():
    from orb.providers.aws.infrastructure.tags import build_system_tags

    tags = {
        t["Key"]: t["Value"]
        for t in build_system_tags("req-1", "tpl-1", "RunInstances", created_by="pkg")
    }

    assert tags["orb:request-id"] == tags["RequestId"] == "req-1"
    assert tags["orb:template-id"] == tags["TemplateId"] == "tpl-1"
    assert tags["orb:created-at"] == tags["CreatedAt"]
    assert tags["CreatedBy"] == "pkg"


def _values(tags: list[dict[str, Any]]) -> dict[str, str]:
    return {t["Key"]: t["Value"] for t in tags}


def test_run_instances_default_spec_keeps_the_unprefixed_values():
    builder = RunInstancesConfigBuilder(
        DefaultSpecService(), _config_port(), MagicMock(), MagicMock()
    )
    request = fake_request(2)
    payload = builder.build(_template("RunInstances"), request, "lt-1", "1")

    for spec in payload["TagSpecifications"]:
        values = _values(spec["Tags"])
        assert values["RequestId"] == values["orb:request-id"] == str(request.request_id)
        assert values["TemplateId"] == values["orb:template-id"] == "tpl-1"
        assert values["CreatedBy"] == "open-resource-broker"
        assert values["CreatedAt"]


def test_launch_template_default_spec_keeps_the_unprefixed_values():
    service = DefaultSpecService()
    manager = AWSLaunchTemplateManager(
        MagicMock(),
        MagicMock(),
        _config_port(),
        service,
        config_sections_port=_config_port(),
    )
    request = fake_request(2)
    data = service.render_default_spec(
        "launch-template", manager._prepare_template_context(_template("EC2Fleet"), request)
    )

    values = _values(data["TagSpecifications"][0]["Tags"])
    assert values["RequestId"] == values["orb:request-id"] == str(request.request_id)
    assert values["TemplateId"] == values["orb:template-id"] == "tpl-1"
    assert values["CreatedBy"] == "open-resource-broker"
