"""Providers read per-operation data through typed ``Operation`` fields.

An AST scan over ``src/orb/providers`` counts every read of an Operation's dict
view: a ``.parameters`` attribute, a constant-string ``getattr``/``hasattr``/
``attrgetter`` for ``parameters`` or ``typed_values``, and ``.typed_values()``
calls. The count must equal the ceiling in ``violation_counts.json``, so it can
only shrink. Not caught: ``__dict__``, ``asdict`` and ``getattr`` with a computed
name.

The one remaining read is the GCP boundary in
``gcp/services/operation_parameters.py``, which validates the typed values into
``GCPMutationParameters``.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[3] / "src" / "orb" / "providers"
_CEILINGS = Path(__file__).parent / "violation_counts.json"
_KEY = "providers_operation_dict_reads"
_NAMES = {"parameters", "typed_values"}
_ACCESSORS = {"getattr", "hasattr", "attrgetter"}


def _reads(tree: ast.Module) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "parameters":
            found.append((node.lineno, ".parameters"))
        elif isinstance(node, ast.Call):
            func = node.func
            name = getattr(func, "id", getattr(func, "attr", None))
            if name == "typed_values" and isinstance(func, ast.Attribute):
                found.append((node.lineno, ".typed_values()"))
            elif name in _ACCESSORS:
                consts = [a.value for a in node.args if isinstance(a, ast.Constant)]
                if _NAMES & set(consts):
                    found.append((node.lineno, f"{name}(.., constant)"))
    return found


@pytest.mark.unit
@pytest.mark.architecture
def test_provider_operation_dict_reads_match_the_ceiling() -> None:
    hits = [
        f"{path.relative_to(_ROOT).as_posix()}:{line} {kind}"
        for path in sorted(_ROOT.rglob("*.py"))
        for line, kind in _reads(ast.parse(path.read_text(encoding="utf-8")))
    ]
    ceiling = json.loads(_CEILINGS.read_text(encoding="utf-8"))[_KEY]
    assert len(hits) == ceiling, f"expected {ceiling} read(s), found {len(hits)}: {hits}"


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    "source",
    [
        "def f(o):\n    return o.parameters",
        "def f(o):\n    p = o.parameters\n",
        "def f(o):\n    return getattr(o, 'parameters')",
        "def f(o):\n    return hasattr(o, 'typed_values')",
        "from operator import attrgetter\nattrgetter('parameters')",
        "def f(o):\n    return o.typed_values()",
    ],
)
def test_scanner_detects_each_form(source: str) -> None:
    assert _reads(ast.parse(source))


@pytest.mark.unit
@pytest.mark.architecture
def test_scanner_ignores_parameter_keys_and_other_names() -> None:
    assert not _reads(ast.parse("def f(o):\n    return o.parameter_keys(), getattr(o, 'count')"))
