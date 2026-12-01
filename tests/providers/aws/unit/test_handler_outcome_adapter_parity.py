"""The provisioning adapter and strategy read exactly what the handlers returned before.

Real handler subclasses return canned raw values through the public outcome-returning
methods; the adapter and strategy results are pinned to the values the dict-returning
handlers produced.
"""

import asyncio
from typing import Any
from unittest.mock import MagicMock

import pytest

from orb.domain.base.exceptions import InfrastructureError
from orb.domain.base.provider_fulfilment import CheckHostsStatusResult, ProviderFulfilment
from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.infrastructure.adapters.aws_provisioning_adapter import (
    AWSProvisioningAdapter,
)
from orb.providers.aws.infrastructure.handlers.shared import handler_outcomes
from tests.providers.aws.unit.handlers.test_handler_outcomes import _handler

pytestmark = pytest.mark.unit


def _adapter(handler: Any) -> AWSProvisioningAdapter:
    strategy = MagicMock()
    strategy.get_handler.return_value = handler
    return AWSProvisioningAdapter(MagicMock(), MagicMock(), strategy)


class _Boom:
    def __str__(self) -> str:
        return "boom"


CANCEL_ROWS = [
    ({"status": "success", "message": "m"}, "aborted", "m"),
    ({"status": "success", "already_gone": True, "message": "m"}, "already_gone", "m"),
    ({"status": "success", "already_gone": "yes", "message": "m"}, "aborted", "m"),
    ({"status": "success"}, "aborted", ""),
    ({"status": "error", "message": "denied"}, "failed", "denied"),
    ({"status": "error", "message": ""}, "failed", ""),
    ({"message": "no status"}, "failed", "no status"),
    ({"status": "weird", "message": "w"}, "failed", "w"),
    ({"status": "error", "message": None}, "failed", "None"),
    (None, "failed", ""),
    ("text", "failed", ""),
]


@pytest.mark.parametrize("raw,outcome,message", CANCEL_ROWS)
def test_cancel_rows(raw, outcome, message):
    handler = _handler()
    handler.cancel_raw = raw
    (got,) = _adapter(handler).cancel_resources("ASG", ["a-1"], "req-1")
    assert got == {"resource_id": "a-1", "outcome": outcome, "message": message}


def test_cancel_handler_exception_is_failed_with_its_text():
    handler = _handler()

    def raise_boom(resource_id, request_id):
        raise RuntimeError("boom")

    handler._cancel_resource_internal = raise_boom  # type: ignore[method-assign]
    (got,) = _adapter(handler).cancel_resources("ASG", ["a-1"], "req-1")
    assert got == {"resource_id": "a-1", "outcome": "failed", "message": "boom"}


def test_acquire_returns_the_handlers_own_dict():
    handler = _handler()
    handler.acquire_raw = {"success": True, "resource_ids": ["i-1"], "provider_data": {"x": 1}}
    request = MagicMock()
    result = handler_outcomes.handler_result_of(handler.acquire_hosts(request, MagicMock()))
    assert result is handler.acquire_raw


def test_acquire_success_returns_the_handlers_own_dict_through_the_adapter():
    handler = _handler()
    handler.acquire_raw = {"success": True, "resource_ids": ["i-1"], "instances": [{"a": 1}]}
    adapter = _adapter(handler)
    adapter._resolve_template_image = lambda t: t  # type: ignore[method-assign]
    adapter._get_handler_for_template = lambda t: handler  # type: ignore[method-assign]
    request = MagicMock()
    request.metadata = {}
    template = AWSTemplate(
        template_id="tpl-1",
        name="tpl",
        provider_api="ASG",
        machine_types={"t3.micro": 1},
        image_id="ami-12345678",
        max_instances=5,
        subnet_ids=["subnet-1"],
        security_group_ids=["sg-1"],
    )
    assert asyncio.run(adapter.provision_resources(request, template)) is handler.acquire_raw


@pytest.mark.parametrize(
    "raw,text",
    [
        ({"success": False, "error_message": "no capacity"}, "no capacity"),
        ({"success": False, "error_message": ""}, ""),
        ({"success": False, "error_message": None}, "None"),
        ({"success": False}, "Provider handler returned failure"),
    ],
)
def test_acquire_failure_dict_raises_with_the_dict_text(raw, text):
    handler = _handler()
    handler.acquire_raw = raw
    adapter = _adapter(handler)
    adapter._resolve_template_image = lambda t: t  # type: ignore[method-assign]
    request = MagicMock()
    request.metadata = {}
    aws_template = AWSTemplate(
        template_id="tpl-1",
        name="tpl",
        provider_api="ASG",
        machine_types={"t3.micro": 1},
        image_id="ami-12345678",
        max_instances=5,
        subnet_ids=["subnet-1"],
        security_group_ids=["sg-1"],
    )
    adapter._get_handler_for_template = lambda t: handler  # type: ignore[method-assign]
    with pytest.raises(InfrastructureError) as err:
        asyncio.run(adapter.provision_resources(request, aws_template))
    assert str(err.value).endswith(text)


def test_describe_reads_back_the_handlers_result():
    from orb.providers.aws.configuration.config import AWSProviderConfig
    from orb.providers.aws.strategy.aws_provider_strategy import AWSProviderStrategy
    from orb.providers.base.strategy.provider_strategy import (
        ProviderOperation,
        ProviderOperationType,
    )

    fulfilment = ProviderFulfilment(state="partial", message="2 of 3", final=True)
    result = CheckHostsStatusResult(instances=[{"instance_id": "i-1"}], fulfilment=fulfilment)
    handler = _handler()
    handler.status_raw = result
    strategy = AWSProviderStrategy(
        config=AWSProviderConfig(region="us-east-1"),  # type: ignore[call-arg]
        logger=MagicMock(),
        aws_client_resolver=lambda: MagicMock(),
        provider_name="aws-test",
    )
    strategy._handler_registry = MagicMock()
    strategy._handler_registry.get_handler.return_value = handler
    operation = ProviderOperation(
        operation_type=ProviderOperationType.DESCRIBE_RESOURCE_INSTANCES,
        parameters={"resource_ids": ["fleet-1"], "provider_api": "RunInstances"},
    )
    got = asyncio.run(strategy._handle_describe_resource_instances(operation))
    assert got.success is True
    assert got.data == {"instances": [{"instance_id": "i-1"}]}
    assert got.metadata["provider_fulfilment"] is fulfilment
    assert got.metadata["instance_count"] == 1
