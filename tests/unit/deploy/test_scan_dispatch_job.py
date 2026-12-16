"""The scan's Release PR Dispatch job: its bash run against a stub ``gh``.

The job starts the Release PR workflow, waits for the run it started and fails
unless every job of that run succeeded or was skipped.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from .workflow_kit import workflow

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="bash is not available")

STUB_GH = """#!/usr/bin/env python3
import json, os, sys

args = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a") as log:
    log.write(json.dumps(args) + "\\n")
state = json.loads(open(os.environ["STUB_STATE"]).read())
if args[:2] == ["workflow", "run"]:
    sys.exit(0)
path = next(a for a in args if a.startswith("repos/"))
if "/workflows/release-pr.yml/runs" in path:
    started = state["started"]
    if "per_page=1" in path:
        print(state["before"])
    else:
        print(started if started else "")
elif path.endswith("/jobs"):
    print(state["jobs"], end="")
elif "/actions/runs/" in path:
    print("completed")
"""


def _run(tmp_path: Path, *, jobs: str, started: int | str = 101, dry: str = "false"):
    script = next(
        s["run"]
        for s in workflow("security-code.yml")["jobs"]["release-pr-dispatch"]["steps"]
        if "run" in s
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("gh", STUB_GH), ("sleep", "#!/bin/sh\nexit 0\n")):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"before": 100, "started": started, "jobs": jobs}))
    log = tmp_path / "gh.log"
    summary = tmp_path / "summary.md"
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "STUB_LOG": str(log),
        "STUB_STATE": str(state),
        "GITHUB_STEP_SUMMARY": str(summary),
        "GH_REPO": "o/r",
        "GH_TOKEN": "t",
        "NEEDED": "true",
        "ISSUE": "77",
        "DRY": dry,
        "RUN_ID": "555",
    }
    result = subprocess.run(
        ["bash", "-c", script], env=env, capture_output=True, text=True, timeout=60
    )
    calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    return result, calls, summary


def test_dispatch_passes_the_scan_inputs_and_succeeds(tmp_path):
    result, calls, _ = _run(tmp_path, jobs="Gate\tsuccess\nRelease PR\tsuccess\nLink\tskipped\n")
    assert result.returncode == 0, result.stdout + result.stderr
    dispatch = next(c for c in calls if c[:2] == ["workflow", "run"])
    assert dispatch[2] == "release-pr.yml"
    for flag in (
        "origin=scan",
        "force_level=auto",
        "scan_issue=77",
        "scan_run_id=555",
        "dry_run=false",
    ):
        assert flag in dispatch
    assert "Release PR run: https://github.com/o/r/actions/runs/101" in result.stdout


def test_dry_run_flag_is_forwarded(tmp_path):
    result, calls, _ = _run(tmp_path, jobs="Gate\tsuccess\n", dry="true")
    assert result.returncode == 0
    assert "dry_run=true" in next(c for c in calls if c[:2] == ["workflow", "run"])


def test_a_failed_job_fails_the_dispatch_and_names_the_condition(tmp_path):
    result, _, _ = _run(tmp_path, jobs="Gate\tsuccess\nRelease PR\tfailure\n")
    assert result.returncode == 1
    assert (
        "::error::Job 'Release PR' ended failure in https://github.com/o/r/actions/runs/101"
        in result.stdout
    )


@pytest.mark.parametrize("conclusion", ["cancelled", "timed_out", "action_required"])
def test_any_non_success_conclusion_fails(tmp_path, conclusion):
    result, _, _ = _run(tmp_path, jobs=f"Release PR\t{conclusion}\n")
    assert result.returncode == 1
    assert f"ended {conclusion}" in result.stdout


def test_sbom_readiness_failure_is_a_warning_only(tmp_path):
    result, _, summary = _run(tmp_path, jobs="Release PR\tsuccess\nSBOM readiness\tfailure\n")
    assert result.returncode == 0
    assert (
        "::warning::SBOM readiness failed in https://github.com/o/r/actions/runs/101"
        in result.stdout
    )
    assert "the release PR itself was handled" in summary.read_text()


def test_sbom_readiness_failure_does_not_hide_another_failure(tmp_path):
    result, _, _ = _run(tmp_path, jobs="SBOM readiness\tfailure\nRelease PR\tfailure\n")
    assert result.returncode == 1
    assert "Job 'Release PR' ended failure" in result.stdout


def test_a_run_that_never_starts_fails(tmp_path):
    result, _, _ = _run(tmp_path, jobs="", started="")
    assert result.returncode == 1
    assert "The Release PR run did not start within 2 minutes." in result.stdout


def test_a_run_without_jobs_fails(tmp_path):
    result, _, _ = _run(tmp_path, jobs="")
    assert result.returncode == 1
    assert "has no jobs" in result.stdout
