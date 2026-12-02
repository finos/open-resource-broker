"""A k8s template dict the typed model rejects is reported by its real cause."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from orb.providers.k8s.configuration.config import K8sProviderConfig
from orb.providers.k8s.domain.template.k8s_template_aggregate import K8sTemplate, K8sToleration
from orb.providers.k8s.validation.template_validator import K8sTemplateValidator

BASE: dict[str, Any] = {"template_id": "t", "image_id": "nginx", "provider_api": "Pod"}


def _errors(**change: Any) -> list[str]:
    return K8sTemplateValidator().validate({**BASE, **change}).errors


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"restart_policy": "Sometimes"}, "restart_policy"),
        ({"tolerations": "x"}, "tolerations"),
        ({"tolerations": [{"key": "k", "operator": "Bogus"}]}, "tolerations.operator"),
    ],
)
def test_coercion_failure_names_the_field_and_no_false_errors(change, field) -> None:
    errors = _errors(**change)
    assert any(e.startswith(f"{field}:") for e in errors), errors
    assert not any("template_id is required" in e or "machine_image" in e for e in errors)


def test_max_machines_error_is_kept_next_to_a_coercion_error() -> None:
    errors = _errors(restart_policy="Sometimes", max_instances=0)
    assert any("max_machines must be a positive integer" in e for e in errors)
    assert any(e.startswith("restart_policy:") for e in errors)


def test_typed_template_with_a_missing_image_still_reports_it() -> None:
    template = K8sTemplate.model_construct(template_id="t", machine_image=None)
    errors = K8sTemplateValidator().validate(template).errors
    assert any("machine_image" in e for e in errors)


def test_valid_dict_has_no_errors() -> None:
    assert _errors(restart_policy="Never") == []


# Toleration operator.


def test_operator_is_exists_equal_or_unset() -> None:
    for operator in ("Exists", "Equal", None):
        assert K8sToleration(operator=operator).operator == operator
    with pytest.raises(ValueError):
        K8sToleration(operator="Bogus")  # type: ignore[arg-type]


def test_bogus_operator_fails_the_template_model_and_the_validator() -> None:
    row = {**BASE, "tolerations": [{"key": "k", "operator": "Bogus"}]}
    with pytest.raises(ValueError):
        K8sTemplate.model_validate({"template_id": "t", "image_id": "nginx", **row})
    assert K8sTemplateValidator().validate(row).errors


def test_default_tolerations_operator_is_checked_and_entries_are_kept() -> None:
    kept = [
        {"key": "a", "operator": "Exists"},
        {"key": "b", "operator": "Equal", "value": "v", "tolerationSeconds": 30},
        {"key": "c", "operator": "Exists", "toleration_seconds": 10},
        {"key": "d"},
    ]
    assert K8sProviderConfig(default_tolerations=kept).default_tolerations == kept
    with pytest.raises(ValueError, match="operator"):
        K8sProviderConfig(default_tolerations=[{"key": "a", "operator": "Bogus"}])


# Load and validate paths.


def _manager(registry: Any) -> Any:
    from tests.unit.infrastructure.template.test_shipped_templates_pass_provider_rules import (
        _make_manager,
    )

    return _make_manager(registry, ("k8s", K8sTemplate))


@pytest.fixture
def registry():
    from tests.providers.contract.fresh_registry import freshly_registered_providers

    with freshly_registered_providers() as populated:
        yield populated


def test_load_skips_a_template_and_names_the_rule(registry) -> None:
    manager = _manager(registry)
    row = {**BASE, "provider_type": "k8s", "tolerations": [{"key": "k", "operator": "Bogus"}]}
    assert manager._convert_template_dicts([row]) == []
    assert "tolerations.operator" in manager._rejections["t"].reason


def test_load_accepts_exists_equal_and_no_operator(registry) -> None:
    manager = _manager(registry)
    rows = [
        {
            **BASE,
            "template_id": f"t{i}",
            "provider_type": "k8s",
            "tolerations": [{"key": "k", **({"operator": op} if op else {})}],
        }
        for i, op in enumerate(["Exists", "Equal", None])
    ]
    assert len(manager._convert_template_dicts(rows)) == 3


def test_adapter_reports_the_coercion_error_only() -> None:
    from orb.infrastructure.adapters.template_configuration_adapter import (
        TemplateConfigurationAdapter,
    )

    tm = MagicMock()
    tm._registry.create_validator = lambda pt, config=None: (
        K8sTemplateValidator() if pt == "k8s" else None
    )
    adapter = TemplateConfigurationAdapter(template_manager=tm, logger=MagicMock())
    errors = adapter.validate_template_config(
        {**BASE, "provider_type": "k8s", "restart_policy": "Sometimes"}
    )
    assert any(e.startswith("restart_policy:") for e in errors)
    assert not any("template_id is required" in e or "machine_image" in e for e in errors)


@pytest.mark.asyncio
async def test_validate_command_shows_the_coercion_error(tmp_path) -> None:
    """``orb templates validate --file`` through the handler, orchestrator and query handler."""
    from orb.application.queries.template_query_handlers import ValidateTemplateHandler
    from orb.application.services.orchestration.validate_template import (
        ValidateTemplateOrchestrator,
    )
    from orb.infrastructure.adapters.template_configuration_adapter import (
        TemplateConfigurationAdapter,
    )
    from orb.interface.template_command_handlers import TemplateReadHandlers
    from tests.utilities.cli_handlers import make_handler

    tm = MagicMock()
    tm._registry.create_validator = lambda pt, config=None: (
        K8sTemplateValidator() if pt == "k8s" else None
    )
    adapter = TemplateConfigurationAdapter(template_manager=tm, logger=MagicMock())
    query_handler = ValidateTemplateHandler(
        logger=MagicMock(), template_manager=adapter, error_handler=MagicMock()
    )
    query_bus = MagicMock()

    async def run(query: Any) -> Any:
        return await query_handler.execute_query(query)

    query_bus.execute = run
    orchestrator = ValidateTemplateOrchestrator(MagicMock(), query_bus, MagicMock())
    formatter = MagicMock()
    handlers = make_handler(
        TemplateReadHandlers, validate_orchestrator=orchestrator, formatter=formatter
    )
    path = tmp_path / "t.json"
    path.write_text(json.dumps({**BASE, "provider_type": "k8s", "restart_policy": "Sometimes"}))

    await handlers.validate_template(
        SimpleNamespace(file=str(path), all=False, template_id=None, flag_template_id=None)
    )
    shown = formatter.format_template_mutation.call_args.args[0]
    assert shown["valid"] is False
    text = json.dumps(shown["validation_errors"])
    assert "restart_policy:" in text
    assert "template_id is required" not in text
    assert "machine_image" not in text
