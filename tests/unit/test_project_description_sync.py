"""The one-line project description must read the same wherever it is published."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

try:
    import tomllib
except ImportError:  # Python 3.10
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[2]
TAGLINE = "unified API for orchestrating and provisioning compute capacity"
SDK_READMES = sorted(ROOT.glob("sdk/*/README.md"))
# The parity and spec READMEs describe a directory, not an SDK.
SDK_READMES = [p for p in SDK_READMES if p.parent.name not in {"parity", "spec"}]


def _pyproject_description() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["description"]


def test_pyproject_description_uses_the_tagline() -> None:
    assert _pyproject_description().endswith(TAGLINE)


def test_package_fallback_description_matches_pyproject() -> None:
    source = (ROOT / "src/orb/_package.py").read_text()
    assert f'"description": "{_pyproject_description()}"' in source


def test_helm_chart_description_matches_pyproject() -> None:
    chart = yaml.safe_load((ROOT / "deploy/helm/orb/Chart.yaml").read_text())
    assert chart["description"] == _pyproject_description()


def test_openapi_description_uses_the_tagline() -> None:
    from orb.api.documentation.openapi_config import _get_api_description

    assert TAGLINE in _get_api_description()


@pytest.mark.parametrize("readme", SDK_READMES, ids=lambda p: p.parent.name)
def test_sdk_readme_uses_the_tagline(readme: Path) -> None:
    assert TAGLINE in " ".join(readme.read_text().split())


def test_sdk_readmes_are_found() -> None:
    assert len(SDK_READMES) >= 5
