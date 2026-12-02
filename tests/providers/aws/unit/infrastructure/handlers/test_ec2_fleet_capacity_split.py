"""Pin the on-demand/spot split of the EC2 Fleet config builder.

Both construction paths (legacy and default spec) must agree. The split rule is shared
with the Spot Fleet and ASG builders; test_capacity_distribution_semantics.py compares
all three.
"""

from typing import Any, Optional
from unittest.mock import MagicMock

import pytest

from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.infrastructure.handlers.ec2_fleet.config_builder import (
    EC2FleetConfigBuilder,
)
from tests.providers.aws.template_defaults_support import DefaultSpecService, fake_request

# (percent_on_demand, count, on_demand, spot)
HETEROGENEOUS = [
    (None, 1, 0, 1),
    (None, 5, 0, 5),
    (0, 10, 0, 10),
    (30, 1, 0, 1),
    (30, 5, 1, 4),
    (30, 10, 3, 7),
    (100, 1, 1, 0),
    (100, 5, 5, 0),
    (100, 10, 10, 0),
]


def _template(price_type: str, percent_on_demand: Optional[int]) -> AWSTemplate:
    fields: dict[str, Any] = dict(
        template_id="tpl-1",
        name="tpl",
        provider_api="EC2Fleet",
        machine_types={"t3.micro": 1},
        machine_image="ami-12345678",
        max_machines=20,
        price_type=price_type,
        subnet_ids=["subnet-1"],
        security_group_ids=["sg-1"],
    )
    if percent_on_demand is not None:
        fields["percent_on_demand"] = percent_on_demand
    fields["allocation_strategy_on_demand"] = "prioritized"
    return AWSTemplate.model_validate(fields)


def _target(path: str, template: AWSTemplate, count: int) -> dict[str, Any]:
    service = DefaultSpecService() if path == "default-spec" else None
    builder = EC2FleetConfigBuilder(service, MagicMock(), MagicMock())
    payload = builder.build(template, fake_request(count), "lt-1", "1")
    return payload["TargetCapacitySpecification"]


@pytest.mark.parametrize("path", ["legacy", "default-spec"])
@pytest.mark.parametrize("percent,count,on_demand,spot", HETEROGENEOUS)
def test_heterogeneous_split(path, percent, count, on_demand, spot):
    target = _target(path, _template("heterogeneous", percent), count)

    assert target["TotalTargetCapacity"] == count
    assert target["OnDemandTargetCapacity"] == on_demand
    assert target["SpotTargetCapacity"] == spot


@pytest.mark.parametrize("path", ["legacy", "default-spec"])
def test_ondemand_has_no_split_and_ignores_the_percentage(path):
    target = _target(path, _template("ondemand", 30), 10)

    assert target["TotalTargetCapacity"] == 10
    assert target["DefaultTargetCapacityType"] == "on-demand"
    assert "OnDemandTargetCapacity" not in target
    assert "SpotTargetCapacity" not in target


# (percent_on_demand, count, on_demand, spot): spot with a percentage launches on-demand too
SPOT = [
    (None, 5, 0, 5),
    (0, 5, 0, 5),
    (10, 5, 0, 5),
    (40, 5, 2, 3),
    (30, 10, 3, 7),
    (100, 5, 5, 0),
]


def _payload(path: str, template: AWSTemplate, count: int) -> dict[str, Any]:
    service = DefaultSpecService() if path == "default-spec" else None
    builder = EC2FleetConfigBuilder(service, MagicMock(), MagicMock())
    return builder.build(template, fake_request(count), "lt-1", "1")


@pytest.mark.parametrize("path", ["legacy", "default-spec"])
@pytest.mark.parametrize("percent,count,on_demand,spot", SPOT)
def test_spot_split_and_on_demand_options(path, percent, count, on_demand, spot):
    payload = _payload(path, _template("spot", percent), count)
    target = payload["TargetCapacitySpecification"]

    assert target["DefaultTargetCapacityType"] == "spot"
    if on_demand:
        assert target["OnDemandTargetCapacity"] == on_demand
        assert target["SpotTargetCapacity"] == spot
    else:
        assert "OnDemandTargetCapacity" not in target
        assert "SpotTargetCapacity" not in target
    # OnDemandOptions is emitted exactly when the split leaves on-demand capacity.
    assert ("OnDemandOptions" in payload) == (on_demand > 0)
