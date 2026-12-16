"""What the release PR job installs, and what the guide tells maintainers about it."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[3]


def _group_names(groups: dict, name: str, seen: set[str] | None = None) -> list[str]:
    seen = seen or set()
    out: list[str] = []
    for item in groups[name]:
        if isinstance(item, dict):
            inc = item["include-group"]
            if inc not in seen:
                seen.add(inc)
                out += _group_names(groups, inc, seen)
        else:
            out.append(re.split(r"[<>=!~ ;\[]", item, maxsplit=1)[0].lower())
    return out


@pytest.mark.unit
def test_release_pr_installs_only_the_test_group_and_it_carries_psr() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/release-pr.yml").read_text())
    runs = [s.get("run", "") for s in workflow["jobs"]["release-pr"]["steps"]]
    assert any("uv sync --frozen --no-default-groups --group test" in r for r in runs)
    groups = tomllib.loads((ROOT / "pyproject.toml").read_text())["dependency-groups"]
    test = _group_names(groups, "test")
    assert "python-semantic-release" in test
    assert not any(n.startswith("mkdocs") for n in test)
    assert any(n.startswith("mkdocs") for n in _group_names(groups, "docs"))


@pytest.mark.unit
def test_release_guide_states_the_group_split() -> None:
    text = (ROOT / "docs/root/developer_guide/releases.md").read_text()
    assert "--no-default-groups --group test" in text
    assert "`docs` group" in text
