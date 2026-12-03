"""Per-operation data is read and produced through typed Operation fields.

Only the free-form ``parameters`` dict remains for CLI, SDK and opaque uses. The
allowlist below may only decrease.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[3] / "src" / "orb"
_OPERATION_MODULES = ("orb.domain.base.operations", "orb.providers.base.strategy")
_OPERATION_NAMES = {"Operation", "ProviderOperation"}
_SKIPPED = {"domain/base/operations.py", "domain/base/operation_fields.py"}

# Files allowed to touch ``parameters`` directly, with the exact number of uses.
# This may only decrease. Each entry is an opaque or free-form use.
_ALLOWED = {
    # free-form JSON from the command line
    "cli/factories/provider_command_factory.py": 1,
    "interface/system_command_handlers.py": 1,
    # the sweep operation's own strict key schema
    "providers/aws/services/launch_template_sweep_service.py": 1,
    # whole-dict debug log
    "providers/azure/strategy/azure_provider_strategy.py": 1,
    # cache key over the whole dict
    "providers/base/strategy/load_balancing/strategy.py": 1,
}


def _operation_aliases(tree: ast.Module) -> set[str] | None:
    """Local names bound to Operation, or None when the module does not import it."""
    aliases = {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and (node.level > 0 or (node.module or "").startswith(_OPERATION_MODULES))
        for alias in node.names
        if alias.name in _OPERATION_NAMES
    }
    return aliases or None


def _call_name(call: ast.Call) -> str | None:
    return getattr(call.func, "id", getattr(call.func, "attr", None))


def _violations(tree: ast.Module, rel: str) -> list[tuple[int, str]]:
    aliases = _operation_aliases(tree)
    if aliases is None:
        return []
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            if node.attr == "parameters":
                found.append((node.lineno, "parameters"))
            elif node.attr == "raw_template" and not rel.startswith("providers/oci/"):
                found.append((node.lineno, "raw_template outside OCI"))
        elif isinstance(node, ast.Call):
            name = _call_name(node)
            if name == "getattr" and len(node.args) > 1:
                key = node.args[1]
                if isinstance(key, ast.Constant) and key.value == "parameters":
                    found.append((node.lineno, 'getattr(.., "parameters")'))
            is_op = name in aliases or name == "replace"
            if is_op and any(kw.arg == "parameters" for kw in node.keywords):
                found.append((node.lineno, "parameters= keyword"))
    return found


def _counts() -> dict[str, list[tuple[int, str]]]:
    counts: dict[str, list[tuple[int, str]]] = {}
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        if rel in _SKIPPED:
            continue
        hits = _violations(ast.parse(path.read_text(encoding="utf-8")), rel)
        if hits:
            counts[rel] = hits
    return counts


@pytest.mark.unit
@pytest.mark.architecture
def test_parameters_are_only_used_where_allowlisted() -> None:
    """Each file uses ``parameters`` exactly as often as the allowlist says."""
    counts = _counts()
    offenders = [
        f"{rel}: {len(hits)} use(s), allowed {_ALLOWED.get(rel, 0)}: {hits}"
        for rel, hits in counts.items()
        if len(hits) != _ALLOWED.get(rel, 0)
    ]
    stale = [f"{rel}: allowlisted but unused" for rel in _ALLOWED if rel not in counts]
    assert not offenders + stale, "\n".join(offenders + stale)


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    "source",
    [
        "from orb.domain.base.operations import Operation\nx = Operation(parameters={})",
        "from orb.providers.base.strategy import ProviderOperation\ndef f(o):\n    return o.parameters.get('a')",
        "from orb.domain.base.operations import Operation as Op\nOp(parameters={})",
        "from orb.domain.base.operations import Operation\nimport dataclasses\n"
        "dataclasses.replace(o, parameters={})",
        "from orb.domain.base.operations import Operation\nv = getattr(o, 'parameters')",
        "from orb.domain.base.operations import Operation\nclass A:\n    parameters = 1\n"
        "def f(o):\n    o.parameters = {}",
        "from orb.domain.base.operations import Operation\ndef f(o):\n    return o.raw_template",
    ],
)
def test_scanner_detects_each_form(source: str) -> None:
    assert _violations(ast.parse(source), "providers/aws/x.py")


@pytest.mark.unit
@pytest.mark.architecture
def test_scanner_ignores_files_without_operation_and_oci_raw_template() -> None:
    assert not _violations(ast.parse("def f(sig):\n    return sig.parameters"), "x.py")
    oci = "from orb.domain.base.operations import Operation\ndef f(o):\n    return o.raw_template"
    assert not _violations(ast.parse(oci), "providers/oci/handlers/x.py")
