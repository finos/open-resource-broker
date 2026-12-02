"""AWS spot placement scoring for one-shot launches.

EC2 scores the whole instance-type set per availability zone (it does not score
types independently), so the rankable axis is the zone. The service asks EC2 for
zone scores, then narrows a template's subnets to the zones in the top score tier.
Scores are advisory: every failure leaves the template untouched and launches
proceed exactly as they would with scoring off.

Layers:
    AWSSpotScoreFetcher      the only code that talks to EC2
    _narrow                  pure subnet selection
    AWSSpotPlacementService  guards, fallback and logging
"""

import asyncio
import re
import time
from enum import Enum
from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from orb.domain.base.ports import LoggingPort
from orb.domain.base.value_objects import PriceType
from orb.infrastructure.utilities.network_utils import TimeoutConfig
from orb.providers.aws.utilities.boto_config import get_boto3_config

if TYPE_CHECKING:
    from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
    from orb.providers.aws.infrastructure.aws_client import AWSClient

# IAM actions needed only while spot placement scoring is enabled.
SPOT_PLACEMENT_IAM_ACTIONS = ("ec2:GetSpotPlacementScores", "ec2:DescribeSubnets")

_CALL_TIMEOUT = TimeoutConfig(connect=2, read=5)
_TOTAL_BUDGET_SECONDS = 8.0
_WARN_INTERVAL_SECONDS = 15 * 60
_MIN_TYPES = 3
# AWS states the three-type minimum does not apply to these families.
_EXEMPT_FAMILY = re.compile(r"^(p|g|trn|inf)\d")
_ONE_SHOT_FLEET_TYPES = frozenset({"instant", "request"})
_SCORED_PRICE_TYPES = frozenset({PriceType.SPOT.value, PriceType.HETEROGENEOUS.value})


def _text(value: Any) -> str:
    return str(value.value if isinstance(value, Enum) else value)


def _narrow(subnet_zone: dict[str, str], zone_scores: dict[str, int]) -> list[str]:
    """Return the subnets whose zone holds the top score, in their original order.

    Fewer than two scored subnets is too little signal to narrow on, so every
    subnet is returned unchanged.
    """
    scored = {s: zone_scores[z] for s, z in subnet_zone.items() if z in zone_scores}
    if len(scored) < 2:
        return list(subnet_zone)
    top = max(scored.values())
    return [s for s, score in scored.items() if score == top]


class AWSSpotScoreFetcher:
    """Reads subnet zones and zone scores from EC2 with one attempt per call."""

    def __init__(self, aws_client: "AWSClient") -> None:
        self._aws_client = aws_client

    def _client(self) -> Any:
        config = get_boto3_config(
            timeout=_CALL_TIMEOUT,
            single_attempt=True,
            region_name=self._aws_client.region_name,
        )
        return self._aws_client.session.client("ec2", config=config)

    def fetch(
        self, subnet_ids: list[str], instance_types: list[str], count: int
    ) -> tuple[dict[str, str], dict[str, int]]:
        """Return ``(subnet -> zone id, zone id -> score)``; raises on any failure."""
        client = self._client()
        described = client.describe_subnets(SubnetIds=subnet_ids)["Subnets"]
        by_id = {s["SubnetId"]: s["AvailabilityZoneId"] for s in described}
        subnet_zone = {s: by_id[s] for s in subnet_ids if s in by_id}

        region = self._aws_client.region_name
        response = client.get_spot_placement_scores(
            InstanceTypes=instance_types,
            TargetCapacity=count,
            RegionNames=[region],
            SingleAvailabilityZone=True,
        )
        zone_scores = {
            entry["AvailabilityZoneId"]: int(entry["Score"])
            for entry in response["SpotPlacementScores"]
            if entry["Region"] == region
        }
        return subnet_zone, zone_scores


class AWSSpotPlacementService:
    """Narrows a template's subnets by spot placement score before a one-shot launch."""

    def __init__(self, aws_client: "AWSClient", logger: LoggingPort) -> None:
        """Bind the AWS client and logger."""
        self._aws_client = aws_client
        self._logger = logger
        self._fetcher = AWSSpotScoreFetcher(aws_client)
        self._budget = _TOTAL_BUDGET_SECONDS
        self._last_warned: dict[str, float] = {}

    async def rank_subnets(self, template: "AWSTemplate", count: int) -> "AWSTemplate":
        """Return the template with narrowed subnets, or unchanged on any failure."""
        try:
            config = self._aws_client.get_selected_aws_provider_config()
            if config is None or config.spot_placement_score_enabled is not True:
                return template
            types = list(template.machine_types or {})
            if not self._eligible(template, types, count):
                return template

            subnet_zone, zone_scores = await asyncio.wait_for(
                asyncio.to_thread(self._fetcher.fetch, list(template.subnet_ids), types, count),
                self._budget,
            )
            narrowed = _narrow(subnet_zone, zone_scores)
            if not zone_scores or not any(z in zone_scores for z in subnet_zone.values()):
                self._warn("no_match", "no scored zone matches the template subnets")
                return template
            if narrowed == list(template.subnet_ids):
                return template
            return template.model_copy(update={"subnet_ids": narrowed})
        except Exception as exc:  # scoring is advisory and must never block a launch
            self._warn(*self._classify(exc))
            return template

    def _eligible(self, template: "AWSTemplate", types: list[str], count: int) -> bool:
        if not isinstance(count, int) or count < 1 or len(template.subnet_ids or []) < 2:
            return False
        if not self._is_one_shot(template):
            return False
        if _text(template.price_type) not in _SCORED_PRICE_TYPES:
            return False
        distinct = {t.lower() for t in types}
        if len(distinct) < _MIN_TYPES and not (
            distinct and all(_EXEMPT_FAMILY.match(t.split(".")[0]) for t in distinct)
        ):
            self._logger.debug("spot placement scoring skipped: fewer than 3 instance types")
            return False
        return True

    @staticmethod
    def _is_one_shot(template: "AWSTemplate") -> bool:
        """ASG and ``maintain`` fleets replace capacity for their lifetime, so they are skipped."""
        api = _text(template.provider_api)
        if api == "RunInstances":
            return True
        if api in ("EC2Fleet", "SpotFleet"):
            return template.fleet_type is not None and _text(template.fleet_type) in (
                _ONE_SHOT_FLEET_TYPES
            )
        return False

    @staticmethod
    def _classify(exc: Exception) -> tuple[str, str]:
        if isinstance(exc, ClientError):
            error = exc.response.get("Error", {})
            return f"client_error:{error.get('Code', 'unknown')}", str(error.get("Message", ""))
        if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
            return "timeout", "scoring exceeded its time budget"
        return type(exc).__name__, str(exc)

    def _warn(self, failure: str, detail: str) -> None:
        """Warn once per failure class per interval; repeats go to debug."""
        now = time.monotonic()
        last = self._last_warned.get(failure)
        message = (
            "Spot placement scoring unavailable (%s): %s. Launching with the template's subnets."
        )
        if last is None or now - last >= _WARN_INTERVAL_SECONDS:
            self._last_warned[failure] = now
            self._logger.warning(message, failure, detail)
        else:
            self._logger.debug(message, failure, detail)
