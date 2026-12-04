"""Architecture test: the domain layer names no AWS launch-template concept.

A launch template is an AWS EC2 construct. Domain classes, functions,
arguments and attributes use provider-neutral wording ("template reference").
String constants (AWS error codes, stored and wire data keys) are not scanned.
"""

from __future__ import annotations

import ast

from tests.unit.architecture.conftest import SRC_ORB, collect_python_files

_PROVIDER_TERM = "launchtemplate"


def _normalise(identifier: str) -> str:
    return identifier.replace("_", "").lower()


def find_provider_identifiers(source: str) -> list[tuple[int, str]]:
    """Return (line, name) for identifiers that contain the provider term."""
    found: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(source)):
        names: list[str] = []
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            names.append(node.name)
        elif isinstance(node, ast.arg):
            names.append(node.arg)
        elif isinstance(node, ast.Name):
            names.append(node.id)
        elif isinstance(node, ast.Attribute):
            names.append(node.attr)
        elif isinstance(node, ast.alias):
            names.append(node.name.split(".")[-1])
        found.extend(
            (getattr(node, "lineno", 0), name)
            for name in names
            if _PROVIDER_TERM in _normalise(name)
        )
    return found


def test_scanner_flags_provider_names_and_passes_neutral_names() -> None:
    assert find_provider_identifiers("class LaunchTemplateInfo: ...")
    assert find_provider_identifiers("def validate_launch_template(self): ...")
    assert not find_provider_identifiers("class TemplateReferenceInfo: ...")
    assert not find_provider_identifiers('KEY = "launch_template_id"')


def test_domain_has_no_launch_template_identifiers() -> None:
    offenders = [
        f"{path.relative_to(SRC_ORB)}:{line}: {name}"
        for path in collect_python_files(SRC_ORB / "domain")
        for line, name in find_provider_identifiers(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, "Provider-specific names in domain:\n" + "\n".join(offenders)
