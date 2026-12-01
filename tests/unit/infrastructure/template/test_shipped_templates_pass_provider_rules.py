"""Every shipped and example template loads under the provider rules.

Rows go through the load shape: the HostFactory strategy reads and maps the
file (defaults applied), then the manager converts the rows with the real
provider registry.  A row the rules reject is skipped, so a shipped row that
no longer passes shows up here before it disappears from a deployment.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from orb.domain.template.factory import TemplateFactory
from orb.infrastructure.scheduler.hostfactory.field_mapping_registry import FieldMappingRegistry
from orb.infrastructure.scheduler.hostfactory.hostfactory_strategy import (
    HostFactorySchedulerStrategy,
)
from orb.infrastructure.template.configuration_manager import TemplateConfigurationManager
from orb.infrastructure.template.provider_rules import ProviderTemplateRules
from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.scheduler.hostfactory_field_mapping import AWSFieldMapping
from orb.providers.azure.domain.template.azure_template_aggregate import AzureTemplate
from orb.providers.gcp.configuration.template_extension import GCPTemplateExtensionConfig
from orb.providers.gcp.domain.template.gcp_template_aggregate import GCPTemplate
from tests.providers.aws.template_defaults_support import make_defaults_service
from tests.providers.contract.fresh_registry import freshly_registered_providers

ROOT = Path(__file__).resolve().parents[4]
TEMPLATE_FILES = [
    "config/aws_templates.json",
    "tests/fixtures/config/test_awsprov_templates.json",
    "tests/fixtures/config/awsprov_templates.json",
]
GCP_CONFIG = {
    "project_id": "orb-example-12345",
    "region": "us-central1",
    "zones": ["us-central1-a"],
}


def _instance(name: str, type_: str, config: dict[str, Any] | None = None) -> SimpleNamespace:
    return SimpleNamespace(name=name, type=type_, enabled=True, config=config or {})


INSTANCES = [
    _instance("aws-default", "aws", {"region": "us-east-1"}),
    _instance("azure-1", "azure"),
    _instance("gcp-1", "gcp", GCP_CONFIG),
]


@pytest.fixture(scope="module")
def registry():
    with freshly_registered_providers() as populated:
        yield populated


@pytest.fixture
def manager(registry):
    config_manager = MagicMock()
    config_manager.get_provider_config.return_value = SimpleNamespace(
        providers=INSTANCES, get_active_providers=lambda: INSTANCES
    )
    factory = TemplateFactory()
    factory.register_provider_template_class("aws", AWSTemplate)
    factory.register_provider_template_class("azure", AzureTemplate)
    factory.register_provider_template_class("gcp", GCPTemplate)
    return TemplateConfigurationManager(
        config_manager=config_manager,
        scheduler_strategy=MagicMock(),
        logger=MagicMock(),
        storage_service=MagicMock(),
        template_factory=factory,
        registry=registry,
    )


def _read_file(path: str, tmp_path: Path) -> list[dict[str, Any]]:
    """Rows of a templates file, as the HostFactory strategy loads them."""
    strategy = HostFactorySchedulerStrategy(template_defaults_service=make_defaults_service())
    strategy._logger = MagicMock()
    with (
        patch.object(
            FieldMappingRegistry,
            "get_or_none",
            side_effect=lambda t: AWSFieldMapping() if t == "aws" else None,
        ),
        patch.object(strategy, "_get_active_provider_type", return_value="aws"),
        patch.object(strategy, "_get_provider_name", return_value="aws-default"),
    ):
        return strategy.load_templates_from_path(str(ROOT / path))


def _aws_examples() -> list[dict[str, Any]]:
    from orb.providers.aws.infrastructure.handlers.asg.handler import ASGHandler
    from orb.providers.aws.infrastructure.handlers.ec2_fleet.example_templates import (
        build_ec2_fleet_example_templates,
    )
    from orb.providers.aws.infrastructure.handlers.microvm.example_templates import (
        build_microvm_example_templates,
    )
    from orb.providers.aws.infrastructure.handlers.run_instances.handler import (
        RunInstancesHandler,
    )
    from orb.providers.aws.infrastructure.handlers.spot_fleet.handler import SpotFleetHandler

    templates = [
        *build_ec2_fleet_example_templates(),
        *build_microvm_example_templates(),
        *SpotFleetHandler.get_example_templates(),
        *ASGHandler.get_example_templates(),
        *RunInstancesHandler.get_example_templates(),
    ]
    defaults = make_defaults_service()
    return [
        defaults.resolve_template_defaults(t.model_dump(mode="json", exclude_none=True))
        for t in templates
    ]


def _azure_examples() -> list[dict[str, Any]]:
    from orb.providers.azure.infrastructure.adapters.template_example_generator_adapter import (
        AzureTemplateExampleGeneratorAdapter,
    )

    rows = AzureTemplateExampleGeneratorAdapter().generate_example_templates("azure-1")
    return [{**dict(r), "provider_name": "azure-1"} for r in rows]


def _gcp_examples() -> list[dict[str, Any]]:
    from orb.providers.gcp.adapters.template_example_generator_adapter import (
        GCPTemplateExampleGeneratorAdapter,
    )

    # The provider's template defaults fill what an example leaves out, as they do at load.
    defaults = GCPTemplateExtensionConfig().to_template_defaults()
    rows = GCPTemplateExampleGeneratorAdapter().generate_example_templates("gcp-1")
    return [{**defaults, **row} for row in rows]  # type: ignore[arg-type]


def _id(row: dict[str, Any]) -> str:
    return str(row.get("template_id") or row.get("templateId"))


def _assert_loads_clean(manager: TemplateConfigurationManager, rows: list[dict[str, Any]]) -> None:
    rules = ProviderTemplateRules(manager._registry, manager.config_manager, MagicMock())
    for row in rows:
        assert rules.errors(row, allow_single_instance=False) == [], _id(row)
    loaded = manager._convert_template_dicts([dict(r) for r in rows])
    assert manager._rejections == {}
    assert [t.template_id for t in loaded] == [_id(r) for r in rows]


@pytest.mark.parametrize("path", TEMPLATE_FILES)
def test_shipped_file_loads_with_every_row(manager, tmp_path, path) -> None:
    rows = _read_file(path, tmp_path)
    assert rows
    _assert_loads_clean(manager, rows)


@pytest.mark.parametrize(
    "build", [_aws_examples, _azure_examples, _gcp_examples], ids=["aws", "azure", "gcp"]
)
def test_example_rows_load(manager, build) -> None:
    rows = build()
    assert rows
    _assert_loads_clean(manager, rows)


# Enforcement: a row that breaks its provider's rules is skipped with the reason.


def _good_aws() -> dict[str, Any]:
    return {**_aws_examples()[0], "template_id": "good-aws"}


def _bad_rows() -> list[dict[str, Any]]:
    aws = _aws_examples()[0]
    azure = _azure_examples()[0]
    gcp = _gcp_examples()[0]
    return [
        {**aws, "template_id": "bad-aws", "subnet_ids": ["bad"]},
        {**aws, "template_id": "bad-aws-camel", "subnetIds": ["bad"], "subnet_ids": []},
        {**azure, "template_id": "bad-azure", "location": "eastus", "region": "westus"},
        {**gcp, "template_id": "bad-gcp", "provider_name": "gcp-1", "max_machines": 0},
    ]


def _reason(manager: TemplateConfigurationManager, template_id: str) -> str:
    return manager._rejections[template_id].reason


def test_rows_breaking_a_provider_rule_are_skipped_with_their_reason(manager) -> None:
    loaded = manager._convert_template_dicts([_good_aws(), *_bad_rows()])
    assert [t.template_id for t in loaded] == ["good-aws"]
    assert set(manager._rejections) == {"bad-aws", "bad-aws-camel", "bad-azure", "bad-gcp"}
    assert "Invalid AWS subnet ID format: bad" in _reason(manager, "bad-aws")
    assert "Invalid AWS subnet ID format: bad" in _reason(manager, "bad-aws-camel")
    assert "conflicting" in _reason(manager, "bad-azure")
    assert "max_machines" in _reason(manager, "bad-gcp")


def test_a_row_naming_no_provider_is_not_judged_by_the_single_instance(manager) -> None:
    only_aws = SimpleNamespace(providers=INSTANCES[:1], get_active_providers=lambda: INSTANCES[:1])
    manager.config_manager.get_provider_config.return_value = only_aws
    row = {**_azure_examples()[0], "template_id": "unnamed"}
    for key in ("provider_name", "provider_type"):
        row.pop(key, None)
    rules = ProviderTemplateRules(manager._registry, manager.config_manager, MagicMock())
    assert rules.load_errors(row, {}) == []


def test_sync_load_skips_a_bad_row(manager) -> None:
    manager.scheduler_strategy.get_template_paths.return_value = ["templates.json"]
    manager.scheduler_strategy.load_templates_from_path.side_effect = lambda *_: [
        dict(r) for r in [_good_aws(), _bad_rows()[0]]
    ]
    assert [t.template_id for t in manager._load_templates_sync()] == ["good-aws"]


@pytest.mark.asyncio
async def test_provider_override_load_skips_a_bad_row_without_recording_it(manager) -> None:
    manager.scheduler_strategy.get_template_paths.return_value = ["templates.json"]
    manager.scheduler_strategy.load_templates_from_path.side_effect = lambda *_: [
        dict(r) for r in [_good_aws(), _bad_rows()[0]]
    ]
    manager._filter_templates_by_active_providers = lambda rows, _o: rows  # type: ignore[method-assign]
    loaded = await manager.load_templates(provider_override="aws-default")
    assert [t.template_id for t in loaded] == ["good-aws"]
    assert manager._rejections == {}


def test_load_and_request_paths_use_one_validation_error_class() -> None:
    from orb.domain.template import exceptions
    from orb.infrastructure.template import configuration_manager

    assert configuration_manager.TemplateValidationError is exceptions.TemplateValidationError


@pytest.mark.asyncio
async def test_show_reports_why_a_rejected_template_is_missing(manager) -> None:
    """``orb templates show <id>`` prints the rule that rejected the template."""
    from orb.application.dto.queries import GetTemplateQuery
    from orb.application.queries.template_query_handlers import GetTemplateHandler
    from orb.application.services.orchestration.get_template import GetTemplateOrchestrator
    from orb.cli.response_formatter import create_cli_formatter
    from orb.infrastructure.adapters.template_configuration_adapter import (
        TemplateConfigurationAdapter,
    )
    from orb.infrastructure.template.factories import TemplateDTOFactory
    from orb.interface.template_command_handlers import TemplateReadHandlers
    from tests.utilities.cli_handlers import make_handler

    manager.scheduler_strategy.get_template_paths.return_value = ["templates.json"]
    manager.scheduler_strategy.load_templates_from_path.side_effect = lambda *_: [
        dict(r) for r in [_good_aws(), _bad_rows()[0]]
    ]
    port = TemplateConfigurationAdapter(manager, MagicMock())
    query_handler = GetTemplateHandler(
        logger=MagicMock(),
        error_handler=MagicMock(),
        template_manager=port,
        template_defaults_service=make_defaults_service(),
        template_factory=manager.template_factory,
        template_dto_factory=TemplateDTOFactory(),
    )
    query_bus = MagicMock()

    async def dispatch(query: GetTemplateQuery) -> Any:
        return await query_handler.execute_query(query)

    query_bus.execute = dispatch
    handlers = make_handler(
        TemplateReadHandlers,
        get_orchestrator=GetTemplateOrchestrator(MagicMock(), query_bus, MagicMock()),
    )

    with patch.object(manager, "_batch_resolve_images", AsyncMock(side_effect=lambda d: d)):
        with pytest.raises(Exception) as raised:
            await handlers.get_template(MagicMock(template_id="bad-aws", provider_name=None))

    printed, exit_code = create_cli_formatter().format_error(raised.value, "json")
    assert exit_code == 1
    assert "template bad-aws is invalid" in printed
    assert "Invalid AWS subnet ID format: bad" in printed
