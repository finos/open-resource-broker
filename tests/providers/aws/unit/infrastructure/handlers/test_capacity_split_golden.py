"""Golden record of the on-demand/spot split for EC2 Fleet, Spot Fleet and Auto Scaling groups.

The three paths split capacity differently on purpose (see "Capacity split per
provider API" in the template guide). The golden file holds the split every
price_type x percent_on_demand x count combination produced before the shared tag
set was introduced, so any change to the split of an existing template fails here.
"""

import json
from pathlib import Path
from typing import Any, Optional, cast
from unittest.mock import MagicMock

import pytest

from orb.domain.request.aggregate import Request
from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.infrastructure.handlers.asg.config_builder import ASGConfigBuilder
from orb.providers.aws.infrastructure.handlers.ec2_fleet.config_builder import (
    EC2FleetConfigBuilder,
)
from orb.providers.aws.infrastructure.handlers.spot_fleet.config_builder import (
    SpotFleetConfigBuilder,
)
from tests.providers.aws.template_defaults_support import DefaultSpecService, fake_request

GOLDEN_PATH = Path(__file__).parent / "golden" / "capacity_split.json"

PRICE_TYPES = ("ondemand", "spot", "heterogeneous")
PERCENTS: tuple[Optional[int], ...] = (None, 0, 1, 10, 30, 50, 99, 100)
COUNTS = (1, 5, 10)


def _template(api: str, price_type: str, percent: Optional[int]) -> AWSTemplate:
    fields: dict[str, Any] = dict(
        template_id="tpl-1",
        name="tpl",
        provider_api=api,
        machine_type="t3.micro",
        machine_types={"t3.micro": 1},
        machine_image="ami-12345678",
        max_machines=20,
        price_type=price_type,
        subnet_ids=["subnet-1"],
        security_group_ids=["sg-1"],
        fleet_role="arn:aws:iam::123456789012:role/aws-service-role/spotfleet.amazonaws.com/x",
    )
    if percent is not None:
        fields["percent_on_demand"] = percent
    return AWSTemplate(**fields)


def _ec2_fleet(template: AWSTemplate, count: int, path: str) -> dict[str, Any]:
    service = DefaultSpecService() if path == "default-spec" else None
    payload = EC2FleetConfigBuilder(service, MagicMock(), MagicMock()).build(
        template, fake_request(count), "lt-1", "1"
    )
    return {
        "target": payload["TargetCapacitySpecification"],
        "has_spot_options": "SpotOptions" in payload,
        "has_on_demand_options": "OnDemandOptions" in payload,
    }


def _spot_fleet(template: AWSTemplate, count: int) -> dict[str, Any]:
    builder = SpotFleetConfigBuilder(None, MagicMock(), MagicMock())
    capacity = builder._calculate_capacity_distribution(template, count)
    return {k: capacity[k] for k in ("target_capacity", "on_demand_count", "spot_count")}


def _asg(template: AWSTemplate, count: int, path: str) -> dict[str, Any]:
    request = MagicMock()
    request.request_id = "req-1"
    request.requested_count = count
    request = cast(Request, request)
    config_port = MagicMock()
    config_port.get_resource_prefix.return_value = "orb-asg-"
    service = DefaultSpecService() if path == "default-spec" else None
    builder = ASGConfigBuilder(service, config_port, MagicMock())
    split = builder._calculate_capacity_distribution(template, count)
    payload = builder.build("my-asg", template, request, "lt-1", "1")
    distribution = payload.get("MixedInstancesPolicy", {}).get("InstancesDistribution")
    return {
        "on_demand_count": split["on_demand_count"],
        "spot_count": split["spot_count"],
        "instances_distribution": distribution,
    }


def observe() -> dict[str, Any]:
    """Every combination's split, keyed ``api/path/price_type/percent/count``."""
    result: dict[str, Any] = {}
    for price_type in PRICE_TYPES:
        for percent in PERCENTS:
            for count in COUNTS:
                suffix = f"{price_type}/{percent}/{count}"
                for path in ("legacy", "default-spec"):
                    result[f"EC2Fleet/{path}/{suffix}"] = _ec2_fleet(
                        _template("EC2Fleet", price_type, percent), count, path
                    )
                    result[f"ASG/{path}/{suffix}"] = _asg(
                        _template("ASG", price_type, percent), count, path
                    )
                result[f"SpotFleet/{suffix}"] = _spot_fleet(
                    _template("SpotFleet", price_type, percent), count
                )
    return result


def test_split_matches_the_recorded_behaviour():
    golden = json.loads(GOLDEN_PATH.read_text())
    observed = json.loads(json.dumps(observe()))

    assert observed.keys() == golden.keys()
    assert [k for k in golden if observed[k] != golden[k]] == []


def test_golden_covers_every_combination():
    golden = json.loads(GOLDEN_PATH.read_text())

    assert len(golden) == len(PRICE_TYPES) * len(PERCENTS) * len(COUNTS) * 5


@pytest.mark.parametrize(
    "price_type,percent,count,expected",
    [
        # Spot Fleet floors a non-zero percentage at one on-demand instance and ignores it for ondemand.
        ("ondemand", 40, 5, (5, 0)),
        ("spot", 10, 5, (1, 4)),
        ("heterogeneous", None, 5, (0, 5)),
    ],
)
def test_spot_fleet_known_cases(price_type, percent, count, expected):
    split = _spot_fleet(_template("SpotFleet", price_type, percent), count)

    assert (split["on_demand_count"], split["spot_count"]) == expected
