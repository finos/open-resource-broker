"""Subclasses of K8sProviderStrategy must not re-declare get_supported_apis.

The base class calls self.get_supported_apis(); an override that only repeats the
base body adds a subclass-dispatch path with no behaviour change.
"""

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[3] / "src" / "orb"
BASE = "K8sProviderStrategy"
METHOD = "get_supported_apis"


def _classes() -> list[tuple[Path, ast.ClassDef]]:
    found = []
    for path in SRC.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found.extend((path, n) for n in ast.walk(tree) if isinstance(n, ast.ClassDef))
    return found


def _base_names(node: ast.ClassDef) -> set[str]:
    names = set()
    for b in node.bases:
        if isinstance(b, ast.Name):
            names.add(b.id)
        elif isinstance(b, ast.Attribute):
            names.add(b.attr)
    return names


def test_k8s_strategy_subclasses_do_not_override_get_supported_apis():
    classes = _classes()
    family = {BASE}
    changed = True
    while changed:
        changed = False
        for _, node in classes:
            if node.name not in family and _base_names(node) & family:
                family.add(node.name)
                changed = True
    offenders = [
        f"{path.relative_to(SRC)}:{node.name}"
        for path, node in classes
        if node.name in family - {BASE}
        and any(isinstance(s, ast.FunctionDef) and s.name == METHOD for s in node.body)
    ]
    assert not offenders, f"remove the redundant {METHOD} override: {offenders}"
