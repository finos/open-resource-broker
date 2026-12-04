"""Pin the RunInstances parameters the handler builds for a template and request.

Every case drives only the handler entry points and compares the whole result
(parameters, the template context handed to the spec service, and the calls made
to the spec service and the launch template manager) with a stored table.
Timestamps are normalised, and checked separately to be UTC ISO-8601 values.
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.exceptions.aws_exceptions import AWSValidationError
from orb.providers.aws.infrastructure.handlers.run_instances.handler import RunInstancesHandler
from orb.providers.aws.infrastructure.launch_template.manager import (
    LTInspection,
    LTNetworkingState,
)
from tests.providers.aws.template_defaults_support import DefaultSpecService

GOLDEN_FILE = Path(__file__).parent / "golden" / "run_instances_params.json"
_TS = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?\+00:00$")

_NATIVE_FULL = {"ImageId": "ami-native", "MinCount": 3, "MaxCount": 4}
_NATIVE_BARE = {"ImageId": "ami-native"}


class _SpecService:
    """Real default-spec rendering, recording every call and optionally overriding the spec."""

    def __init__(self, native: Optional[dict[str, Any]]) -> None:
        self._default = DefaultSpecService()
        self._native = native
        self.calls: list[dict[str, Any]] = []

    def process_provider_api_spec_with_merge(self, template, request, spec_type, context):
        self.calls.append({"call": "merge", "spec_type": spec_type, "context": dict(context)})
        return json.loads(json.dumps(self._native)) if self._native is not None else None

    def render_default_spec(self, spec_type, context):
        self.calls.append({"call": "default", "spec_type": spec_type, "context": dict(context)})
        return self._default.render_default_spec(spec_type, context)


def _template(**overrides: Any) -> AWSTemplate:
    fields: dict[str, Any] = dict(
        template_id="tpl-1",
        name="tpl",
        provider_api="RunInstances",
        machine_types={"t3.micro": 1},
        machine_image="ami-12345678",
        max_machines=20,
        price_type="ondemand",
        subnet_ids=["subnet-1"],
        security_group_ids=["sg-1"],
    )
    fields.update(overrides)
    return AWSTemplate(**fields)


def _handler(service: Optional[_SpecService], lt_state: Optional[LTNetworkingState] = None):
    config_port = MagicMock()
    config_port.get_resource_prefix.return_value = "orb-"
    config_port.get_package_info.return_value = {"name": "orb-py"}
    manager = MagicMock()
    inspected: list[Any] = []

    def inspect(lt_id, version):
        inspected.append([lt_id, version])
        return LTInspection(
            networking=lt_state or LTNetworkingState.NO_NETWORKING, sets_market_options=False
        )

    manager.inspect_launch_template.side_effect = inspect
    manager.create_or_update_launch_template.return_value = SimpleNamespace(
        template_id="lt-new", version="7"
    )
    handler: Any = RunInstancesHandler(
        MagicMock(),
        MagicMock(),
        MagicMock(),
        manager,
        config_port=config_port,
        config_sections_port=config_port,
        aws_native_spec_service=service,
    )
    return handler, inspected


def _request(count: int = 3) -> Any:
    request = MagicMock()
    request.request_id = "req-1"
    request.requested_count = count
    return request


_TAGS = {
    "none": {},
    "custom": {"Team": "a", "Env": "dev"},
    "quoted": {"Note": 'a "b" \\ c', "Cost Center": "42"},
}


def _cases() -> dict[str, dict[str, Any]]:
    cases: dict[str, dict[str, Any]] = {}
    for price in ("spot", "ondemand", "heterogeneous"):
        for max_price in (None, 0.05, 0.0):
            for tags_id, tags in _TAGS.items():
                tpl = dict(price_type=price, max_price=max_price, tags=tags)
                name = f"{price}-{max_price}-{tags_id}"
                cases[f"default-{name}"] = dict(mode="default", template=tpl)
                cases[f"legacy-{name}"] = dict(mode="legacy", template=tpl)
    for count in (1, 3):
        for native_id, native in (("full", _NATIVE_FULL), ("bare", _NATIVE_BARE)):
            cases[f"native-{native_id}-{count}"] = dict(
                mode="native", native=native, count=count, template=dict(price_type="spot")
            )
    for types_id, types in (
        ("none", {}),
        ("one", {"m5.large": 1}),
        ("many", {"m5.large": 1, "c5.large": 2}),
    ):
        for subnets_id, subnets, sgs in (
            ("both", ["subnet-1", "subnet-2"], ["sg-1"]),
            ("none", [], []),
        ):
            tpl = dict(machine_types=types, subnet_ids=subnets, security_group_ids=sgs)
            cases[f"default-types-{types_id}-net-{subnets_id}"] = dict(mode="default", template=tpl)
            cases[f"legacy-types-{types_id}-net-{subnets_id}"] = dict(mode="legacy", template=tpl)
    flags = dict(machine_ssh_key="key-1", machine_bootstrap="#!/bin/sh", machine_role="role-1")
    cases["default-flags-set"] = dict(
        mode="default", template=dict(monitoring_enabled=True, **flags)
    )
    cases["default-flags-monitoring-false"] = dict(
        mode="default", template=dict(monitoring_enabled=False)
    )
    cases["default-flags-unset"] = dict(mode="default", template={})
    for state in LTNetworkingState:
        for shape_id, shape in (
            ("many", dict(subnet_ids=["s-1", "s-2"], security_group_ids=["sg-1"])),
            ("one", dict(subnet_ids=["s-1"], security_group_ids=[])),
            ("sgs", dict(subnet_ids=[], security_group_ids=["sg-1", "sg-2"])),
            ("none", dict(subnet_ids=[], security_group_ids=[])),
        ):
            cases[f"legacy-lt-{state.name}-{shape_id}"] = dict(
                mode="legacy",
                lt_state=state.name,
                template=dict(launch_template_id="lt-user", **shape),
            )
    cases["response-default-ondemand"] = dict(mode="response", template={})
    cases["response-default-spot"] = dict(
        mode="response", template=dict(price_type="spot", max_price=0.05)
    )
    cases["response-legacy-spot"] = dict(
        mode="response", legacy=True, template=dict(price_type="spot", max_price=0.05)
    )
    cases["response-fallback-default"] = dict(
        mode="response",
        fail_first=True,
        template=dict(price_type="spot", fallback_to_ondemand=True, launch_template_id="lt-user"),
    )
    cases["response-fallback-native"] = dict(
        mode="response",
        fail_first=True,
        native=_NATIVE_BARE,
        template=dict(price_type="spot", fallback_to_ondemand=True),
    )
    return cases


def _normalise(value: Any, seen: list[str]) -> Any:
    if isinstance(value, str) and _TS.match(value):
        seen.append(value)
        return "<TS>"
    if isinstance(value, dict):
        return {k: _normalise(v, seen) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalise(v, seen) for v in value]
    return value


def run_case(case: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    mode = case["mode"]
    use_native = mode != "legacy" and not case.get("legacy")
    service = _SpecService(case.get("native")) if use_native else None
    state = LTNetworkingState[case["lt_state"]] if "lt_state" in case else None
    handler, inspected = _handler(service, state)
    template = _template(**case["template"])
    request = _request(case.get("count", 3))
    out: dict[str, Any] = {}
    try:
        if mode == "legacy":
            out["params"] = handler._create_run_instances_params_legacy(
                template, request, "lt-1", "$Latest"
            )
        elif mode == "response":
            sent: list[dict[str, Any]] = []
            outcomes: list[Any] = [{"ReservationId": "r-1", "Instances": [{"InstanceId": "i-1"}]}]
            if case.get("fail_first"):
                outcomes.insert(
                    0,
                    ClientError(
                        {"Error": {"Code": "InsufficientInstanceCapacity", "Message": "x"}},
                        "RunInstances",
                    ),
                )

            def run(params):
                sent.append(json.loads(json.dumps(params)))
                outcome = outcomes.pop(0)
                if isinstance(outcome, Exception):
                    raise outcome
                return outcome

            handler._run_instances = run
            out["response"] = handler._create_instances_with_response(request, template)
            out["sent"] = [{k: v for k, v in p.items() if k != "ClientToken"} for p in sent]
        else:
            out["params"] = handler._create_run_instances_params(
                template, request, "lt-1", "$Latest"
            )
    except AWSValidationError as exc:
        out["error"] = type(exc).__name__
    out["inspected"] = inspected
    if service is not None:
        out["spec_calls"] = service.calls
    seen: list[str] = []
    return _normalise(json.loads(json.dumps(out, default=str)), seen), seen


@pytest.mark.parametrize("case_id", sorted(_cases()))
def test_run_instances_params_match_golden(case_id: str) -> None:
    golden = json.loads(GOLDEN_FILE.read_text())
    actual, seen = run_case(_cases()[case_id])

    assert actual == golden[case_id]["result"]
    assert len(seen) == golden[case_id]["timestamps"]
    for value in seen:
        parsed = datetime.fromisoformat(value)
        assert parsed.tzinfo is not None and parsed.utcoffset() == timezone.utc.utcoffset(None)


def test_every_case_has_a_golden_entry() -> None:
    assert sorted(json.loads(GOLDEN_FILE.read_text())) == sorted(_cases())
