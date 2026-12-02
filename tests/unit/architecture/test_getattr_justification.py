"""Architecture test: getattr() calls in a provider must be justified.

Provider SDKs (AWS boto3, the Azure SDK, the Google Cloud SDK, the
Kubernetes client, ...) expose heterogeneous, loosely-typed objects, which
makes ``getattr()`` an easy way to silently paper over a missing or renamed
attribute. ``dev-tools/quality/quality_check.py`` defines a
``GetattrJustificationChecker`` that requires a nearby ``# getattr: <reason>``
(or function-level ``# getattr throughout ...``) comment for every call
under a discovered provider package, plus a ``discover_provider_names()``
helper that finds every provider under ``src/orb/providers/`` without a
hard-coded list.

Azure and Google Cloud already carry a justification comment on every call,
so their ceiling is zero. AWS and Kubernetes carry a pre-existing backlog of
unjustified calls that is tracked separately; this test ratchets that
backlog down using the same ``violation_counts.json`` ceiling mechanism as
``test_violation_ratchet.py`` so the count can only shrink, never grow.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

import pytest

from tests.unit.architecture.conftest import SRC_ORB, collect_python_files

_DEV_TOOLS_QUALITY_PATH = str(Path(__file__).parents[3] / "dev-tools" / "quality")
if _DEV_TOOLS_QUALITY_PATH not in sys.path:
    sys.path.insert(0, _DEV_TOOLS_QUALITY_PATH)

from quality_check import (  # type: ignore[import]  # noqa: E402
    GetattrJustificationChecker,
    discover_provider_names,
)

_CEILINGS_FILE = Path(__file__).parent / "violation_counts.json"
_PROVIDER_NAMES = discover_provider_names()

_checker = GetattrJustificationChecker()


def _load_ceiling(provider: str) -> int:
    """Return the stored ceiling for *provider*, defaulting to zero.

    A provider with no entry in violation_counts.json has never had a
    recorded backlog, so any unjustified getattr() call in it is a new
    violation rather than a ratcheted-down pre-existing one.
    """
    ceilings = json.loads(_CEILINGS_FILE.read_text(encoding="utf-8"))
    return ceilings.get(f"getattr_justification_{provider}", 0)


def _count_violations(provider: str) -> int:
    provider_dir = SRC_ORB / "providers" / provider
    count = 0
    for file_path in collect_python_files(provider_dir):
        count += len(_checker.check_file(str(file_path)))
    return count


@pytest.mark.parametrize("provider", _PROVIDER_NAMES)
@pytest.mark.unit
@pytest.mark.architecture
def test_getattr_violations_have_not_increased(provider: str) -> None:
    """Unjustified getattr() calls in *provider* must not exceed the ceiling."""
    ceiling = _load_ceiling(provider)
    current = _count_violations(provider)
    assert current <= ceiling, (
        f"getattr() justification ratchet breached for '{provider}': "
        f"current={current} > ceiling={ceiling}. Add a '# getattr: <reason>' "
        "justification comment to the new call(s), or lower the ceiling in "
        "violation_counts.json if this is an intentional backlog reduction."
    )


# The Kubernetes provider's justifications are held to a stricter rule than the
# comment merely existing: each one must state a reason and name the attribute
# it covers, so a lazy umbrella comment cannot satisfy the ceiling.
_UMBRELLA_PATTERN = re.compile(r"#\s*getattr\b[^:\n]*\bthroughout\b", re.IGNORECASE)
_COMMENT_PATTERN = re.compile(r"#\s*getattr\b:?(.*)", re.IGNORECASE)


def _justification_texts(lines: list[str], start: int, end: int) -> list[str]:
    """Return the ``# getattr`` comments (with continuation lines) in ``lines[start:end]``."""
    texts: list[str] = []
    index = start
    while index < end:
        match = _COMMENT_PATTERN.search(lines[index])
        index += 1
        if not match:
            continue
        parts = [match.group(1).strip()]
        while index < len(lines) and lines[index].lstrip().startswith("#"):
            if _COMMENT_PATTERN.search(lines[index]):
                break
            parts.append(lines[index].lstrip("# ").strip())
            index += 1
        texts.append(" ".join(parts))
    return texts


def _local_start(lines: list[str], call_line: int) -> int:
    """Index of the first line of the comment block directly above ``call_line`` (1-based)."""
    start = call_line - 1
    while start > 0 and lines[start - 1].lstrip().startswith("#"):
        start -= 1
    return start


def _weak_justifications(file_path: Path) -> list[str]:
    """Problems with the justified ``getattr`` calls of one file.

    A comment on the call line or in the comment block directly above it covers
    that call.  A comment further up the same function covers a call only when it
    names the attribute, so one vague line cannot excuse every call below it.
    """
    source = file_path.read_text(encoding="utf-8")
    lines = source.splitlines()
    tree = ast.parse(source)
    unjustified = {v.line_num for v in _checker.check_file(str(file_path))}
    problems = [
        f"{file_path.name}:{number}: umbrella comment"
        for number, line in enumerate(lines, start=1)
        if _UMBRELLA_PATTERN.search(line)
    ]
    scopes: dict[int, int] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for number in range(node.lineno, (node.end_lineno or node.lineno) + 1):
                scopes[number] = node.lineno
    for node in ast.walk(tree):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "getattr"
        ):
            continue
        if node.lineno in unjustified or len(node.args) < 2:
            continue
        where = f"{file_path.name}:{node.lineno}"
        local = _justification_texts(lines, _local_start(lines, node.lineno), node.lineno)
        texts = local or _justification_texts(lines, scopes.get(node.lineno, 1) - 1, node.lineno)
        if not texts or any(len(text) < 8 for text in texts):
            problems.append(f"{where}: missing or empty reason")
            continue
        joined = " ".join(texts)
        if not local:
            names = {
                n.args[1].value
                for n in ast.walk(node)
                if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Name)
                and n.func.id == "getattr"
                and len(n.args) > 1
                and isinstance(n.args[1], ast.Constant)
            }
            for name in sorted(names):
                if not re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", joined):
                    problems.append(f"{where}: the justification does not name '{name}'")
        if not isinstance(node.args[1], ast.Constant) and "is data" not in joined:
            problems.append(f"{where}: a computed attribute name needs 'is data' and why")
    return problems


@pytest.mark.unit
@pytest.mark.architecture
def test_k8s_getattr_justifications_state_a_reason_and_name_the_attribute() -> None:
    problems: list[str] = []
    for file_path in collect_python_files(SRC_ORB / "providers" / "k8s"):
        problems.extend(_weak_justifications(file_path))
    assert problems == []


_WEAK_SOURCE = """\
def umbrella(a):
    # getattr throughout this function: SDK object
    x = getattr(a, "alpha", None)
    return x


def empty(a):
    y = getattr(a, "beta", None)  # getattr:
    return y


def unnamed(a):
    # getattr: V1Thing fields are Optional
    z = getattr(a, "gamma", None)
    w = getattr(a, "delta", None)
    return z, w


def computed(a, name):
    return getattr(a, name, None)  # getattr: the field comes from a list


def fine(a, name):
    q = getattr(a, "epsilon", None)  # getattr: V1Thing.epsilon is None until set
    return q, getattr(a, name, None)  # getattr: name is data: forwarded to the wrapped object
"""


@pytest.mark.unit
@pytest.mark.architecture
def test_weak_justifications_are_rejected(tmp_path: Path) -> None:
    source = tmp_path / "weak.py"
    source.write_text(_WEAK_SOURCE, encoding="utf-8")
    problems = _weak_justifications(source)
    assert any("weak.py:2: umbrella comment" in p for p in problems)
    assert any("weak.py:8: missing or empty reason" in p for p in problems)
    assert any("weak.py:15: the justification does not name 'delta'" in p for p in problems)
    assert any("weak.py:20: a computed attribute name needs 'is data'" in p for p in problems)
    assert not any(p.startswith(f"weak.py:{line}:") for line in (3, 14, 24, 25) for p in problems)
