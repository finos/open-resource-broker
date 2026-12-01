"""Unit tests for AWS spot placement scoring."""

import asyncio
import re
import time
from pathlib import Path
from unittest.mock import MagicMock

import boto3
import pytest
from botocore.exceptions import ClientError
from botocore.stub import Stubber

from orb.domain.base.value_objects import PriceType
from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.domain.template.value_objects import AWSFleetType, ProviderApi
from orb.providers.aws.services import spot_placement_service as sps
from orb.providers.aws.services.spot_placement_service import (
    SPOT_PLACEMENT_IAM_ACTIONS,
    AWSSpotPlacementService,
    AWSSpotScoreFetcher,
    _narrow,
)

pytestmark = pytest.mark.unit

REGION = "eu-west-1"
SUBNETS = ["subnet-a", "subnet-b", "subnet-c"]
ZONES = {"subnet-a": "euw1-az1", "subnet-b": "euw1-az2", "subnet-c": "euw1-az3"}
TYPES = {"m5.large": 1, "m5a.large": 1, "m4.large": 1}
REPO = Path(__file__).resolve().parents[4]


def _client_error(code="UnauthorizedOperation", op="GetSpotPlacementScores"):
    return {"Error": {"Code": code, "Message": "denied"}}, op


def _template(**over) -> AWSTemplate:
    data = {
        "template_id": "t1",
        "image_id": "ami-12345678",
        "provider_api": "RunInstances",
        "price_type": "spot",
        "machine_types": dict(TYPES),
        "machine_type": "m5.large",
        "subnet_ids": list(SUBNETS),
        "security_group_ids": ["sg-1"],
    }
    data.update(over)
    return AWSTemplate.model_validate(data)


def _scores(mapping, region=REGION):
    return {
        "SpotPlacementScores": [
            {"Region": region, "AvailabilityZoneId": z, "Score": s} for z, s in mapping.items()
        ]
    }


def _subnets_resp(zones=ZONES):
    return {"Subnets": [{"SubnetId": s, "AvailabilityZoneId": z} for s, z in zones.items()]}


class _Env:
    def __init__(self, enabled=True, config_none=False):
        self.aws_client = MagicMock()
        self.aws_client.region_name = REGION
        if config_none:
            self.aws_client.get_selected_aws_provider_config.return_value = None
        else:
            cfg = MagicMock()
            cfg.spot_placement_score_enabled = enabled
            self.aws_client.get_selected_aws_provider_config.return_value = cfg
        self.aws_client.session = boto3.Session(
            aws_access_key_id="x", aws_secret_access_key="y", region_name=REGION
        )
        self.logger = MagicMock()
        self.clients = []
        real = self.aws_client.session.client

        def _client(*a, **kw):
            c = real(*a, **kw)
            self.clients.append(c)
            return c

        self.aws_client.session = MagicMock(client=_client)
        self.service = AWSSpotPlacementService(self.aws_client, self.logger)

    def run(self, template, count=5, subnets=None, scores=None, subnet_err=None, score_err=None):
        """Run rank_subnets with stubbed EC2 responses; return (result, stubber-calls)."""
        calls = []
        orig = self.aws_client.session.client

        def _client(*a, **kw):
            c = orig(*a, **kw)
            st = Stubber(c)
            if subnet_err:
                st.add_client_error("describe_subnets", *subnet_err)
            elif subnets is not False:
                st.add_response(
                    "describe_subnets",
                    subnets if subnets is not None else _subnets_resp(),
                    {"SubnetIds": template.subnet_ids},
                )
            if score_err:
                st.add_client_error("get_spot_placement_scores", *score_err)
            elif scores is not None:
                st.add_response(
                    "get_spot_placement_scores",
                    scores,
                    {
                        "InstanceTypes": list(template.machine_types),
                        "TargetCapacity": count,
                        "RegionNames": [REGION],
                        "SingleAvailabilityZone": True,
                    },
                )
            st.activate()
            calls.append(st)
            return c

        self.aws_client.session.client = _client
        result = asyncio.run(self.service.rank_subnets(template, count))
        return result, calls


def _warnings(env):
    return env.logger.warning.call_args_list


# 1 ---------------------------------------------------------------------------
def test_disabled_makes_no_calls():
    env = _Env(enabled=False)
    t = _template()
    result, calls = env.run(t, scores=_scores({"euw1-az2": 9}))
    assert result == t and calls == []


def test_config_none_is_disabled():
    env = _Env(config_none=True)
    t = _template()
    result, calls = env.run(t, scores=_scores({"euw1-az2": 9}))
    assert result == t and calls == []
    env.logger.warning.assert_not_called()


def test_non_true_config_value_is_disabled():
    env = _Env()
    env.aws_client.get_selected_aws_provider_config.return_value = MagicMock()
    t = _template()
    result, calls = env.run(t)
    assert result == t and calls == []


# 2 ---------------------------------------------------------------------------
def test_capacity_constrained_narrows_to_top_tier():
    env = _Env()
    t = _template()
    result, calls = env.run(t, scores=_scores({"euw1-az1": 2, "euw1-az2": 9, "euw1-az3": 9}))
    assert result.subnet_ids == ["subnet-b", "subnet-c"]
    for st in calls:
        st.assert_no_pending_responses()


def test_all_low_scores_still_narrow_to_tier_without_error():
    env = _Env()
    result, _ = env.run(_template(), scores=_scores({"euw1-az1": 1, "euw1-az2": 1, "euw1-az3": 1}))
    assert result.subnet_ids == SUBNETS
    env.logger.warning.assert_not_called()


# 3 ---------------------------------------------------------------------------
def test_unscored_subnet_dropped_when_others_scored():
    env = _Env()
    result, _ = env.run(_template(), scores=_scores({"euw1-az1": 4, "euw1-az2": 4}))
    assert result.subnet_ids == ["subnet-a", "subnet-b"]


def test_nothing_scored_unchanged():
    env = _Env()
    t = _template()
    result, _ = env.run(t, scores=_scores({"euw1-az9": 4}))
    assert result == t
    assert _warnings(env)


def test_narrow_pure():
    sz = {"a": "z1", "b": "z2", "c": "z3", "d": "z4"}
    assert _narrow(sz, {"z1": 3, "z2": 8, "z3": 8}) == ["b", "c"]
    assert _narrow(sz, {"z1": 3}) == ["a", "b", "c", "d"]
    assert _narrow(sz, {}) == ["a", "b", "c", "d"]
    assert _narrow(sz, {"z1": 5, "z2": 5, "z3": 5, "z4": 5}) == ["a", "b", "c", "d"]


# 4 ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "over, reason",
    [
        ({"price_type": "ondemand"}, "on-demand"),
        ({"price_type": "reserved"}, "reserved"),
        ({"subnet_ids": ["subnet-a"]}, "one subnet"),
        ({"machine_types": {}, "machine_type": None}, "no types"),
        ({"machine_types": {"m5.large": 1}}, "one type"),
        ({"machine_types": {"m5.large": 1, "m5a.large": 1}}, "two types"),
    ],
)
def test_no_call_cases(over, reason):
    env = _Env()
    t = _template(**over)
    result, calls = env.run(t)
    assert result == t and calls == [], reason
    env.logger.warning.assert_not_called()


def test_fewer_than_three_types_logs_debug():
    env = _Env()
    env.run(_template(machine_types={"m5.large": 1}))
    assert any("fewer than 3" in str(c) for c in env.logger.debug.call_args_list)


def test_three_types_calls():
    env = _Env()
    _, calls = env.run(_template(), scores=_scores({"euw1-az2": 9, "euw1-az1": 9}))
    assert calls


@pytest.mark.parametrize("itype", ["p4d.24xlarge", "g5.xlarge", "trn1.2xlarge", "inf2.xlarge"])
def test_exempt_family_single_type_calls(itype):
    env = _Env()
    t = _template(machine_types={itype: 1}, machine_type=itype)
    _, calls = env.run(t, scores=_scores({"euw1-az2": 9, "euw1-az1": 9}))
    assert calls


def test_type_starting_with_g_but_not_gpu_family_not_exempt():
    env = _Env()
    t = _template(machine_types={"gr6.xlarge": 1}, machine_type="gr6.xlarge")
    _, calls = env.run(t)
    assert calls == []


# 4a --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "price, expect_call",
    [
        (PriceType.SPOT, True),
        ("spot", True),
        (PriceType.HETEROGENEOUS, True),
        ("heterogeneous", True),
        (PriceType.ONDEMAND, False),
        ("ondemand", False),
        ("mixed", False),
        ("bogus", False),
    ],
)
def test_price_type_guard(price, expect_call):
    env = _Env()
    t = _template().model_copy(update={"price_type": price})
    _, calls = env.run(t, scores=_scores({"euw1-az2": 9, "euw1-az1": 9}))
    assert bool(calls) is expect_call


# 4b --------------------------------------------------------------------------
def _fleet(api, fleet_type=None, **over):
    data = {"provider_api": api}
    if fleet_type:
        data["fleet_type"] = fleet_type
    data.update(over)
    return _template(**data)


@pytest.mark.parametrize(
    "tpl, expect_call",
    [
        (lambda: _template(), True),
        (lambda: _fleet("EC2Fleet", "instant"), True),
        (lambda: _fleet("EC2Fleet", "request"), True),
        (lambda: _fleet("SpotFleet", "request"), True),
        (lambda: _fleet("EC2Fleet"), True),
        (lambda: _fleet("SpotFleet"), True),
        (lambda: _fleet("EC2Fleet", "maintain"), False),
        (lambda: _fleet("SpotFleet", "maintain"), False),
        (lambda: _template(provider_api="ASG"), False),
    ],
)
def test_one_shot_only(tpl, expect_call):
    env = _Env()
    t = tpl()
    result, calls = env.run(t, scores=_scores({"euw1-az2": 9, "euw1-az1": 9}))
    assert bool(calls) is expect_call
    if expect_call:
        assert result.subnet_ids == ["subnet-a", "subnet-b"]
    else:
        assert result == t


def test_unknown_fleet_type_untouched():
    env = _Env()
    t = _fleet("EC2Fleet", "request").model_copy(update={"fleet_type": "weird"})
    result, calls = env.run(t)
    assert result == t and calls == []


def test_defaulted_fleet_type_is_one_shot():
    t = _fleet("EC2Fleet")
    assert t.fleet_type in (AWSFleetType("request"), AWSFleetType("instant"))
    assert t.provider_api == ProviderApi("EC2Fleet")


# 4d --------------------------------------------------------------------------
def test_other_region_entries_ignored_and_exact_count_sent():
    env = _Env()
    resp = _scores({"euw1-az1": 9})
    resp["SpotPlacementScores"].append(
        {"Region": "us-east-1", "AvailabilityZoneId": "euw1-az2", "Score": 10}
    )
    resp["SpotPlacementScores"].append(
        {"Region": REGION, "AvailabilityZoneId": "euw1-az2", "Score": 9}
    )
    result, calls = env.run(_template(), count=1100, scores=resp)
    assert result.subnet_ids == ["subnet-a", "subnet-b"]
    for st in calls:
        st.assert_no_pending_responses()


# 5 ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "kwargs",
    [
        {"score_err": _client_error("UnauthorizedOperation")},
        {"score_err": _client_error("RequestLimitExceeded")},
        {"score_err": _client_error("SomeQuotaCode")},
        {"subnet_err": _client_error("UnauthorizedOperation", "DescribeSubnets")},
        {"scores": {"SpotPlacementScores": []}},
        {"scores": _scores({"euw1-az9": 7})},
    ],
)
def test_failure_falls_back_with_warning(kwargs):
    env = _Env()
    t = _template()
    result, _ = env.run(t, **kwargs)
    assert result == t
    assert len(_warnings(env)) == 1
    assert "credential" not in str(_warnings(env)).lower()


def test_malformed_response_falls_back():
    env = _Env()
    t = _template()
    env.service._fetcher.fetch = MagicMock(return_value=({"subnet-a": "z"}, "oops"))
    result = asyncio.run(env.service.rank_subnets(t, 3))
    assert result == t
    assert len(_warnings(env)) == 1


# 5a --------------------------------------------------------------------------
def test_fetcher_client_is_single_attempt_with_short_timeouts():
    env = _Env()
    env.service._fetcher._client()
    cfg = env.clients[-1].meta.config
    assert cfg.retries["total_max_attempts"] == 1
    assert cfg.connect_timeout == 2 and cfg.read_timeout == 5


@pytest.mark.parametrize(
    "status, body",
    [
        (
            503,
            b"<Response><Errors><Error><Code>ServiceUnavailable</Code></Error></Errors></Response>",
        ),
        (
            503,
            b"<Response><Errors><Error><Code>RequestLimitExceeded</Code><Message>x</Message>"
            b"</Error></Errors></Response>",
        ),
    ],
)
def test_http_failure_sends_exactly_one_request(status, body):
    env = _Env()
    client = env.service._fetcher._client()
    sent = []

    def _before_send(request, **_):
        sent.append(request)
        from botocore.awsrequest import AWSResponse

        class _Raw:
            def stream(self, **_):
                yield body

            def read(self, *_a, **_k):
                return body

        return AWSResponse(request.url, status, {}, _Raw())

    client.meta.events.register("before-send.ec2.*", _before_send)
    env.aws_client.session = MagicMock(client=lambda *a, **k: client)
    t = _template()
    result = asyncio.run(env.service.rank_subnets(t, 3))
    assert result == t
    assert len(sent) == 1


def test_hung_call_returns_template_within_budget():
    env = _Env()
    env.service._budget = 0.2
    env.service._fetcher.fetch = lambda *a, **k: time.sleep(1.0)
    t = _template()

    async def _timed():
        start = time.monotonic()
        return await env.service.rank_subnets(t, 3), time.monotonic() - start

    result, elapsed = asyncio.run(_timed())
    assert result == t
    assert elapsed < 0.9
    assert len(_warnings(env)) == 1


# 5b --------------------------------------------------------------------------
def test_warning_rate_limited_per_failure_class():
    env = _Env()
    env.service._fetcher.fetch = MagicMock(side_effect=_raise_client_error)
    t = _template()
    for _ in range(50):
        asyncio.run(env.service.rank_subnets(t, 3))
    assert len(_warnings(env)) == 1
    assert env.logger.debug.call_count >= 49


def _raise_client_error(*_a, **_k):
    raise ClientError(*_client_error())


# Docs ------------------------------------------------------------------------
def test_docs_cover_actions_and_env_var():
    iam = (REPO / "docs/root/deployment/iam-permissions.md").read_text()
    for action in SPOT_PLACEMENT_IAM_ACTIONS:
        assert iam.count(action) >= 2, action
    env_var = "ORB_AWS_SPOT_PLACEMENT_SCORE_ENABLED"
    for doc in (
        "docs/root/deployment/iam-permissions.md",
        "docs/root/configuration/environment-variables.md",
        "docs/root/providers/aws/spot-fleet.md",
    ):
        assert env_var in (REPO / doc).read_text(), doc


def test_no_azure_import_in_aws_package():
    src = Path(sps.__file__).read_text()
    assert not re.search(r"orb\.providers\.azure", src)


def test_fetcher_class_exposed():
    assert AWSSpotScoreFetcher
