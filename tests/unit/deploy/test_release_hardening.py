"""A release ships every artifact and can always be finished by running it again.

These tests read the workflow and action files. They pin the rules that keep a late
failure from leaving a release half published: a scan never gates a release, publishing
converges on a re-run, credentialed jobs run main's scripts, and the pre-merge rehearsal
exercises the same steps as the pipeline.
"""

from __future__ import annotations

import re
from typing import Any

import pytest
import yaml

from .release_scripts import release_resume
from .workflow_kit import (
    ACTIONS,
    ROOT,
    WORKFLOWS,
    effective_permissions,
    env_names,
    job_text,
    needs,
    step_text,
    workflow,
)

REPORT_ONLY = "${{ inputs.report-only == 'true' }}"


def _action(name: str) -> dict[str, Any]:
    return yaml.safe_load((ACTIONS / name / "action.yml").read_text())


def _uses(step: dict[str, Any]) -> str:
    return str(step.get("uses", ""))


def _text(name: str) -> str:
    return (WORKFLOWS / name).read_text()


@pytest.fixture(scope="module")
def prod() -> dict[str, Any]:
    return workflow("prod-release.yml")


@pytest.fixture(scope="module")
def rehearsal() -> dict[str, Any]:
    return workflow("release-rehearsal.yml")


# ------------------------------------------------------- scans never gate a release
def test_no_release_scan_can_fail_the_release(prod):
    text = _text("prod-release.yml")
    assert not re.search(r"exit-code:\s*['\"]?1", text)
    assert "docker buildx build" not in text
    for job in prod["jobs"].values():
        assert not any("trivy-action" in _uses(s) for s in job.get("steps", []))


def test_scan_steps_are_continue_on_error_on_report_only():
    scan = _action("container-scan")
    guarded = [
        s
        for s in scan["runs"]["steps"]
        if "trivy-action" in _uses(s) or "upload-sarif" in _uses(s) or "hadolint" in _uses(s)
    ]
    assert len(guarded) >= 3
    for step in guarded:
        assert step.get("continue-on-error") == REPORT_ONLY, step.get("name")
    assert scan["inputs"]["report-only"]["default"] == "false"
    assert any("hadolint" in _uses(s) for s in scan["runs"]["steps"])


def test_the_build_action_pulls_nothing_back_unless_it_scans():
    action = _action("container-build")
    assert action["inputs"]["scan"]["default"] == "true"
    assert action["inputs"]["report-only"]["default"] == "false"
    script = "\n".join(step_text(s) for s in action["runs"]["steps"])
    assert script.index('"$SCAN" == "true"') < script.index("docker pull")
    scan_step = next(s for s in action["runs"]["steps"] if "container-scan" in _uses(s))
    assert "inputs.scan == 'true'" in scan_step["if"]


def test_pull_request_containers_keep_their_gates():
    wf = workflow("dev-containers.yml")
    assert "report-only: 'true'" not in _text("dev-containers.yml")
    for job in wf["jobs"].values():
        for step in job.get("steps", []):
            if _uses(step) == "./.github/actions/container-build":
                assert str(step["with"].get("report-only", "false")) == "false"
                assert str(step["with"].get("scan", "true")) == "true"


def test_the_release_containers_ship_before_they_are_scanned(prod):
    job = prod["jobs"]["prod-containers"]
    steps = job["steps"]
    build = next(s for s in steps if _uses(s) == "./.github/actions/container-build")
    assert str(build["with"]["scan"]) == "false"
    assert str(build["with"]["report-only"]) == "true"
    scan = next(s for s in steps if _uses(s) == "./.github/actions/container-scan")
    assert "steps.image.outputs.digest" in scan["with"]["image-ref"]
    assert str(scan["with"]["report-only"]) == "true"
    assert job["strategy"]["fail-fast"] is False
    # Order: build, sign, attest, record, scan.
    markers = [
        "container-build",
        "cosign sign",
        "attest-build-provenance",
        "write-record",
        "container-scan",
    ]
    last = -1
    for marker in markers:
        at = next(i for i, s in enumerate(steps) if marker in _uses(s) + step_text(s))
        assert at > last, marker
        last = at


def test_adopted_legs_get_their_digest_from_the_adopt_step(prod):
    steps = prod["jobs"]["prod-containers"]["steps"]
    adopt = next(s for s in steps if "adopt-variant" in step_text(s))
    assert adopt.get("id")
    build = next(s for s in steps if _uses(s) == "./.github/actions/container-build")
    assert f"steps.{adopt['id']}.outputs.state == 'none'" in build["if"]
    assert f"steps.{adopt['id']}.outputs.digest" in _text("prod-release.yml")


def test_the_manifest_job_never_runs_on_a_bare_always(prod):
    condition = str(prod["jobs"]["prod-manifests"]["if"])
    assert not re.search(r"always\(\)", condition)
    assert "!cancelled()" in condition


# ------------------------------------------------------- publishing converges
def test_no_release_upload_replaces_an_existing_asset():
    assert "--clobber" not in _text("prod-release.yml")
    assert "--clobber" not in _text("reusable-sdk-publish.yml")
    assert "--clobber" not in (ROOT / "dev-tools/release/release_resume.py").read_text()


def test_pypi_publishes_one_prepared_set_and_skips_what_exists(prod):
    job = prod["jobs"]["prod-pypi"]
    publish = next(s for s in job["steps"] if "pypi-publish" in _uses(s))
    assert publish["with"]["skip-existing"] is True
    assert not any("checkout" in _uses(s) for s in job["steps"])


def test_the_sdk_jobs_do_not_wait_for_the_release_assets(prod):
    for name in ("sdk-publish", "sdk-assets"):
        assert "github-assets" not in needs(prod["jobs"][name])


def test_every_registry_leg_probes_first_and_skips_when_present():
    wf = workflow("reusable-sdk-publish.yml")
    probed = 0
    for name, job in wf["jobs"].items():
        steps = job.get("steps", [])
        at = next((i for i, s in enumerate(steps) if s.get("id") == "probe"), None)
        if at is None:
            continue
        probed += 1
        for step in steps[at + 1 :]:
            if step.get("name", "").startswith("Wait for Maven Central"):
                assert step["continue-on-error"] is True
                continue
            if step.get("id") == "confirm":
                continue
            assert "steps.probe.outputs.exists != 'true'" in str(step.get("if")), (
                name,
                step.get("name"),
            )
    assert probed == 4


# ------------------------------------------------------- trust
def test_prod_release_has_no_sparse_checkout(prod):
    assert "sparse-checkout" not in _text("prod-release.yml")


def test_credentialed_jobs_take_their_scripts_from_main(prod):
    exempt = {("github-assets", "check_sboms.py")}
    checked = 0
    for name, job in prod["jobs"].items():
        steps = job.get("steps", [])
        has_release_tree = any(
            "actions/checkout" in _uses(s)
            and str(s.get("with", {}).get("path", "")) == "release-src"
            for s in steps
        )
        if not has_release_tree:
            continue
        checked += 1
        for step in steps:
            text = step_text(step)
            for match in re.finditer(r"dev-tools/release/(\w+\.py)", text):
                if (name, match.group(1)) in exempt:
                    continue
                assert text[: match.start()].endswith("orb-main/") or "orb-main" not in text, (
                    name,
                    step.get("name"),
                )
    assert checked >= 1


def test_release_watch_never_checks_out_the_run_it_reports():
    assert "head_sha" not in _text("release-watch.yml")


def test_the_in_run_verifier_prints_the_finish_command(prod):
    job = prod["jobs"]["release-verify"]
    text = job_text(job)
    assert "--skip-item 1" in text
    assert "release_resume.py finish-command" in text
    assert "release_watch.py report-failure" in text
    assert "always()" in str(job["if"])


def test_the_finish_command_names_main_and_both_inputs():
    sha = "a" * 40
    command = release_resume.finish_command("1.12.0", sha)
    assert command == f"gh workflow run prod-release.yml --ref main -f version=1.12.0 -f sha={sha}"


# ------------------------------------------------------- the rehearsal
def test_the_rehearsal_holds_no_credential_and_calls_nothing_that_does(rehearsal):
    text = _text("release-rehearsal.yml")
    assert "secrets." not in text
    assert "secrets: inherit" not in text
    for job in rehearsal["jobs"].values():
        assert "environment" not in job
        uses = str(job.get("uses", ""))
        if uses.startswith("./.github/workflows/"):
            body = (ROOT / uses.removeprefix("./")).read_text()
            assert "secrets." not in body
            assert "secrets: inherit" not in body
        perms = effective_permissions(rehearsal, job)
        assert "write" not in perms.values()
        assert not env_names(job)


# Each release job and the rehearsal job that runs its build side, or why it has none.
PARITY = {
    "config": "config",
    "build-wheel": "build-wheel",
    "release-smoke": "release-smoke",
    "prod-containers": "containers",
    "prod-manifests": "tags",
    "prod-pypi": "pypi-check",
    "prod-docs-publish": "docs",
    "prod-docs": "docs",
    "github-assets": "sbom",
    "sdk-spec-conformance": "sdk-spec-conformance",
    "sdk-publish": "sdk-build",
    "sdk-assets": "sdk-build",
    "release-verify": "verify-preflight",
    "release-complete": "result",
}
NOT_REHEARSED = {
    "adopt-wheel": "nothing is published yet, so there is nothing to adopt",
    "docs-probe": "reads the live site, which says nothing about this tree",
    "container-scan-report": "attaches reports to a release that does not exist yet",
    "bootstrap-approval": "dispatch-only registry seed",
    "sdk-bootstrap": "dispatch-only registry seed",
}


def test_every_release_job_is_rehearsed_or_has_a_reason(prod, rehearsal):
    assert set(prod["jobs"]) == set(PARITY) | set(NOT_REHEARSED)
    for target in PARITY.values():
        assert target in rehearsal["jobs"], target


def test_the_rehearsal_builds_containers_the_way_the_release_does(prod, rehearsal):
    def build(wf: dict[str, Any], job: str) -> dict[str, Any]:
        return next(
            s for s in wf["jobs"][job]["steps"] if _uses(s) == "./.github/actions/container-build"
        )

    release, dry = build(prod, "prod-containers"), build(rehearsal, "containers")
    assert str(dry["with"]["push"]) == "false"
    assert str(dry["with"]["report-only"]) == "true"
    assert set(release["with"]) - {"context"} <= set(dry["with"]) | {"push"}


def test_the_release_pr_no_longer_has_its_own_sbom_job():
    assert "sbom-readiness" not in workflow("release-pr.yml")["jobs"]
    assert "sbom" in workflow("release-rehearsal.yml")["jobs"]


def test_a_failed_weekly_rehearsal_is_reported_by_the_watch():
    assert "Release Rehearsal" in workflow("release-watch.yml")["on"]["workflow_run"]["workflows"]


def test_the_docs_probe_gates_only_the_credentialed_steps(prod):
    job = prod["jobs"]["prod-docs-publish"]
    assert "docs-probe" in needs(job)
    gated = [s for s in job["steps"] if "docs-probe.outputs.live" in str(s.get("if", ""))]
    assert gated


# ------------------------------------------------------- unclear registry answers
def test_an_unclear_probe_never_publishes_and_no_log_heuristic_remains():
    wf = workflow("reusable-sdk-publish.yml")
    text = _text("reusable-sdk-publish.yml")
    for gone in ("after-failed-publish", "publish.log", "Confirm ", "steps.confirm"):
        assert gone not in text, gone
    legs = 0
    for name, job in wf["jobs"].items():
        steps = job.get("steps", [])
        publish = next((s for s in steps if s.get("id") == "publish"), None)
        if publish is None:
            continue
        legs += 1
        # A failed publish fails the leg; a failed probe stops it before the publish.
        assert "continue-on-error" not in publish, name
        probe = next(s for s in steps if s.get("id") == "probe")
        assert "continue-on-error" not in probe, name
        assert steps.index(probe) < steps.index(publish)
        for step in steps:
            if "Central Portal" in step.get("name", "") and "Hand" in step.get("name", ""):
                assert "steps.publish.outcome == 'success'" in step["if"], name
    assert legs == 4


def test_the_canary_reads_every_registry_with_the_publish_tokens_and_fails_on_any_miss():
    wf = workflow("release-canary.yml")
    job = wf["jobs"]["canary"]
    assert job["if"] == "github.ref == 'refs/heads/main'"
    assert effective_permissions(wf, job)["packages"] == "read"
    probe = next(s for s in job["steps"] if s.get("id") == "registries")
    assert "release_resume.py probe-all" in step_text(probe)
    assert effective_permissions(wf, job)["packages"] == "read"
    last = job["steps"][-1]
    assert "steps.registries.outcome == 'failure'" in last["if"]
    assert last["run"] == "exit 1"


def test_the_provenance_step_the_adoption_check_reads_keeps_its_name(prod):
    names = [s.get("name") for j in prod["jobs"].values() for s in j.get("steps", [])]
    assert release_resume.VERIFY_STEP == "Verify release provenance"
    assert names.count(release_resume.VERIFY_STEP) == 1


def test_an_adopted_image_whose_signature_fails_is_signed(prod):
    steps = prod["jobs"]["prod-containers"]["steps"]
    check = next(s for s in steps if s.get("id") == "cosign-check")
    assert check["continue-on-error"] is True
    sign = next(s for s in steps if s.get("name", "").startswith("Sign container image"))
    assert "steps.cosign-check.outcome == 'failure'" in sign["if"]
