"""Config loading and create_instances seam for AWS spot placement scoring."""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from orb.providers.aws.configuration.config import AWSProviderConfig
from orb.providers.aws.services.instance_operation_service import AWSInstanceOperationService
from orb.providers.base.strategy.provider_strategy import ProviderOperation, ProviderOperationType

pytestmark = pytest.mark.unit

ENV = "ORB_AWS_SPOT_PLACEMENT_SCORE_ENABLED"


def test_default_off(monkeypatch):
    monkeypatch.delenv(ENV, raising=False)
    assert AWSProviderConfig().spot_placement_score_enabled is False


def test_env_var_enables(monkeypatch):
    monkeypatch.setenv(ENV, "true")
    assert AWSProviderConfig().spot_placement_score_enabled is True


def test_misspelled_env_var_leaves_off(monkeypatch):
    monkeypatch.setenv("ORB_AWS_SPOT_PLACEMENT_SCORES_ENABLED", "true")
    assert AWSProviderConfig().spot_placement_score_enabled is False


def test_provider_config_block_enables(monkeypatch):
    monkeypatch.delenv(ENV, raising=False)
    block = json.loads('{"region": "eu-west-1", "spot_placement_score_enabled": true}')
    assert AWSProviderConfig(**block).spot_placement_score_enabled is True


def _service(enabled=True):
    aws_client = MagicMock()
    aws_client.get_selected_aws_provider_config.return_value.spot_placement_score_enabled = enabled
    adapter = MagicMock()
    adapter.provision_resources = AsyncMock(return_value={"resource_ids": ["fleet-1"]})
    svc = AWSInstanceOperationService(
        aws_client=aws_client,
        logger=MagicMock(),
        provisioning_adapter=adapter,
        machine_adapter=MagicMock(),
    )
    return svc, adapter


def _op():
    return ProviderOperation(
        operation_type=ProviderOperationType.CREATE_INSTANCES,
        parameters={
            "count": 2,
            "template_config": {
                "template_id": "t1",
                "image_id": "ami-12345678",
                "provider_api": "RunInstances",
                "price_type": "spot",
                "machine_types": {"m5.large": 1, "m5a.large": 1, "m4.large": 1},
                "subnet_ids": ["subnet-a", "subnet-b", "subnet-c"],
                "security_group_ids": ["sg-1"],
            },
        },
    )


def test_adapter_receives_narrowed_template():
    svc, adapter = _service()

    async def narrow(template, count):
        return template.model_copy(update={"subnet_ids": ["subnet-b"]})

    svc._spot_placement.rank_subnets = narrow
    asyncio.run(svc.create_instances(_op(), {"RunInstances": MagicMock()}))
    assert adapter.provision_resources.call_args.args[1].subnet_ids == ["subnet-b"]


def test_scorer_failure_keeps_original_template():
    svc, adapter = _service()
    svc._spot_placement._fetcher.fetch = MagicMock(side_effect=RuntimeError("boom"))
    asyncio.run(svc.create_instances(_op(), {"RunInstances": MagicMock()}))
    assert adapter.provision_resources.call_args.args[1].subnet_ids == [
        "subnet-a",
        "subnet-b",
        "subnet-c",
    ]
