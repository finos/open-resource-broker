"""The lock, help and quality-target checks that guard the release path run in the required job."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
QUALITY = ROOT / ".github" / "workflows" / "ci-quality.yml"
JOB_NAME = "Ruff (Code Quality)"


def _job() -> dict:
    workflow = yaml.safe_load(QUALITY.read_text())
    jobs = [j for j in workflow["jobs"].values() if j.get("name") == JOB_NAME]
    assert len(jobs) == 1
    return jobs[0]


def _index(steps: list[dict], needle: str) -> int:
    for i, step in enumerate(steps):
        if needle in str(step.get("run", "")):
            return i
    raise AssertionError(f"no step runs {needle!r}")


@pytest.mark.unit
def test_the_three_checks_run_in_the_required_job() -> None:
    steps = _job()["steps"]
    for needle in ("uv lock --check", "make help", "make -n ci-quality"):
        _index(steps, needle)


@pytest.mark.unit
def test_lock_check_uses_the_pinned_uv_and_asserts_its_version() -> None:
    steps = _job()["steps"]
    pin = next(s for s in steps if "astral-sh/setup-uv@" in s.get("uses", ""))
    assert pin["with"]["version"] == "0.9.6"
    fresh = (ROOT / ".github/actions/setup-uv-fresh/action.yml").read_text()
    assert "0.9.6" in fresh
    assert steps.index(pin) < _index(steps, "uv lock --check")
    assert _index(steps, "uv --version") < _index(steps, "uv lock --check")
    assert "0.9.6" in steps[_index(steps, "uv --version")]["run"]


@pytest.mark.unit
def test_no_check_step_is_allowed_to_fail() -> None:
    for step in _job()["steps"]:
        assert "continue-on-error" not in step, step.get("name")
    assert "continue-on-error" not in _job()
