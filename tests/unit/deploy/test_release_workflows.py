"""Structure of the release-PR flow.

release-pr opens the release PR; release-tag turns its merge into tags, a GitHub
release and a pipeline run; release-watch reports and verifies. The decision
logic lives in dev-tools/release and has its own tests; these tests pin how the
workflows call it and which permissions each job holds.
"""

from __future__ import annotations

import re

import pytest

from .workflow_kit import (
    ACTIONS,
    ROOT,
    WORKFLOWS,
    all_workflows,
    effective_permissions,
    env_names,
    evaluate,
    job_text,
    needs,
    step_text,
    workflow,
)

STAMPED_FILES = [
    "pyproject.toml",
    ".project.yml",
    "uv.lock",
    "sdk/go/orb/version.go",
    "sdk/spec/openapi.json",
    "CHANGELOG.md",
]
NEW_WORKFLOWS = ["release-pr.yml", "release-tag.yml", "release-watch.yml"]


@pytest.fixture(scope="module")
def pr_wf() -> dict:
    return workflow("release-pr.yml")


@pytest.fixture(scope="module")
def tag_wf() -> dict:
    return workflow("release-tag.yml")


@pytest.fixture(scope="module")
def watch_wf() -> dict:
    return workflow("release-watch.yml")


def _uses(step: dict) -> str:
    return str(step.get("uses", ""))


# ----------------------------------------------------------------------- general
@pytest.mark.parametrize("name", NEW_WORKFLOWS)
def test_no_pull_request_trigger_and_no_inline_expressions(name):
    wf = workflow(name)
    assert not {"pull_request", "pull_request_target"} & set(wf["on"])
    for job_name, job in wf["jobs"].items():
        for step in job.get("steps", []):
            assert "${{" not in step_text(step), f"{name}:{job_name} interpolates in run"


@pytest.mark.parametrize(
    "name", [*NEW_WORKFLOWS, "docs.yml", "prod-release.yml", "helm-chart-publish.yml"]
)
def test_actions_are_sha_pinned(name):
    wf = workflow(name)
    for job in wf["jobs"].values():
        for step in job.get("steps", []):
            uses = _uses(step)
            if uses and not uses.startswith("./"):
                assert re.search(r"@[0-9a-f]{40}$", uses), uses


def test_get_config_and_other_local_actions_pin_external_actions():
    for path in ACTIONS.glob("*/action.yml"):
        text = path.read_text()
        for line in re.findall(r"uses:\s*(\S+)", text):
            if not line.startswith("./") and "@" in line:
                assert re.search(r"@[0-9a-f]{40}$", line), f"{path}: {line}"


def test_jobs_that_read_runs_have_actions_read():
    """Derived from the steps: any job that reads run history holds actions: read (or write)."""
    reads = re.compile(
        r"release_guard\.py (runs|provenance|guard)|release_decision\.py (requester|gate)"
        r"|release_watch\.py(?! (link|report-failure))|verify_release\.py|gh api[^\n]*actions/"
    )
    checked = 0
    for name, wf in all_workflows().items():
        for job_name, job in wf["jobs"].items():
            if "steps" not in job or not reads.search(job_text(job)):
                continue
            perms = effective_permissions(wf, job)
            assert perms.get("actions") in {"read", "write"}, (
                f"{name}:{job_name} lacks actions: read"
            )
            checked += 1
    assert checked >= 8


def test_no_workflow_uses_an_app_token_to_review_or_merge():
    for name, wf in all_workflows().items():
        for job_name, job in wf["jobs"].items():
            uses_app = any("create-github-app-token" in _uses(s) for s in job.get("steps", []))
            if uses_app:
                assert not re.search(r"pulls/[^\s]*/(reviews|merge)", job_text(job)), (
                    f"{name}:{job_name}"
                )


def test_boolean_inputs_are_not_compared_to_strings():
    for name, wf in all_workflows().items():
        booleans = {
            key
            for key, spec in ((wf["on"].get("workflow_dispatch") or {}).get("inputs") or {}).items()
            if spec.get("type") == "boolean"
        }
        text = (WORKFLOWS / name).read_text()
        for key in booleans:
            assert not re.search(rf"inputs\.{key}\s*[!=]=\s*'", text), f"{name}: {key}"


# ----------------------------------------------------------------------- release-pr
def test_release_pr_triggers(pr_wf):
    assert set(pr_wf["on"]) == {"schedule", "workflow_dispatch"}
    assert [c["cron"] for c in pr_wf["on"]["schedule"]] == ["0 8 1-7 * *"]
    inputs = pr_wf["on"]["workflow_dispatch"]["inputs"]
    assert {
        "force_level",
        "dry_run",
        "origin",
        "scan_issue",
        "scan_run_id",
        "prerelease_token",
        "probe_app_token",
    } == set(inputs)
    assert inputs["dry_run"]["type"] == "boolean"
    assert "refs/heads/main" in str(pr_wf["jobs"]["release-pr"]["if"])
    assert env_names(pr_wf["jobs"]["release-pr"]) == {"orb-cicd"}
    assert not env_names(pr_wf["jobs"]["gate"])


def test_release_pr_gate_job_runs_first_and_checks_out_only_the_scripts(pr_wf):
    gate = pr_wf["jobs"]["gate"]
    checkout = gate["steps"][0]
    assert (
        "checkout" in _uses(checkout) and checkout["with"]["sparse-checkout"] == "dev-tools/release"
    )
    text = job_text(gate)
    assert "release_decision.py gate" in text and "--sha" in text and "requester" in text
    assert "uv " not in text
    assert needs(pr_wf["jobs"]["release-pr"]) == {"gate"}
    assert "proceed" in str(pr_wf["jobs"]["release-pr"]["if"])


def test_release_pr_installs_from_lockfile(pr_wf):
    job = pr_wf["jobs"]["release-pr"]
    assert job["env"]["UV_FROZEN"] == "1"
    assert job["env"]["ORB_SKIP_UI_BUILD"] == "1"
    for step in job["steps"]:
        run = step_text(step)
        for line in run.splitlines():
            if re.search(r"\buv (sync|lock)\b", line):
                assert "--frozen" in line, line
            if re.search(r"\buv run\b", line):
                assert "--frozen" in line, line


def test_release_pr_uses_python3_after_the_version_tool(pr_wf):
    steps = pr_wf["jobs"]["release-pr"]["steps"]
    stamp = next(i for i, s in enumerate(steps) if s.get("id") == "stamp")
    run = step_text(steps[stamp])
    last_psr = max(i for i, line in enumerate(run.splitlines()) if "uv run" in line)
    for line in run.splitlines()[last_psr + 1 :]:
        assert "uv " not in line
    for needle in ("stamp-lock", "ensure-entries", "validate", "changed-set"):
        assert needle in run
    for step in steps[stamp + 1 :]:
        assert not re.search(r"\buv (run|sync|lock)\b", step_text(step))


def test_release_pr_checks_the_lock_diff_against_the_stamped_version(pr_wf):
    steps = pr_wf["jobs"]["release-pr"]["steps"]
    run = step_text(next(s for s in steps if s.get("id") == "stamp"))
    assert re.search(r'changed-set --version "\$NEXT"', run)


def test_release_pr_stamps_all_files_explicitly(pr_wf):
    steps = pr_wf["jobs"]["release-pr"]["steps"]
    run = step_text(next(s for s in steps if s.get("id") == "stamp"))
    for flag in ("--skip-build", "--no-commit", "--no-tag", "--no-push", "--no-vcs-release"):
        assert flag in run
    assert "--no-changelog" not in run
    assert "make sdk-go-stamp-version" in run
    publish = step_text(next(s for s in steps if s.get("id") == "publish"))
    for name in STAMPED_FILES:
        assert name in publish or name == "sdk/go/orb/version.go" or name in run, name
    assert "Release-Requested-By" in publish


def test_release_pr_version_probe_keeps_stderr(pr_wf):
    for step in pr_wf["jobs"]["release-pr"]["steps"]:
        for line in step_text(step).splitlines():
            if "version --print" in line:
                assert "2>" not in line, line


def test_release_pr_token_is_scoped_and_minted_after_install(pr_wf):
    job = pr_wf["jobs"]["release-pr"]
    assert job["permissions"] == {"contents": "read", "pull-requests": "read", "actions": "read"}
    steps = job["steps"]
    mint = next(i for i, s in enumerate(steps) if "create-github-app-token" in _uses(s))
    installs = [
        i
        for i, s in enumerate(steps)
        if re.search(r"\buv (sync|run)\b|setup-uv", step_text(s) + _uses(s))
    ]
    assert installs and max(installs) < mint
    assert steps[mint]["with"]["permission-contents"] == "write"
    assert steps[mint]["with"]["permission-pull-requests"] == "write"
    assert {k for k in steps[mint]["with"] if k.startswith("permission-")} == {
        "permission-contents",
        "permission-pull-requests",
    }
    # Nothing before the mint sees the App secrets.
    assert "GH_APP_PRIVATE_KEY" not in "".join(str(s) for s in steps[:mint])


def test_app_token_permissions_are_granted(pr_wf, tag_wf):
    """The mint requests only what the App installation holds: contents and pull requests."""
    granted = {"contents", "pull-requests", "metadata"}
    for wf in (pr_wf, tag_wf, workflow("docs.yml"), workflow("prod-release.yml")):
        for job in wf["jobs"].values():
            for step in job.get("steps", []):
                if "create-github-app-token" in _uses(step):
                    requested = {
                        k.removeprefix("permission-")
                        for k in step["with"]
                        if k.startswith("permission-")
                    }
                    assert requested <= granted, requested


def test_release_pr_dry_run_mints_no_token(pr_wf):
    steps = pr_wf["jobs"]["release-pr"]["steps"]
    mint = next(s for s in steps if "create-github-app-token" in _uses(s))
    assert "DRY_RUN != 'true'" in mint["if"]
    publish = next(s for s in steps if s.get("id") == "publish")
    assert "steps.app.outcome == 'success'" in publish["if"]


def test_release_pr_settings_check_runs_before_the_token(pr_wf):
    steps = pr_wf["jobs"]["release-pr"]["steps"]
    check = next(
        i for i, s in enumerate(steps) if "settings-check --ruleset release-branch" in step_text(s)
    )
    mint = next(i for i, s in enumerate(steps) if "create-github-app-token" in _uses(s))
    assert check < mint


def test_release_pr_dispatch_if_evaluation(pr_wf):
    release_if = pr_wf["jobs"]["release-pr"]["if"]

    def run(proceed: str, ref: str) -> bool:
        return bool(
            evaluate(
                release_if, needs={"gate": {"outputs": {"proceed": proceed}}}, github={"ref": ref}
            )
        )

    assert run("true", "refs/heads/main")
    assert not run("false", "refs/heads/main")
    assert not run("true", "refs/heads/topic")


def test_sbom_readiness_depends_on_the_gate_and_holds_no_write_power(pr_wf):
    job = pr_wf["jobs"]["sbom-readiness"]
    assert {"gate", "release-pr"} <= needs(job)
    assert "needs.gate.outputs.proceed == 'true'" in job["if"]
    assert "action != 'nothing'" in job["if"]
    assert job["permissions"] == {"contents": "read"}
    assert not env_names(job)
    assert not any("create-github-app-token" in _uses(s) for s in job["steps"])
    text = job_text(job)
    assert "make sbom-generate" in text and "check_sboms.py" in text
    assert any("download-syft" in _uses(s) for s in job["steps"])


@pytest.mark.parametrize(
    ("proceed", "result", "action", "expected"),
    [
        ("true", "success", "open", True),
        ("true", "success", "nothing", False),
        ("false", "success", "open", False),
        ("true", "failure", "open", False),
    ],
)
def test_sbom_readiness_if_rows(pr_wf, proceed, result, action, expected):
    job = pr_wf["jobs"]["sbom-readiness"]
    got = evaluate(
        job["if"],
        needs={
            "gate": {"outputs": {"proceed": proceed}},
            "release-pr": {"result": result, "outputs": {"action": action}},
        },
    )
    assert bool(got) is expected


def test_link_and_failure_jobs_hold_only_issue_write(pr_wf):
    assert pr_wf["jobs"]["link-scan-issue"]["permissions"] == {
        "contents": "read",
        "issues": "write",
    }
    assert pr_wf["jobs"]["report-failure"]["permissions"] == {"contents": "read", "issues": "write"}
    assert "failure()" in pr_wf["jobs"]["report-failure"]["if"]


# ----------------------------------------------------------------------- release-tag
def test_release_tag_triggers_and_concurrency(tag_wf):
    assert set(tag_wf["on"]) == {"push", "workflow_dispatch"}
    assert tag_wf["on"]["push"]["branches"] == ["main"]
    inputs = tag_wf["on"]["workflow_dispatch"]["inputs"]
    assert inputs["sha"]["required"] is True and inputs["dry_run"]["default"] is True
    conc = tag_wf["concurrency"]
    assert "inputs.sha || github.sha" in conc["group"]
    assert conc["cancel-in-progress"] is False


def test_release_tag_job_shape(tag_wf):
    jobs = tag_wf["jobs"]
    assert set(jobs) == {"guard", "tag", "start-publish", "report-failure"}
    assert "approve" not in jobs
    assert needs(jobs["tag"]) == {"guard"}
    assert needs(jobs["start-publish"]) == {"guard", "tag"}
    assert env_names(jobs["tag"]) == {"orb-cicd"}
    assert not env_names(jobs["guard"]) and not env_names(jobs["start-publish"])
    assert jobs["start-publish"]["permissions"] == {"contents": "read", "actions": "write"}
    assert jobs["report-failure"]["permissions"] == {"contents": "read", "issues": "write"}


def test_release_tag_no_bare_github_sha_in_release_jobs(tag_wf):
    for name in ("guard", "tag", "start-publish"):
        job = tag_wf["jobs"][name]
        text = str(job)
        for hit in re.finditer(r"github\.sha", text):
            prefix = text[max(0, hit.start() - 14) : hit.start()]
            assert prefix.endswith("inputs.sha || "), f"{name}: bare github.sha"


def test_release_tag_guard_calls_the_guard_script(tag_wf):
    guard = tag_wf["jobs"]["guard"]
    text = job_text(guard)
    assert "release_guard.py guard" in text and "--recovery" in text and "--before" in text
    assert guard["permissions"] == {
        "contents": "read",
        "pull-requests": "read",
        "checks": "read",
        "actions": "read",
    }


def test_release_tag_creates_tags_and_release_with_the_app_token(tag_wf):
    tag = tag_wf["jobs"]["tag"]
    mint = next(s for s in tag["steps"] if "create-github-app-token" in _uses(s))
    assert {k for k in mint["with"] if k.startswith("permission-")} == {"permission-contents"}
    assert mint["with"]["permission-contents"] == "write"
    text = job_text(tag)
    assert "release_guard.py ensure-tags" in text
    assert "--verify-tag" in text and "--target" not in text
    assert "--prerelease --latest=false" in text
    assert not any(
        "checkout" in _uses(s) and "sparse-checkout" not in s.get("with", {}) for s in tag["steps"]
    )
    assert "git push" not in text


def test_release_tag_dispatch_runs_only_for_real_recovery(tag_wf):
    cond = tag_wf["jobs"]["tag"]["if"]

    def run(event: str, dry: object, release: str = "true") -> bool:
        return bool(
            evaluate(
                cond,
                needs={"guard": {"outputs": {"release": release}}},
                github={"event_name": event},
                inputs={"dry_run": dry},
            )
        )

    assert run("push", "")
    assert run("workflow_dispatch", False)
    assert not run("workflow_dispatch", True)
    assert not run("push", "", release="false")


def test_start_publish_dispatches_from_main_with_version_and_sha(tag_wf):
    text = job_text(tag_wf["jobs"]["start-publish"])
    assert "gh workflow run prod-release.yml" in text and "--ref main" in text
    assert "-f version=" in text and "-f sha=" in text
    assert "before" in text and ".id > $before" in text


# ----------------------------------------------------------------------- release-watch
def test_release_watch_triggers_and_inputs(watch_wf):
    assert set(watch_wf["on"]) == {"schedule", "workflow_run", "workflow_dispatch"}
    assert watch_wf["on"]["workflow_run"]["workflows"] == [
        "Release PR",
        "Release Tag",
        "Release Pipeline",
    ]
    assert len(watch_wf["on"]["workflow_dispatch"]["inputs"]) <= 10
    assert watch_wf["on"]["schedule"][0]["cron"] == "17 14 * * *"


def test_release_verify_job_scope_and_conditions(watch_wf):
    job = watch_wf["jobs"]["release-verify"]
    assert job["permissions"] == {
        "contents": "read",
        "actions": "read",
        "issues": "write",
        "packages": "read",
        "attestations": "read",
    }
    assert not env_names(job)
    condition = str(job["if"])
    for needle in (
        "head_branch == 'main'",
        ".github/workflows/prod-release.yml",
        "'workflow_dispatch'",
        "conclusion == 'success'",
    ):
        assert needle in condition
    assert any("cosign-installer" in _uses(s) for s in job["steps"])


def test_release_watch_uses_no_secrets_beyond_the_workflow_token(watch_wf):
    text = (WORKFLOWS / "release-watch.yml").read_text()
    assert set(re.findall(r"secrets\.(\w+)", text)) == {"GITHUB_TOKEN"}


# ----------------------------------------------------------------------- docs and pages
def test_docs_has_the_only_pages_deployer():
    deployers = [
        (name, job_name)
        for name, wf in all_workflows().items()
        for job_name, job in wf["jobs"].items()
        if any("deploy-pages" in _uses(s) for s in job.get("steps", []))
    ]
    assert deployers == [("docs.yml", "deploy")]
    uploaders = [
        name
        for name, wf in all_workflows().items()
        for job in wf["jobs"].values()
        if any("upload-pages-artifact" in _uses(s) for s in job.get("steps", []))
    ]
    assert uploaders == ["docs.yml"]


def test_docs_deploy_step_order_and_permissions():
    deploy = workflow("docs.yml")["jobs"]["deploy"]
    kinds = []
    for step in deploy["steps"]:
        uses, run = _uses(step), step_text(step)
        if "checkout" in uses:
            kinds.append("checkout")
        elif "export_pages.sh" in run:
            kinds.append("export")
        elif "upload-pages-artifact" in uses:
            kinds.append("upload")
        elif "deploy-pages" in uses:
            kinds.append("deploy")
    assert kinds == ["checkout", "export", "upload", "deploy"]
    assert deploy["permissions"] == {"contents": "read", "pages": "write", "id-token": "write"}
    assert env_names(deploy) == {"github-pages"}
    assert not any(
        "download-artifact" in _uses(s)
        for wf in ("docs.yml", "prod-release.yml")
        for j in workflow(wf)["jobs"].values()
        for s in j.get("steps", [])
        if "site" in str(s.get("with", {}))
    )


@pytest.mark.parametrize(
    ("ref", "group"),
    [
        ("refs/heads/main", "pages"),
        ("refs/pull/7/merge", "docs-refs/pull/7/merge"),
        ("refs/heads/feature", "docs-refs/heads/feature"),
    ],
)
def test_docs_concurrency_group_by_ref_class(ref, group):
    wf = workflow("docs.yml")
    assert evaluate(wf["concurrency"]["group"], github={"ref": ref}) == group
    assert wf["concurrency"]["cancel-in-progress"] is False


def test_pages_group_is_unique_to_docs():
    for name, wf in all_workflows().items():
        if name == "docs.yml":
            continue
        group = str((wf.get("concurrency") or {}).get("group", ""))
        assert group != "pages", name


def test_deploy_runs_when_publish_is_skipped():
    deploy = workflow("docs.yml")["jobs"]["deploy"]
    base = {"github": {"ref": "refs/heads/main"}}
    for result in ("success", "skipped"):
        assert evaluate(deploy["if"], needs={"publish": {"result": result}}, **base)
    assert not evaluate(deploy["if"], needs={"publish": {"result": "failure"}}, **base)
    assert not evaluate(
        deploy["if"], needs={"publish": {"result": "success"}}, github={"ref": "refs/pull/1/merge"}
    )


def test_docs_publish_jobs_mint_the_token_after_the_installs():
    for wf_name, job_name in (("docs.yml", "publish"), ("prod-release.yml", "prod-docs-publish")):
        job = workflow(wf_name)["jobs"][job_name]
        assert env_names(job) == {"orb-cicd"}
        assert job["permissions"] == {"contents": "read"}
        steps = job["steps"]
        mint = next(i for i, s in enumerate(steps) if "create-github-app-token" in _uses(s))
        install = max(i for i, s in enumerate(steps) if "setup-uv-cached" in _uses(s))
        deploy = next(i for i, s in enumerate(steps) if "mike_deploy.sh" in step_text(s))
        assert install < mint < deploy
        assert steps[mint]["with"]["permission-contents"] == "write"
        assert all(
            s["with"].get("persist-credentials") is False for s in steps if "checkout" in _uses(s)
        )


def test_no_docs_job_has_contents_write():
    for wf_name, jobs in (
        ("docs.yml", None),
        ("prod-release.yml", {"prod-docs-publish", "prod-docs"}),
    ):
        wf = workflow(wf_name)
        assert effective_permissions(wf, {}).get("contents") != "write"
        for name, job in wf["jobs"].items():
            if jobs is None or name in jobs:
                assert job.get("permissions", {}).get("contents") != "write", f"{wf_name}:{name}"


def test_only_the_publishing_jobs_hold_the_app_environment_in_docs_and_prod_release():
    for wf_name, expected in (
        ("docs.yml", {"publish"}),
        ("prod-release.yml", {"prod-docs-publish"}),
    ):
        got = {n for n, j in workflow(wf_name)["jobs"].items() if "orb-cicd" in env_names(j)}
        assert got == expected


def test_prod_docs_dispatches_pages_only_without_an_environment():
    job = workflow("prod-release.yml")["jobs"]["prod-docs"]
    assert not env_names(job)
    assert job["permissions"] == {"contents": "read", "actions": "write"}
    assert needs(job) == {"config", "prod-docs-publish"}
    text = job_text(job)
    assert "gh workflow run docs.yml" in text and "pages_only=true" in text
    assert "verify_release.py docs" in text


def test_uv_runs_in_release_workflows_are_frozen():
    for name in (
        "docs.yml",
        "prod-release.yml",
        "release-pr.yml",
        "release-tag.yml",
        "release-watch.yml",
    ):
        for job in workflow(name)["jobs"].values():
            for line in job_text(job).splitlines():
                if re.search(r"\buv (run|sync|lock)\b", line):
                    assert "--frozen" in line, f"{name}: {line}"
    assert "uv run --frozen --no-sync mike" in (ROOT / "dev-tools/docs/mike_deploy.sh").read_text()


def test_no_workflow_writes_git_extraheader_config():
    for name, wf in all_workflows().items():
        for job in wf["jobs"].values():
            assert "extraheader" not in job_text(job), name


ENVIRONMENT_ALLOW_LIST = {
    "prod-release.yml": {"pypi", "sdk-bootstrap", "orb-cicd"},
    "reusable-sdk-publish.yml": {"npmjs", "nuget", "maven-central"},
    "docs.yml": {"github-pages", "orb-cicd"},
    "release-pr.yml": {"orb-cicd"},
    "release-tag.yml": {"orb-cicd"},
    "dev-pypi.yml": {"testpypi"},
}
PUBLISH_ENVIRONMENTS = {
    "pypi",
    "npmjs",
    "nuget",
    "maven-central",
    "github-pages",
    "testpypi",
    "sdk-bootstrap",
}


def test_environment_names_are_allow_listed_per_file():
    for name, wf in all_workflows().items():
        used = set()
        for job in wf["jobs"].values():
            for env in env_names(job):
                if "${{" in env:
                    used |= set(re.findall(r"'([a-z][a-z-]+)'", env)) & (
                        PUBLISH_ENVIRONMENTS | {"orb-cicd"}
                    )
                else:
                    used.add(env)
        allowed = ENVIRONMENT_ALLOW_LIST.get(name)
        if allowed is None:
            assert not used & PUBLISH_ENVIRONMENTS, f"{name} names a publish environment: {used}"
        else:
            assert used <= allowed, f"{name}: {used - allowed}"


# ----------------------------------------------------------------------- ownership and wording
def _codeowner(path: str, lines: list[tuple[str, list[str]]]) -> list[str]:
    owners: list[str] = []
    for pattern, who in lines:
        if pattern.endswith("/"):
            hit = path.startswith(pattern.lstrip("/"))
        else:
            hit = path == pattern.lstrip("/")
        if pattern == "*" or hit:
            owners = who
    return owners


def test_codeowners_release_paths_are_maintainers_only():
    lines = []
    for raw in (ROOT / ".github" / "CODEOWNERS").read_text().splitlines():
        raw = raw.strip()
        if raw and not raw.startswith("#"):
            pattern, *who = raw.split()
            lines.append((pattern, who))
    maintainers = ["@finos/open-resource-broker-maintainers"]
    paths = [
        ".github/CODEOWNERS",
        ".github/workflows/release-pr.yml",
        ".github/workflows/release-tag.yml",
        ".github/workflows/prod-release.yml",
        ".github/workflows/release-watch.yml",
        ".github/workflows/reusable-sdk-publish.yml",
        ".github/actions/get-config/action.yml",
        "dev-tools/release/release_guard.py",
        "dev-tools/release/release_decision.py",
    ]
    for path in paths:
        assert _codeowner(path, lines) == maintainers, path
    # Everything else keeps the shared ownership.
    assert len(_codeowner(".github/workflows/docs.yml", lines)) == 2
    assert len(_codeowner("src/orb/__init__.py", lines)) == 2


def test_release_docs_claim_wording():
    text = (ROOT / "docs/root/developer_guide/releases.md").read_text()
    assert "New tags, and so releases for new versions, are App-only" in text
    assert (
        "PyPI, npm, Maven Central, NuGet, the docs branch and the Go tags need the main-ref pipeline"
        in text
    )
    assert (
        "GHCR images, the Helm chart, GitHub Packages and release assets are detective only" in text
    )
    for tag in ("v0.2.0", "v0.2.1", "v0.2.2", "v0.2.3"):
        assert tag in text
    for banned in (
        "nothing publishes around",
        "creating GitHub releases requires",
        "release creation is restricted",
        "accept deployments from main only",
    ):
        assert banned not in text, banned
    # Only the chart is pinned to a tag ref; everything else verifies against main.
    refs = [line for line in text.splitlines() if "refs/tags/" in line]
    assert all("Helm" in line or "chart" in line or "`release-tags`" in line for line in refs), refs
    assert "git describe" in text


def test_pypi_setup_does_not_publish_through_a_release_event():
    text = (ROOT / "docs/root/deployment/pypi-setup.md").read_text()
    assert "gh release create" not in text
    assert "release event" not in text.lower()
    assert "Optionally add protection rules" not in text
    assert "Creating a GitHub release" not in text
    assert "release pull request" in text


def test_jobs_running_verify_release_check_out_the_files_it_reads():
    source = (ROOT / "dev-tools/release/verify_release.py").read_text()
    read_from_checkout = re.findall(r'Path\("([\w./-]+)"\)\.read_text', source)
    assert "docs/mkdocs.yml" in read_from_checkout
    checked = 0
    for name, wf in all_workflows().items():
        for job_id, job in wf["jobs"].items():
            steps = job.get("steps", [])
            if not any("verify_release.py" in step_text(s) for s in steps):
                continue
            for step in steps:
                sparse = step.get("with", {}).get("sparse-checkout")
                if "checkout" not in _uses(step) or not sparse:
                    continue
                entries = [e.strip().rstrip("/") for e in str(sparse).split("\n") if e.strip()]
                for rel in read_from_checkout:
                    covered = any(rel == e or rel.startswith(e + "/") for e in entries)
                    assert covered, f"{name}:{job_id} sparse-checkout misses {rel}"
                checked += 1
    assert checked
