"""Nothing is published unless the release smoke passed.

Reads the workflow files, so a job added to the release train without deciding
whether it publishes, or an edit that detaches a publishing job from the smoke,
fails here.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = ROOT / ".github" / "workflows" / "prod-release.yml"
ACTION = ROOT / ".github" / "actions" / "build-release-wheel" / "action.yml"

SMOKE = "release-smoke"

# Jobs that publish an artefact, directly or as a dependant of one. Each must be
# downstream of the smoke.
PUBLISHING = {
    "prod-pypi",
    "prod-containers",
    "github-assets",
    "prod-manifests",
    "sdk-publish",
    "sdk-assets",
}
# Jobs that publish nothing from the release wheel, with the reason.
EXEMPT = {
    "prod-docs-publish": "pushes the docs branch from the source documentation at the release commit under the App token; depends only on the configuration",
    "prod-docs": "dispatches the Pages deployment and checks the live site; publishes nothing itself",
    "bootstrap-approval": "approval gate of the dispatch-only SDK seed; publishes nothing",
    "sdk-bootstrap": "dispatch-only seed of the SDK registries",
    "sdk-spec-conformance": "checks the SDK spec and publishes nothing",
}
PIPELINE = {"config", "build-wheel", SMOKE, "release-complete"}


def _needs(job: dict) -> set[str]:
    needs = job.get("needs") or []
    return {needs} if isinstance(needs, str) else set(needs)


@pytest.fixture(scope="module")
def jobs() -> dict[str, dict]:
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]


def _upstream(jobs: dict[str, dict], name: str) -> set[str]:
    seen: set[str] = set()
    stack = [name]
    while stack:
        for parent in _needs(jobs[stack.pop()]):
            if parent not in seen:
                seen.add(parent)
                stack.append(parent)
    return seen


def test_every_job_is_classified(jobs):
    classified = PUBLISHING | set(EXEMPT) | PIPELINE
    assert set(jobs) == classified, (
        f"classify new jobs as publishing, exempt or pipeline: {sorted(set(jobs) ^ classified)}"
    )


@pytest.mark.parametrize("name", sorted(PUBLISHING))
def test_publishing_job_is_downstream_of_the_smoke(jobs, name):
    assert SMOKE in _upstream(jobs, name), f"{name} can run without the release smoke passing"


@pytest.mark.parametrize("name", ["prod-pypi", "prod-containers", "github-assets"])
def test_artefact_jobs_wait_for_the_smoke_directly(jobs, name):
    assert SMOKE in _needs(jobs[name])


STATUS_FUNCTION = re.compile(r"\b(always|cancelled|failure|success)\s*\(")
WHEEL_ARTIFACT = "release-wheel-${{ needs.config.outputs.package-version }}"


@pytest.mark.parametrize("name", sorted(PUBLISHING))
def test_publishing_job_condition_cannot_bypass_its_needs(jobs, name):
    """A status function in ``if:`` lets a job run although a job it needs failed."""
    assert not STATUS_FUNCTION.search(str(jobs[name].get("if", ""))), jobs[name]["if"]


@pytest.mark.parametrize("name", ["prod-pypi", "prod-containers", "github-assets"])
def test_artefact_jobs_publish_the_wheel_the_smoke_checked(jobs, name):
    downloads = [
        step.get("with", {}).get("name")
        for step in jobs[name].get("steps", [])
        if "download-artifact" in str(step.get("uses"))
    ]
    assert WHEEL_ARTIFACT in downloads, downloads


def test_smoke_runs_on_the_built_wheel(jobs):
    assert "build-wheel" in _needs(jobs[SMOKE])
    assert jobs[SMOKE]["uses"].endswith("release-smoke.yml")


def test_release_outcome_cannot_hide_a_failed_smoke(jobs):
    complete = jobs["release-complete"]
    assert {"build-wheel", SMOKE} <= _needs(complete)
    gate = next(s for s in complete["steps"] if "allowed-skips" in s.get("with", {}))
    skips = {s.strip() for s in str(gate["with"]["allowed-skips"]).split(",")}
    assert not ({"build-wheel", SMOKE} & skips)


def test_wheel_checksum_stays_out_of_the_published_artifact(jobs):
    action = yaml.safe_load(ACTION.read_text())
    uploads = [s for s in action["runs"]["steps"] if "upload-artifact" in str(s.get("uses"))]
    by_name = {s["with"]["name"]: s["with"]["path"] for s in uploads}
    assert by_name["release-wheel-${{ inputs.version }}"] == "dist/"
    sha_artifacts = [n for n in by_name if n.endswith("-sha256")]
    assert sha_artifacts, "the checksum has no artifact of its own"
    for job in jobs.values():
        for step in job.get("steps", []):
            assert "-sha256" not in str(step.get("with", {}).get("name", "")), (
                "a publishing job downloads the checksum artifact"
            )


# --------------------------------------------------------------------------- new release shape
def _workflow() -> dict:
    doc = yaml.safe_load(WORKFLOW.read_text())
    doc["on"] = doc.pop(True, doc.get("on"))
    return doc


def test_the_pipeline_is_dispatch_only_with_a_release_commit_input():
    wf = _workflow()
    assert set(wf["on"]) == {"workflow_dispatch"}
    inputs = wf["on"]["workflow_dispatch"]["inputs"]
    assert inputs["sha"]["default"] == "" and inputs["sha"]["required"] is False
    assert "github.event_name == 'release'" not in WORKFLOW.read_text()
    assert "github.event.release" not in WORKFLOW.read_text()


def test_config_checks_out_main_verifies_then_checks_out_the_release_commit():
    config = _workflow()["jobs"]["config"]
    assert config["permissions"] == {"contents": "read", "actions": "read"}
    kinds = []
    for step in config["steps"]:
        uses, run = str(step.get("uses", "")), str(step.get("run", ""))
        if "checkout" in uses:
            kinds.append("checkout-sha" if step.get("with", {}).get("ref") else "checkout-main")
        elif "release_guard.py provenance" in run:
            kinds.append("provenance")
        elif "get-config" in uses:
            kinds.append("get-config")
    assert kinds == ["checkout-main", "provenance", "checkout-sha", "get-config"]
    steps = {s.get("name"): s for s in config["steps"]}
    assert steps["Verify release provenance"]["if"] == "${{ inputs.sha != '' }}"
    with_ = next(s for s in config["steps"] if "get-config" in str(s.get("uses")))["with"]
    assert with_ == {
        "release": "${{ inputs.sha != '' }}",
        "expected-version": "${{ inputs.version }}",
    }
    for step in config["steps"]:
        assert "${{" not in str(step.get("run", ""))


def test_provenance_names_every_condition():
    text = (ROOT / "dev-tools" / "release" / "release_guard.py").read_text()
    for needle in (
        "dereferences",
        "not the highest",
        "draft",
        "prerelease flag",
        "not on main",
        "trailer",
        "already published",
        "bootstrap",
    ):
        assert needle in text, needle


def test_every_other_checkout_uses_the_verified_commit(jobs):
    for name, job in jobs.items():
        if name == "config":
            continue
        for step in job.get("steps", []):
            if "actions/checkout" in str(step.get("uses")):
                ref = step.get("with", {}).get("ref")
                assert ref == "${{ needs.config.outputs.sha || github.sha }}", f"{name}: {ref}"


def test_downstream_jobs_wait_for_the_configuration(jobs):
    for name, job in jobs.items():
        if name in {"config", "release-complete"}:
            continue
        assert "config" in _upstream(jobs, name) | _needs(job), name


def test_release_callees_take_the_release_commit():
    smoke = yaml.safe_load((ROOT / ".github/workflows/release-smoke.yml").read_text())
    sdk = yaml.safe_load((ROOT / ".github/workflows/reusable-sdk-publish.yml").read_text())
    for wf in (smoke, sdk):
        spec = (wf.get(True) or wf["on"])["workflow_call"]["inputs"]["sha"]
        assert spec["default"] == "" and spec["required"] is False
    jobs = _workflow()["jobs"]
    assert jobs[SMOKE]["with"]["sha"] == "${{ needs.config.outputs.sha }}"
    assert jobs["sdk-publish"]["with"]["sha"] == "${{ needs.config.outputs.sha }}"
    pr = (ROOT / ".github/workflows/release-smoke-pr.yml").read_text()
    assert "sha:" not in pr


def test_the_go_leg_only_verifies_the_tags():
    sdk = yaml.safe_load((ROOT / ".github/workflows/reusable-sdk-publish.yml").read_text())
    go = sdk["jobs"]["sdk-publish-go"]
    assert go["permissions"] == {"contents": "read"}
    text = "\n".join(str(s.get("run", "")) for s in go["steps"])
    assert "git push" not in text and "git tag" not in text
    assert "RELEASE_SHA" in text and '"$target" != "$RELEASE_SHA"' in text
    assert "go list -m" in text


def test_run_name_and_concurrency_follow_the_run_kind():
    wf = _workflow()
    from tests.unit.deploy.workflow_kit import evaluate

    def title(**inputs):
        base = {
            "version": "1.2.3",
            "sha": "",
            "bootstrap_sdk": "none",
            "bootstrap_destination": "github",
        }
        return evaluate(wf["run-name"], inputs={**base, **inputs})

    assert title(sha="abc") == "Release 1.2.3"
    assert title() == "Release rehearsal"
    assert title(bootstrap_sdk="npm", bootstrap_destination="npmjs") == "Bootstrap npm npmjs 1.2.3"

    def group(**inputs):
        base = {"version": "1.2.3", "sha": ""}
        return evaluate(
            wf["concurrency"]["group"], inputs={**base, **inputs}, github={"run_id": "99"}
        )

    assert group(sha="abc") == "production-release-1.2.3-abc"
    assert "99" in group()
    assert wf["concurrency"]["cancel-in-progress"] is False


def _evaluate_jobs(**inputs):
    from tests.unit.deploy.workflow_kit import evaluate

    wf = _workflow()
    prerelease = "-" in inputs.get("version", "")
    release = bool(inputs.get("sha"))
    outputs = {
        "release": "true" if release else "false",
        "prerelease": "true" if prerelease else "false",
        "sha": inputs.get("sha", ""),
    }
    ctx = {"config": {"outputs": outputs}}
    result = {}
    for name, job in wf["jobs"].items():
        cond = job.get("if")
        result[name] = (
            True
            if cond is None
            else bool(
                evaluate(cond, inputs=inputs, needs=ctx, github={"event_name": "workflow_dispatch"})
            )
        )
    return result


def test_a_stable_release_runs_every_leg_except_the_bootstrap():
    got = _evaluate_jobs(version="1.2.3", sha="abc", bootstrap_sdk="none")
    assert {n for n, v in got.items() if not v} == {"sdk-bootstrap", "bootstrap-approval"}


def test_a_prerelease_skips_only_the_docs_legs_as_well():
    got = _evaluate_jobs(version="1.2.3-rc.1", sha="abc", bootstrap_sdk="none")
    assert {n for n, v in got.items() if not v} == {
        "sdk-bootstrap",
        "bootstrap-approval",
        "prod-docs-publish",
        "prod-docs",
    }


def test_a_rehearsal_publishes_nothing():
    got = _evaluate_jobs(version="1.2.3", sha="", bootstrap_sdk="none")
    for name in PUBLISHING | {
        "prod-docs-publish",
        "prod-docs",
        "sdk-spec-conformance",
        "sdk-bootstrap",
        "bootstrap-approval",
    }:
        assert not got[name], name


def test_a_bootstrap_runs_only_its_own_jobs():
    got = _evaluate_jobs(version="1.2.3", sha="", bootstrap_sdk="npm")
    assert got["bootstrap-approval"] and got["sdk-bootstrap"]
    for name in PUBLISHING:
        assert not got[name], name


def test_the_bootstrap_waits_for_its_approval_environment():
    jobs = _workflow()["jobs"]
    assert "bootstrap-approval" in _needs(jobs["sdk-bootstrap"])
    assert jobs["bootstrap-approval"]["environment"] == "sdk-bootstrap"
    assert jobs["bootstrap-approval"]["permissions"] == {"contents": "read"}
    assert {"bootstrap-approval", "sdk-bootstrap", "prod-docs-publish"} <= _needs(
        jobs["release-complete"]
    ) | {"prod-docs-publish"}
    assert "bootstrap-approval" in _needs(jobs["release-complete"])
    skips = {
        s.strip()
        for s in str(
            next(
                s for s in jobs["release-complete"]["steps"] if "allowed-skips" in s.get("with", {})
            )["with"]["allowed-skips"]
        ).split(",")
    }
    assert {"bootstrap-approval", "sdk-bootstrap", "prod-docs-publish", "prod-docs"} <= skips
    for name, job in jobs.items():
        if name != "bootstrap-approval":
            assert job.get("environment") != "sdk-bootstrap"


def test_github_assets_checks_the_sboms_before_uploading_them():
    job = _workflow()["jobs"]["github-assets"]
    steps = job["steps"]
    names = [str(s.get("uses", "")) + str(s.get("run", "")) for s in steps]
    syft = next(i for i, n in enumerate(names) if "download-syft@" in n)
    generate = next(i for i, n in enumerate(names) if "make sbom-generate" in n)
    check = next(i for i, n in enumerate(names) if "check_sboms.py" in n)
    upload = next(i for i, n in enumerate(names) if "gh release upload" in n and "sbom" in n)
    assert syft < generate < check < upload
    assert '-f "$f"' not in names[upload]
