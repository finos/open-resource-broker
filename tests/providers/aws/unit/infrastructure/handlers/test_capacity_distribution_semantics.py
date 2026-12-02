"""Pin the on-demand/spot split of the Spot Fleet, ASG and EC2 Fleet builders.

All three apply ``split_capacity``. Spot Fleet keeps one deliberate difference: a
percentage above zero always leaves at least one on-demand instance.
"""

from typing import Any
from unittest.mock import MagicMock

import pytest

from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.infrastructure.handlers.asg.config_builder import ASGConfigBuilder
from orb.providers.aws.infrastructure.handlers.shared.capacity_split import split_capacity
from orb.providers.aws.infrastructure.handlers.spot_fleet.config_builder import (
    SpotFleetConfigBuilder,
)
from tests.providers.aws.unit.infrastructure.handlers.test_ec2_fleet_capacity_split import (
    _payload as ec2_fleet_payload,
)

# (price_type, percent_on_demand, count, spot_fleet (on_demand, spot), asg and ec2 fleet)
CASES = [
    ("ondemand", None, 5, (5, 0), (5, 0)),
    ("ondemand", 0, 5, (5, 0), (5, 0)),
    ("ondemand", 40, 5, (5, 0), (5, 0)),
    ("spot", None, 5, (0, 5), (0, 5)),
    ("spot", 0, 5, (0, 5), (0, 5)),
    ("spot", 10, 5, (1, 4), (0, 5)),
    ("spot", 40, 5, (2, 3), (2, 3)),
    ("spot", 50, 4, (2, 2), (2, 2)),
    ("spot", 100, 5, (5, 0), (5, 0)),
    ("heterogeneous", None, 5, (0, 5), (0, 5)),
    ("heterogeneous", 30, 10, (3, 7), (3, 7)),
]


def _template(price_type: str, percent_on_demand: int | None) -> AWSTemplate:
    fields: dict[str, Any] = dict(
        template_id="tpl-1",
        name="tpl",
        provider_api="SpotFleet",
        machine_type="t3.micro",
        machine_types={"t3.micro": 1},
        machine_image="ami-12345678",
        max_machines=20,
        price_type=price_type,
        subnet_ids=["subnet-1"],
        security_group_ids=["sg-1"],
    )
    if percent_on_demand is not None:
        fields["percent_on_demand"] = percent_on_demand
    return AWSTemplate(**fields)


@pytest.mark.parametrize("price_type,percent,count,spot_expected,shared_expected", CASES)
def test_builders_split_capacity_as_pinned(
    price_type, percent, count, spot_expected, shared_expected
):
    template = _template(price_type, percent)

    spot = SpotFleetConfigBuilder(None, None, MagicMock())._calculate_capacity_distribution(
        template, count
    )
    asg = ASGConfigBuilder(None, None, MagicMock())._calculate_capacity_distribution(
        template, count
    )

    assert (spot["on_demand_count"], spot["spot_count"]) == spot_expected
    assert spot_expected == split_capacity(price_type, percent, count, min_on_demand=1)
    assert (asg["on_demand_count"], asg["spot_count"]) == shared_expected
    assert shared_expected == split_capacity(price_type, percent, count)


@pytest.mark.parametrize("path", ["legacy", "default-spec"])
@pytest.mark.parametrize("price_type,percent,count,spot_expected,shared_expected", CASES)
def test_ec2_fleet_context_uses_the_shared_split(
    path, price_type, percent, count, spot_expected, shared_expected
):
    target = ec2_fleet_payload(path, _template(price_type, percent), count)[
        "TargetCapacitySpecification"
    ]

    if "OnDemandTargetCapacity" in target:
        assert (target["OnDemandTargetCapacity"], target["SpotTargetCapacity"]) == shared_expected
    else:
        # No explicit targets: the default capacity type alone carries the whole request.
        assert price_type == "ondemand" or shared_expected[0] == 0


def test_run_instances_config_builder_has_no_capacity_calculation():
    from orb.providers.aws.infrastructure.handlers.run_instances.config_builder import (
        RunInstancesConfigBuilder,
    )

    assert not hasattr(RunInstancesConfigBuilder, "_calculate_capacity_distribution")
