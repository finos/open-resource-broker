"""Request and template travel on typed Operation fields, never as parameter entries."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from orb.domain.base.operations import Operation, OperationType

_SRC = Path(__file__).resolve().parents[3] / "src" / "orb"
_KEYS = {"request", "template"}
_CONSTRUCTORS = {"Operation", "ProviderOperation"}
_ACCESSORS = {"get", "pop", "setdefault"}


def _const_key(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and node.value in _KEYS:
        return str(node.value)
    return None


def _builds_operation(func: ast.AST) -> bool:
    return any(
        isinstance(n, ast.Call)
        and getattr(n.func, "id", getattr(n.func, "attr", None)) in _CONSTRUCTORS
        for n in ast.walk(func)
    )


def _parameters_requested(node: ast.AST) -> bool:
    """True for a subscript or accessor call that reads an operation's parameters."""
    text = ast.unparse(node)
    return "parameters" in text or "params" in text


def _violations(tree: ast.Module) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for func in ast.walk(tree):
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        builds = _builds_operation(func)
        for node in ast.walk(func):
            if isinstance(node, ast.Subscript) and _const_key(node.slice):
                if _parameters_requested(node.value):
                    found.append((node.lineno, ast.unparse(node)))
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in _ACCESSORS
                and node.args
                and _const_key(node.args[0])
                and builds
            ):
                found.append((node.lineno, ast.unparse(node)))
            elif isinstance(node, ast.Dict) and builds:
                for key in node.keys:
                    if key is not None and _const_key(key):
                        found.append((node.lineno, f"dict key {ast.unparse(key)}"))
    return found


@pytest.mark.unit
@pytest.mark.architecture
def test_request_and_template_are_not_parameter_entries() -> None:
    """No producer or reader in src passes request or template through parameters."""
    offenders: list[str] = []
    for path in sorted(_SRC.rglob("*.py")):
        if "k8s_legacy" in path.parts:
            continue
        for lineno, text in _violations(ast.parse(path.read_text(encoding="utf-8"))):
            offenders.append(f"{path.relative_to(_SRC)}:{lineno}: {text}")
    assert not offenders, "\n".join(offenders)


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    "source",
    [
        'def f(parameters):\n    return Operation(parameters={**parameters, "request": 1})',
        'def f(op):\n    Operation(parameters={})\n    return op.parameters["request"]',
        'def f(op):\n    ProviderOperation(parameters={})\n    return op.parameters.get("template")',
    ],
)
def test_scanner_detects_each_form(source: str) -> None:
    assert _violations(ast.parse(source))


@pytest.mark.unit
class TestOperationEnvelope:
    def test_typed_fields_default_to_none(self) -> None:
        operation = Operation(operation_type=OperationType.HEALTH_CHECK, parameters={})
        assert operation.request is None
        assert operation.template is None

    def test_typed_fields_are_accepted(self) -> None:
        marker = object()
        operation = Operation(
            operation_type=OperationType.CREATE_INSTANCES,
            parameters={},
            request=marker,  # type: ignore[arg-type]
            template=marker,  # type: ignore[arg-type]
        )
        assert operation.request is marker
        assert operation.template is marker

    def test_request_entry_in_parameters_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="Operation.request"):
            Operation(operation_type=OperationType.HEALTH_CHECK, parameters={"request": 1})

    def test_non_dict_template_entry_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="Operation.template"):
            Operation(operation_type=OperationType.HEALTH_CHECK, parameters={"template": object()})

    def test_dict_template_entry_stays_allowed(self) -> None:
        operation = Operation(
            operation_type=OperationType.CREATE_INSTANCES, parameters={"template": {"id": "t"}}
        )
        assert operation.parameters["template"] == {"id": "t"}
