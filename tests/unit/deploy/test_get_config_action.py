"""The get-config composite action: release resolution and its callers."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
ACTION = ROOT / ".github" / "actions" / "get-config" / "action.yml"
WORKFLOWS = ROOT / ".github" / "workflows"

STUB_MAKE = """#!/bin/sh
if [ "$*" = "-s get-version" ]; then
  if [ "${IS_RELEASE:-}" = "true" ]; then echo "${STUB_RELEASE_VERSION:-1.2.3}"; else echo "1.2.3.dev0"; fi
fi
exit 0
"""

STUB_YQ = """#!/bin/sh
case "$*" in
  *"tostring"*) echo "3.12" ;;
  *"-o json"*) echo '["3.12"]' ;;
  *"== true"*) echo "false" ;;
  *) echo "x" ;;
esac
"""


def _script() -> str:
    action = yaml.safe_load(ACTION.read_text())
    step = next(s for s in action["runs"]["steps"] if s.get("id") == "config")
    return step["run"]


def _run(tmp_path: Path, **env: str) -> subprocess.CompletedProcess[str]:
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash is not available")
    for name, body in (("make", STUB_MAKE), ("yq", STUB_YQ)):
        stub = tmp_path / name
        stub.write_text(body)
        stub.chmod(0o755)
    out = tmp_path / "out"
    out.write_text("")
    return subprocess.run(
        [bash, "-c", _script()],
        cwd=tmp_path,
        env={
            "PATH": f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}",
            "GITHUB_OUTPUT": str(out),
            **env,
        },
        capture_output=True,
        text=True,
        check=False,
    )


def _outputs(tmp_path: Path) -> dict[str, str]:
    lines = (tmp_path / "out").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line)


@pytest.mark.unit
def test_default_is_a_development_build(tmp_path: Path) -> None:
    result = _run(tmp_path, RELEASE_INPUT="false", EXPECTED_VERSION="")
    assert result.returncode == 0, result.stderr
    out = _outputs(tmp_path)
    assert out["is-release"] == "false"
    assert out["package-version"] == "1.2.3.dev0"


@pytest.mark.unit
def test_release_reports_the_requested_version_not_the_checkout_version(tmp_path: Path) -> None:
    result = _run(tmp_path, RELEASE_INPUT="true", EXPECTED_VERSION="9.9.9")
    assert result.returncode == 0, result.stderr
    out = _outputs(tmp_path)
    assert out["is-release"] == "true"
    assert out["package-version"] == "9.9.9"


@pytest.mark.unit
def test_release_without_a_version_fails(tmp_path: Path) -> None:
    result = _run(tmp_path, RELEASE_INPUT="true", EXPECTED_VERSION="")
    assert result.returncode != 0
    assert "expected-version" in result.stdout + result.stderr


@pytest.mark.unit
def test_action_never_reads_the_event_name() -> None:
    assert "github.event_name" not in ACTION.read_text()


@pytest.mark.unit
def test_only_the_release_pipeline_asks_for_a_release() -> None:
    callers = {}
    for path in sorted(WORKFLOWS.glob("*.yml")):
        text = path.read_text()
        if "actions/get-config" in text:
            callers[path.name] = bool(re.search(r"^\s+release:", text, re.MULTILINE))
    assert callers
    assert [name for name, asks in callers.items() if asks] == [
        "prod-release.yml",
        "release-rehearsal.yml",
    ]
