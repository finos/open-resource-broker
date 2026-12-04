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
from orb.providers.k8s.domain.template.k8s_template_aggregate import K8sTemplate
from orb.providers.oci.domain.template import OCITemplate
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


def _make_manager(registry, *extra_classes: tuple[str, type]) -> TemplateConfigurationManager:
    config_manager = MagicMock()
    config_manager.get_provider_config.return_value = SimpleNamespace(
        providers=INSTANCES, get_active_providers=lambda: INSTANCES
    )
    factory = TemplateFactory()
    factory.register_provider_template_class("aws", AWSTemplate)
    factory.register_provider_template_class("azure", AzureTemplate)
    factory.register_provider_template_class("gcp", GCPTemplate)
    for provider_type, template_class in extra_classes:
        factory.register_provider_template_class(provider_type, template_class)
    return TemplateConfigurationManager(
        config_manager=config_manager,
        scheduler_strategy=MagicMock(),
        logger=MagicMock(),
        storage_service=MagicMock(),
        template_factory=factory,
        registry=registry,
    )


@pytest.fixture
def manager(registry):
    """Rules-only: the k8s and OCI template classes are not registered."""
    return _make_manager(registry)


@pytest.fixture
def prod_manager(registry):
    """As in a deployment: the k8s and OCI template classes are registered too."""
    return _make_manager(registry, ("k8s", K8sTemplate), ("oci", OCITemplate))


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
    errors = rules.load_errors(row, {})
    assert not any("conflicting" in e for e in errors)
    assert all("which is not enabled" in e for e in errors)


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


# k8s and OCI rows are judged by their provider's rules as well.

K8S_FILE = "config/k8s_templates.json"
OCI_FILE = "src/orb/providers/oci/config/oci_templates.json"


def _read_file_as(path: str, provider_type: str, provider_name: str) -> list[dict[str, Any]]:
    """Rows of a templates file as the active scheduler loads them for ``provider_type``."""
    from orb.infrastructure.scheduler.default.default_strategy import DefaultSchedulerStrategy

    if provider_type == "k8s":
        strategy: Any = HostFactorySchedulerStrategy(
            template_defaults_service=make_defaults_service()
        )
    else:
        strategy = DefaultSchedulerStrategy(template_defaults_service=make_defaults_service())
    strategy._logger = MagicMock()
    with (
        patch.object(FieldMappingRegistry, "get_or_none", return_value=None),
        patch.object(strategy, "_get_active_provider_type", return_value=provider_type),
        patch.object(strategy, "_get_provider_name", return_value=provider_name),
    ):
        return strategy.load_templates_from_path(str(ROOT / path))


def _k8s_rows() -> list[dict[str, Any]]:
    return _read_file_as(K8S_FILE, "k8s", "k8s-default")


def _oci_rows() -> list[dict[str, Any]]:
    return _read_file_as(OCI_FILE, "oci", "oci-default")


def _k8s_examples() -> list[dict[str, Any]]:
    from orb.providers.k8s.adapters.template_example_generator_adapter import (
        KubernetesTemplateExampleGeneratorAdapter,
    )

    rows = KubernetesTemplateExampleGeneratorAdapter().generate_example_templates("k8s-default")
    return [r.model_dump(mode="json", exclude_none=True) for r in rows]


def _oci_examples() -> list[dict[str, Any]]:
    from orb.providers.oci.adapters.template_example_generator_adapter import (
        OCITemplateExampleGeneratorAdapter,
    )

    return [
        dict(r)
        for r in OCITemplateExampleGeneratorAdapter().generate_example_templates("oci-default")
    ]


@pytest.fixture
def validator_spy(registry):
    with patch.object(registry, "create_validator", wraps=registry.create_validator) as spy:
        yield spy


def _judged_by(spy: Any, provider_type: str) -> bool:
    return any(c.args and c.args[0] == provider_type for c in spy.call_args_list)


@pytest.mark.parametrize(
    ("read", "provider_type", "count"), [(_k8s_rows, "k8s", 5), (_oci_rows, "oci", 25)]
)
def test_shipped_k8s_and_oci_files_load_every_row_judged_by_their_provider(
    prod_manager, validator_spy, read, provider_type, count
) -> None:
    rows = read()
    assert len(rows) == count
    # Enforcement builds the provider's validator while loading; without it the rows load unjudged.
    loaded = prod_manager._convert_template_dicts([dict(r) for r in rows])
    assert _judged_by(validator_spy, provider_type)
    assert prod_manager._rejections == {}
    assert [t.template_id for t in loaded] == [_id(r) for r in rows]
    rules = ProviderTemplateRules(prod_manager._registry, prod_manager.config_manager, MagicMock())
    assert {rules.resolve_type(r, False) for r in rows} == {provider_type}
    assert all(rules.errors(r, allow_single_instance=False) == [] for r in rows)


def test_mapped_k8s_rows_carry_the_keys_the_validator_reads() -> None:
    for row in _k8s_rows():
        assert {"image_id", "machine_image", "max_instances", "max_machines", "max_number"} <= set(
            row
        )


@pytest.mark.parametrize(
    ("build", "provider_type"), [(_k8s_examples, "k8s"), (_oci_examples, "oci")]
)
def test_k8s_and_oci_example_rows_load(prod_manager, build, provider_type) -> None:
    rows = build()
    assert rows
    rules = ProviderTemplateRules(prod_manager._registry, prod_manager.config_manager, MagicMock())
    assert {rules.resolve_type(r, False) for r in rows} == {provider_type}
    _assert_loads_clean(prod_manager, rows)


def test_k8s_rows_breaking_a_rule_are_skipped_with_their_reason(prod_manager) -> None:
    first = _k8s_rows()[0]
    rows = [
        {**first, "template_id": "bad-namespace", "namespace": "Bad_NS"},
        {**first, "template_id": "bad-quantity", "resource_requests": {"cpu": "lots"}},
    ]
    assert prod_manager._convert_template_dicts(rows) == []
    assert "DNS-1123" in _reason(prod_manager, "bad-namespace")
    assert "invalid quantity" in _reason(prod_manager, "bad-quantity")


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"capacity_type": "spot"}, "capacity_type: Input should be 'ondemand' or 'preemptible'"),
        ({"ocpus": 0}, "ocpus: Input should be greater than 0"),
        ({"memory_gbs": 0}, "memory_gbs: Input should be greater than 0"),
        ({"boot_volume_gbs": 0}, "boot_volume_gbs: Input should be greater than 0"),
    ],
)
def test_oci_rows_breaking_a_rule_are_skipped_with_their_reason(manager, change, reason) -> None:
    """Rules-only: with the OCI class registered the model rejects these first."""
    row = {**_oci_rows()[0], "template_id": "bad-oci", **change}
    assert manager._convert_template_dicts([row]) == []
    assert reason in _reason(manager, "bad-oci")


def test_row_stamped_kubeswift_is_not_judged_by_the_k8s_validator(registry, validator_spy) -> None:
    """The stamp wins over the k8s API.  The factory knows kubeswift, so only the rules decide."""
    manager = _make_manager(
        registry, ("k8s", K8sTemplate), ("oci", OCITemplate), ("kubeswift", K8sTemplate)
    )
    row = {**_k8s_rows()[0], "template_id": "swift", "provider_type": "kubeswift"}
    row["namespace"] = "Bad_NS"
    assert [t.template_id for t in manager._convert_template_dicts([row])] == ["swift"]
    assert not _judged_by(validator_spy, "k8s")


@pytest.mark.parametrize("broken", ["missing", "raises"])
def test_missing_k8s_or_oci_validator_fails_open(prod_manager, manager, registry, broken) -> None:
    """k8s on the deployed shape, OCI rules-only (the OCI model would reject first otherwise)."""
    k8s = {**_k8s_rows()[0], "template_id": "bad-ns", "namespace": "Bad_NS"}
    oci = {**_oci_rows()[0], "template_id": "bad-cap", "capacity_type": "spot"}
    patched = (
        patch.object(registry, "create_validator", return_value=None)
        if broken == "missing"
        else patch.object(registry, "create_validator", side_effect=RuntimeError("boom"))
    )
    with patched:
        assert [t.template_id for t in prod_manager._convert_template_dicts([k8s])] == ["bad-ns"]
        assert [t.template_id for t in manager._convert_template_dicts([oci])] == ["bad-cap"]


# Every rule the release notes list as rejecting a template at load: one row breaking
# only that rule is skipped and the reason names the rule.

_SPOT = 1
_SINGLE_VM = 4
_CYCLECLOUD = 5
_CRG = (
    "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg"
    "/providers/Microsoft.Compute/capacityReservationGroups/crg"
)


def _rule_cases() -> list[Any]:
    """(base row, row changes, reason) for each documented rule."""
    aws = lambda: {**_aws_examples()[0], "image_id": "ami-0123456789abcdef0"}  # noqa: E731
    azure = lambda i=0: _azure_examples()[i]  # noqa: E731
    gcp = lambda i=0: _gcp_examples()[i]  # noqa: E731
    k8s = lambda: _k8s_rows()[0]  # noqa: E731
    return [
        # AWS
        (aws, {"image_id": "bogus", "imageId": "bogus"}, "Invalid AWS AMI ID format: bogus"),
        (aws, {"subnet_ids": ["bad"], "subnetIds": []}, "Invalid AWS subnet ID format: bad"),
        (
            aws,
            {"security_group_ids": ["bad"], "securityGroupIds": []},
            "Invalid AWS security group ID format: bad",
        ),
        (
            aws,
            {"provider_api": "SpotFleet", "fleet_type": "instant"},
            "is not compatible with AWS API 'SpotFleet'",
        ),
        (aws, {"percent_on_demand": 150}, "percent_on_demand must be between 0 and 100"),
        # Azure
        (azure, {"location": "eastus", "region": "westus"}, "conflicting 'location' and 'region'"),
        (azure, {"provider_data": {"a": 1}}, "do not accept provider_data"),
        (azure, {"allocation_strategy": "lowestPrice"}, "do not support allocation_strategy"),
        (
            azure,
            {"provider_api": "VMSSUniform", "orchestration_mode": "Flexible"},
            "requires orchestration_mode 'Uniform'",
        ),
        (
            lambda: azure(_SINGLE_VM),
            {"spot_percentage": 50},
            "spot_percentage is only supported for VMSS-based",
        ),
        (azure, {"spot_percentage": 50, "priority": "Low"}, "not compatible with Low priority"),
        (
            azure,
            {"spot_percentage": 50, "orchestration_mode": "Uniform"},
            "spot_percentage requires Flexible orchestration mode",
        ),
        (
            azure,
            {
                "vmss_allocation_strategy": "Prioritized",
                "vm_size_preferences": [{"name": "Standard_D2s_v5"}, {"name": "Standard_D2s_v5"}],
            },
            "vm_size_preferences must contain unique VM sizes",
        ),
        (azure, {"eviction_policy": "Delete"}, "eviction_policy is only valid for Spot or Low"),
        (azure, {"billing_profile_max_price": 1.0}, "billing_profile_max_price is only valid"),
        (azure, {"zone_balance": True}, "zone_balance requires at least one availability zone"),
        (azure, {"overprovision": True}, "overprovision is only valid for Uniform"),
        (
            lambda: azure(_SPOT),
            {"capacity_reservation_group_id": _CRG},
            "Capacity reservations cannot be used with Spot",
        ),
        (azure, {"image": None}, "An Azure image source is required"),
        (azure, {"ssh_key_name": None}, "SSH access is required for Azure Linux VMs"),
        (
            lambda: azure(_CYCLECLOUD),
            {"cluster_name": None},
            "cluster_name is required for CycleCloud",
        ),
        (azure, {"custom_data": "not base64!"}, "custom_data must be valid base64"),
        (
            azure,
            {"vm_sizes": ["Standard_D2s_v5", "Standard_D2s_v5"]},
            "vm_sizes must contain unique VM sizes",
        ),
        (azure, {"vm_sizes": ["Standard_D4s_v5"]}, "vm_sizes must not repeat the primary vm_size"),
        (
            azure,
            {"vm_size_preferences": [{"name": "Standard_D2s_v5"}]},
            "only valid with vmss_allocation_strategy='Prioritized'",
        ),
        # GCP
        (gcp, {"template_id": "Bad_ID"}, "template_id must match RFC1035"),
        (gcp, {"key_name": "k"}, "key_name is unsupported"),
        (
            gcp,
            {"mig_scope": "zonal"},
            "zonal MIG templates require exactly one zone",
        ),
        (
            gcp,
            {"zones": ["us-central1-a"]},
            "regional MIG templates should use at least two zones",
        ),
        (
            lambda: gcp(1),
            {"max_machines": 2},
            "SingleVM templates require max_machines == 1",
        ),
        (
            lambda: gcp(1),
            {"zones": []},
            "SingleVM templates require exactly one explicit zone",
        ),
        (
            gcp,
            {"source_image_family": None},
            "GCP templates require source_image or source_image_family + source_image_project",
        ),
        (
            gcp,
            {"machine_types": {"e2-standard-4": 1, "e2-standard-8": 1}},
            "one machine type with weight 1",
        ),
        (
            gcp,
            {"machine_types_ondemand": {"e2-standard-4": 1}},
            "do not support separate machine-type pools",
        ),
        # Kubernetes
        (k8s, {"max_machines": 0, "max_instances": 0, "max_number": 0}, "max_machines must be"),
        (k8s, {"provider_api": "DaemonSet"}, "provider_api"),
        (k8s, {"machine_image": "", "image_id": ""}, "machine_image"),
        (k8s, {"namespace": "Bad_NS"}, "DNS-1123"),
        (k8s, {"service_account": "Bad_SA"}, "service_account"),
        (k8s, {"resource_requests": {"cpu": "lots"}}, "invalid quantity"),
        (k8s, {"tolerations": ["bogus"]}, "toleration"),
        (k8s, {"provider_api": "Job", "restart_policy": "Always"}, "restart_policy"),
        (k8s, {"provider_api": "Deployment", "restart_policy": "Never"}, "restart_policy"),
        (k8s, {"provider_api": "StatefulSet", "restart_policy": "OnFailure"}, "restart_policy"),
    ]


@pytest.mark.parametrize(
    ("base", "change", "reason"), _rule_cases(), ids=lambda v: v if isinstance(v, str) else ""
)
def test_each_listed_rule_skips_a_row_with_its_reason(prod_manager, base, change, reason) -> None:
    row = {**base(), "template_id": "bad-row", **change}
    assert prod_manager._convert_template_dicts([row]) == []
    assert reason in _reason(prod_manager, row["template_id"])
