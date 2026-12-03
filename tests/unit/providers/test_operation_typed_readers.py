"""Provider readers see the same values from typed fields and from legacy parameters."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from orb.application.dto.template import TemplateDTO
from orb.domain.base.operations import Operation, OperationType
from orb.infrastructure.scheduler.base.strategy import BaseSchedulerStrategy
from orb.infrastructure.scheduler.hostfactory.hostfactory_strategy import (
    HostFactorySchedulerStrategy,
)
from orb.providers.aws.services.instance_operation_service import AWSInstanceOperationService
from orb.providers.azure.services.operation_parsing import operation_request_id
from orb.providers.azure.services.power_operation_service import AzurePowerOperationService
from orb.providers.gcp.services.operation_parameters import GCPMutationParameters

TERMINATE = OperationType.TERMINATE_INSTANCES


def test_scheduler_row_equals_the_template_dict_and_is_carried_by_reference():
    dto = TemplateDTO(
        template_id="t",
        provider_type="aws",
        provider_api="RunInstances",
        machine_types={"m5.large": 1},
        subnet_ids=["s-1"],
        tags={"k": "v"},
        metadata={"a": 1},
    )
    for scheduler in (BaseSchedulerStrategy, HostFactorySchedulerStrategy):
        row = scheduler.format_template_for_provider(object(), dto)
        assert row == dto.to_dict()
        operation = Operation(OperationType.CREATE_INSTANCES, template_config=row)
        assert operation.parameters["template_config"] is row


class TestAwsTerminateOrigin:
    origin = staticmethod(AWSInstanceOperationService._origin_request_id)

    def test_origin_wins_for_legacy_and_typed_producers(self):
        legacy = Operation(TERMINATE, {"request_id": "origin"})
        typed = Operation(TERMINATE, origin_request_id="origin")
        assert self.origin(legacy) == self.origin(typed) == "origin"

    def test_empty_origin_is_kept(self):
        assert self.origin(Operation(TERMINATE, origin_request_id="")) == ""

    def test_return_request_is_used_when_no_origin_is_set(self):
        request = SimpleNamespace(request_id="return-1")
        assert self.origin(Operation(TERMINATE, request=request)) == "return-1"
        assert self.origin(Operation(TERMINATE)) == ""


@pytest.mark.parametrize(
    "operation_type",
    [
        OperationType.CREATE_INSTANCES,
        OperationType.CANCEL_PROVISIONING,
        OperationType.GET_INSTANCE_STATUS,
    ],
)
def test_azure_request_id_comes_from_the_operation_then_the_context(operation_type):
    context = {"request_id": "from-context"}
    legacy = Operation(operation_type, {"request_id": "req"}, context)
    typed = (
        Operation(operation_type, context, request_id="req")
        if False
        else Operation(operation_type, context=context, request_id="req")
    )
    assert operation_request_id(legacy) == operation_request_id(typed) == "req"
    assert operation_request_id(Operation(operation_type, context=context)) == "from-context"


def test_azure_describe_without_an_id_uses_the_context():
    operation = Operation(OperationType.DESCRIBE_RESOURCE_INSTANCES, context={"request_id": "ctx"})
    assert operation_request_id(operation) == "ctx"


@pytest.mark.asyncio
@pytest.mark.parametrize("deallocate,expected", [(None, True), (True, True), (False, False)])
async def test_azure_stop_deallocates_unless_explicitly_disabled(deallocate, expected):
    service = AzurePowerOperationService(
        logger=MagicMock(), handler_provider=MagicMock(), default_resource_group=None
    )
    service._dispatch_async = AsyncMock()
    await service.stop_instances_async(
        Operation(OperationType.STOP_INSTANCES, deallocate=deallocate)
    )
    assert service._dispatch_async.call_args.kwargs["deallocate"] is expected


@pytest.mark.asyncio
async def test_azure_stop_honours_a_parameters_write_after_construction():
    service = AzurePowerOperationService(
        logger=MagicMock(), handler_provider=MagicMock(), default_resource_group=None
    )
    service._dispatch_async = AsyncMock()
    operation = Operation(OperationType.STOP_INSTANCES)
    operation.parameters["deallocate"] = False
    await service.stop_instances_async(operation)
    assert service._dispatch_async.call_args.kwargs["deallocate"] is False


def test_gcp_mutation_parameters_match_between_legacy_and_typed_input():
    fields = {
        "instance_ids": ["i-1"],
        "resource_ids": ["mig"],
        "provider_api": "MIG",
        "requested_count": 2,
        "request_metadata": {"project_id": "p", "zone": "z"},
    }
    legacy = GCPMutationParameters.from_operation(Operation(TERMINATE, dict(fields)))
    typed = GCPMutationParameters.from_operation(Operation(TERMINATE, **fields))
    assert legacy == typed
    assert typed.instance_ids == ["i-1"] and typed.request_metadata.zone == "z"


def test_gcp_null_entries_fall_back_to_model_defaults():
    params = GCPMutationParameters.from_operation(
        Operation(TERMINATE, {"instance_ids": None, "region": None})
    )
    assert params.instance_ids == [] and params.region is None
