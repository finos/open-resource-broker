"""Typed reads on AWS templates: constants stand in for fields AWSTemplate never declared.

AWSTemplate ignores unknown keys, so an attribute it does not declare can never
hold a value. These tests pin that, and the behaviour of each site that used to
probe such an attribute with getattr.
"""

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from orb.domain.template.template_aggregate import Template
from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.exceptions.aws_exceptions import AWSError
from orb.providers.aws.infrastructure.adapters.template_adapter import AWSTemplateAdapter
from orb.providers.aws.infrastructure.handlers.asg.config_builder import ASGConfigBuilder
from orb.providers.aws.infrastructure.handlers.spot_fleet.config_builder import (
    SpotFleetConfigBuilder,
)
from orb.providers.aws.infrastructure.launch_template.manager import (
    _OVERRIDE_FIELDS,
    AWSLaunchTemplateManager,
)

_UNDECLARED = (
    "instance_protection",
    "lifecycle_hooks",
    "spot_price",
    "replace_unhealthy_instances",
    "instance_interruption_behavior",
    "ebs_optimized",
)


def _template(provider_api: str = "ASG", **overrides: Any) -> AWSTemplate:
    fields: dict[str, Any] = dict(
        template_id="tpl-1",
        name="tpl",
        provider_api=provider_api,
        machine_types={"t3.micro": 1},
        machine_image="ami-12345678",
        max_machines=5,
        price_type="ondemand",
        subnet_ids=["subnet-1"],
        security_group_ids=["sg-1"],
        tags={},
    )
    fields.update(overrides)
    return AWSTemplate(**fields)


def _request(count: int = 2) -> Any:
    request = MagicMock()
    request.request_id = "req-1"
    request.requested_count = count
    return request


def _config_port() -> Any:
    port = MagicMock()
    port.get_resource_prefix.return_value = "orb-"
    return port


@pytest.mark.parametrize("name", _UNDECLARED)
def test_awstemplate_does_not_declare_the_removed_probes(name):
    assert name not in AWSTemplate.model_fields
    assert not hasattr(_template(**{name: "x"}), name)


def test_override_fields_are_all_declared_on_awstemplate():
    assert _OVERRIDE_FIELDS <= set(AWSTemplate.model_fields)


def test_asg_context_reports_no_instance_protection_or_lifecycle_hooks():
    builder = ASGConfigBuilder(None, _config_port(), MagicMock())

    context = builder._prepare_template_context(_template(), _request())

    assert context["has_instance_protection"] is False
    assert context["has_lifecycle_hooks"] is False


def test_spot_fleet_context_keeps_the_spec_defaults():
    builder = SpotFleetConfigBuilder(None, _config_port(), MagicMock())

    context = builder._prepare_template_context(
        _template("SpotFleet", price_type="spot"), _request()
    )

    assert context["instance_interruption_behavior"] == "terminate"
    assert context["replace_unhealthy_instances"] is True


def _adapter() -> AWSTemplateAdapter:
    return AWSTemplateAdapter(
        template_config_manager=MagicMock(),
        aws_client=MagicMock(),
        logger=MagicMock(),
        config_manager=MagicMock(),
    )


def test_provider_api_is_ec2_fleet_for_an_instant_awstemplate():
    assert (
        _adapter()._determine_provider_api(_template("EC2Fleet", fleet_type="instant"))
        == "EC2Fleet"
    )


def test_provider_api_is_spot_fleet_for_fleet_type_request():
    template = _template("SpotFleet", fleet_type="request")
    assert _adapter()._determine_provider_api(template) == "SpotFleet"


def test_provider_api_for_a_core_template_without_aws_fields():
    template = Template(
        template_id="tpl-1",
        name="tpl",
        provider_api="EC2Fleet",
        machine_image="ami-12345678",
        machine_types={"t3.micro": 1},
        max_machines=1,
        subnet_ids=["subnet-1"],
        security_group_ids=["sg-1"],
    )
    adapter = _adapter()
    assert adapter._determine_provider_api(template) == "EC2Fleet"
    assert adapter._validate_aws_configurations(template) == []


def _manager() -> AWSLaunchTemplateManager:
    config_port = MagicMock()
    config_port.get_resource_prefix.return_value = ""
    return AWSLaunchTemplateManager(
        aws_client=MagicMock(),
        logger=MagicMock(),
        config_port=config_port,
        config_sections_port=config_port,
    )


def test_launch_template_data_has_no_ebs_optimization_entry():
    data = _manager()._create_launch_template_data_legacy(_template("EC2Fleet"), _request())

    assert "EbsOptimized" not in data


def test_launch_template_context_reports_no_ebs_optimization():
    context = _manager()._prepare_template_context(_template("EC2Fleet"), _request())

    assert context["ebs_optimized"] is None
    assert context["has_ebs_optimized"] is False


def test_awserror_always_carries_an_error_code():
    assert AWSError("boom").error_code == "AWSError"
    assert AWSError("boom", error_code="Custom").error_code == "Custom"


def test_aurora_engine_uses_the_fixed_pool_timing():
    from orb.providers.aws.storage import registration

    settings = MagicMock(pool_size=3, max_overflow=4)
    created: dict[str, Any] = {}

    def fake_create_engine(url: Any, **kwargs: Any) -> str:
        created.update(kwargs)
        return "engine"

    with (
        patch("sqlalchemy.create_engine", fake_create_engine),
        patch(
            "orb.infrastructure.storage.components.engine_registry.get_or_create_engine",
            lambda url, factory: factory(url),
        ),
    ):
        assert registration._aurora_engine("postgresql://u", settings) == "engine"

    assert created["pool_timeout"] == 30
    assert created["pool_recycle"] == 3600
    assert created["echo"] is False


@pytest.mark.parametrize("given", ["capacityOptimized", "capacity_optimized"])
def test_spot_allocation_strategy_is_read_as_a_string(given):
    template = _template("EC2Fleet", allocation_strategy=given)

    assert template.allocation_strategy == "capacityOptimized"
    assert template.get_ec2_fleet_allocation_strategy() == "capacity-optimized"


def test_unset_spot_allocation_strategy_has_no_api_value():
    assert _template("EC2Fleet").get_ec2_fleet_allocation_strategy() is None
