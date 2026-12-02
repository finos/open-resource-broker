"""Helpers that run the real AWSProviderStrategy.execute_operation under moto.

Used by the typed-outcome gate and parity tests. The strategy comes from the DI
container (as in test_cqrs_control_loop.py); its handlers and instance service
are swapped for moto-backed ones by ``_inject_moto_factory``.
"""

from __future__ import annotations

from typing import Any

import pytest

from orb.providers.base.strategy import ProviderOperation, ProviderOperationType
from tests.providers.aws.conftest import _inject_moto_factory
from tests.providers.aws.handler_helpers import make_moto_aws_client

PROVIDER_NAME = "aws_moto_eu-west-2"


def _strip_instance_tag_specs(handler: Any) -> None:
    """Moto rejects ResourceType=instance in SpotFleet TagSpecifications."""
    original = handler._config_builder.build

    def _patched(**kwargs: Any) -> dict:
        config = original(**kwargs)
        config["TagSpecifications"] = [
            ts for ts in config.get("TagSpecifications", []) if ts.get("ResourceType") != "instance"
        ]
        return config

    handler._config_builder.build = _patched


def build_moto_strategy() -> Any:
    """Return the DI-wired AWSProviderStrategy backed by moto handlers."""
    from orb.providers.registry import get_provider_registry
    from tests.providers.aws.handler_helpers import make_logger

    registry = get_provider_registry()
    registry._strategy_cache.pop(PROVIDER_NAME, None)
    _inject_moto_factory(make_moto_aws_client(set_region_name=True), make_logger(), None)
    strategy = registry.get_or_create_strategy(PROVIDER_NAME)
    assert strategy is not None
    spot = strategy._get_handler_registry()._handler_cache.get("SpotFleet")
    if spot is not None:
        _strip_instance_tag_specs(spot)
    return strategy


def template_config_for(template_id: str) -> dict[str, Any]:
    """Format a configured template the way the provisioning orchestrator does."""
    from orb.application.ports.scheduler_port import SchedulerPort
    from orb.infrastructure.di.container import get_container
    from orb.infrastructure.template.configuration_manager import TemplateConfigurationManager

    container = get_container()
    template = container.get(TemplateConfigurationManager).get_template(template_id)
    assert template is not None, template_id
    return container.get(SchedulerPort).format_template_for_provider(template)


def create_operation(
    template_id: str, request_id: str = "req-00000000-0000-0000-0000-000000000001", count: int = 1
) -> ProviderOperation:
    return ProviderOperation(
        operation_type=ProviderOperationType.CREATE_INSTANCES,
        parameters={
            "template_config": template_config_for(template_id),
            "count": count,
            "request_id": request_id,
            "request_metadata": {},
        },
        context={"correlation_id": request_id, "request_id": request_id, "dry_run": False},
    )


def terminate_operation(
    instance_ids: list[str], provider_api: str = "RunInstances", **extra: Any
) -> ProviderOperation:
    return ProviderOperation(
        operation_type=ProviderOperationType.TERMINATE_INSTANCES,
        parameters={
            "instance_ids": instance_ids,
            "template_id": "RunInstances-OnDemand",
            "provider_api": provider_api,
            "request_id": "req-00000000-0000-0000-0000-000000000001",
            **extra,
        },
        context={"correlation_id": "ret-1", "request_id": "ret-1"},
    )


async def launch_instances(strategy: Any, count: int = 1) -> list[str]:
    created = await strategy.execute_operation(
        create_operation("RunInstances-OnDemand", count=count)
    )
    assert created.success, created.error_message
    return [i["instance_id"] for i in created.data["instances"]]


RETURN_ROWS = (
    "adapter-success",
    "direct-client-success",
    "direct-client-duplicate-ids",
    "TERMINATE_FLEET_ERROR",
    "TERMINATE_INSTANCES_ERROR",
)


def prepare_return_row(
    row: str, strategy: Any, monkeypatch: pytest.MonkeyPatch, ids: list[str]
) -> tuple[list[str], str]:
    """Arrange a terminate row; returns (requested ids, provider_api).

    Every row except adapter-success makes the provisioning adapter's release fail:
    RunInstances then falls back to the direct client, a fleet api reports
    TERMINATE_FLEET_ERROR. TERMINATE_INSTANCES_ERROR also makes the direct terminate
    helper raise. The duplicate row requests the same id twice.
    """
    from orb.providers.aws.services import instance_operation_service

    def _boom(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("injected failure")

    if row != "adapter-success":
        adapter = strategy._get_instance_service()._provisioning_adapter
        monkeypatch.setattr(adapter, "release_resources", _boom)
    if row == "TERMINATE_INSTANCES_ERROR":
        monkeypatch.setattr(instance_operation_service, "terminate_skipping_missing", _boom)
    if row == "direct-client-duplicate-ids":
        ids = [ids[0], ids[0]]
    return ids, "EC2Fleet" if row == "TERMINATE_FLEET_ERROR" else "RunInstances"
