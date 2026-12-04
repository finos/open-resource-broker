"""The plugin authoring guide's worked example imports, runs and registers as written."""

from __future__ import annotations

import ast
import re
import sys
import types
from pathlib import Path
from typing import Any

import pytest

from orb.bootstrap.provider_completeness import assert_provider_registrations_complete
from orb.providers.k8s.infrastructure.handlers.base_handler import K8sHandlerBase
from orb.providers.k8s.infrastructure.instrumentation.metrics import API_OPERATIONS
from tests.providers.k8s.extension.isolation import bootstrapped_with_entry_point_only

GUIDE = Path(__file__).resolve().parents[4] / "docs/root/providers/k8s/plugin-authoring.md"
PACKAGE = "orb_mpi_job"


def _block_under(heading: str) -> str:
    text = GUIDE.read_text(encoding="utf-8")
    match = re.search(
        rf"^### `{re.escape(heading)}`\n+```python\n(.*?)\n```", text, re.MULTILINE | re.DOTALL
    )
    assert match, f"the guide has no python block under the heading `{heading}`"
    return match.group(1)


@pytest.fixture(scope="module")
def sources() -> dict[str, str]:
    return {name: _block_under(f"{name}.py") for name in ("handler", "strategy", "registration")}


@pytest.fixture
def example(sources: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    package = types.ModuleType(PACKAGE)
    package.__path__ = []  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, PACKAGE, package)
    modules: dict[str, Any] = {}
    for name, source in sources.items():
        module = types.ModuleType(f"{PACKAGE}.{name}")
        monkeypatch.setitem(sys.modules, module.__name__, module)
        exec(
            compile(source, f"<guide {name}.py>", "exec"), module.__dict__
        )  # every import resolves
        setattr(package, name, module)
        modules[name] = module
    return modules


def test_the_handler_builds_on_the_handler_base(example: dict[str, Any]) -> None:
    assert issubclass(example["handler"].KubernetesMPIJobHandler, K8sHandlerBase)


def test_every_operation_label_is_a_known_api_operation(sources: dict[str, str]) -> None:
    labels = re.findall(r'(?:operation_name=|_timed_api_call\()"([^"]+)"', sources["handler"])
    assert labels
    assert set(labels) <= API_OPERATIONS


def test_no_blocking_retry_call_runs_on_the_event_loop(sources: dict[str, str]) -> None:
    tree = ast.parse(sources["handler"])
    offloaded: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "asyncio.to_thread":
            offloaded.update(id(arg) for arg in node.args)
    for function in (n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef)):
        for node in ast.walk(function):
            if isinstance(node, ast.Attribute) and node.attr == "with_retry":
                assert id(node) in offloaded, f"line {node.lineno}: with_retry blocks the loop"


def test_the_plugin_registers_through_the_entry_point_alone(example: dict[str, Any]) -> None:
    plugin = example["registration"].MpiJobPlugin
    with bootstrapped_with_entry_point_only("mpijob", plugin.register_plugin) as booted:
        assert "mpijob" in booted.registry.get_registered_types()
        assert_provider_registrations_complete()
        strategy_class = example["strategy"].MpiJobStrategy
        assert "KubernetesMPIJob" in strategy_class.get_supported_apis()
        assert booted.registry.list_all_provider_apis().count("KubernetesMPIJob") == 1
        template_class = example["handler"].MpiJobTemplate
        assert booted.template_factory.get_registered_template_classes()["mpijob"] is (
            template_class
        )


def test_the_handler_offers_an_example_template(example: dict[str, Any]) -> None:
    templates = example["handler"].KubernetesMPIJobHandler.get_example_templates()
    assert [type(t) for t in templates] == [example["handler"].MpiJobTemplate]
    assert templates[0].provider_api == "KubernetesMPIJob"
