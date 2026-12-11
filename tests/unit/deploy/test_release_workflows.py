"""Structure of the version-bump PR release flow.

release-pr opens the release PR; release-tag turns its merge into a tag and a
GitHub release. The approval environment must sit only on the job that runs for
release merges, and no job may check out untrusted code under a privileged token.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[3] / ".github" / "workflows"
RELEASE_PR = WORKFLOWS / "release-pr.yml"
RELEASE_TAG = WORKFLOWS / "release-tag.yml"
LEGACY = WORKFLOWS / "semantic-release.yml"

STAMPED_FILES = [
    "pyproject.toml",
    ".project.yml",
    "sdk/go/orb/version.go",
    "sdk/spec/openapi.json",
]


def _load(path: Path) -> dict:
    doc = yaml.safe_load(path.read_text())
    # PyYAML reads the bare key `on` as boolean True.
    doc["on"] = doc.pop(True, doc.get("on"))
    return doc


def _env_names(job: dict) -> set[str]:
    env = job.get("environment")
    if env is None:
        return set()
    return {env} if isinstance(env, str) else {env["name"]}


@pytest.fixture(scope="module")
def pr_wf() -> dict:
    return _load(RELEASE_PR)


@pytest.fixture(scope="module")
def tag_wf() -> dict:
    return _load(RELEASE_TAG)


@pytest.mark.parametrize("path", [RELEASE_PR, RELEASE_TAG])
def test_no_pull_request_trigger_and_no_inline_expressions(path: Path):
    wf = _load(path)
    assert not {"pull_request", "pull_request_target"} & set(wf["on"])
    for job in wf["jobs"].values():
        for step in job["steps"]:
            run = step.get("run", "")
            assert "${{" not in run, f"expression interpolated into shell in {path.name}"


def test_release_pr_is_dispatch_only_from_main(pr_wf: dict):
    assert set(pr_wf["on"]) == {"workflow_dispatch"}
    inputs = pr_wf["on"]["workflow_dispatch"]["inputs"]
    assert inputs["force_level"]["type"] == "choice"
    assert inputs["dry_run"]["type"] == "boolean"
    job = pr_wf["jobs"]["release-pr"]
    assert "refs/heads/main" in job["if"]
    assert _env_names(job) == {"orb-cicd"}
    assert "release-approval" not in str(job)


def test_release_pr_token_is_scoped_and_minted_after_install(pr_wf: dict):
    steps = pr_wf["jobs"]["release-pr"]["steps"]
    mint = next(i for i, s in enumerate(steps) if "create-github-app-token" in s.get("uses", ""))
    sync = next(i for i, s in enumerate(steps) if "uv sync" in s.get("run", ""))
    assert mint > sync
    with_ = steps[mint]["with"]
    assert with_["permission-contents"] == "write"
    assert with_["permission-pull-requests"] == "write"
    assert with_["repositories"]
    assert pr_wf["jobs"]["release-pr"]["permissions"] == {"contents": "read"}


def test_release_pr_stamps_all_files_explicitly(pr_wf: dict):
    steps = {s.get("id"): s for s in pr_wf["jobs"]["release-pr"]["steps"]}
    run = steps["stamp"]["run"]
    for flag in ("--skip-build", "--no-commit", "--no-tag", "--no-push"):
        assert flag in run
    assert "make sdk-go-stamp-version" in run
    for f in STAMPED_FILES:
        assert f in run, f
    add = next(s for s in pr_wf["jobs"]["release-pr"]["steps"] if "git add" in s.get("run", ""))
    for f in STAMPED_FILES:
        assert f in add["run"], f
    assert "CHANGELOG.md" not in run
    assert "--changelog" not in run


def test_release_tag_guard_has_no_environment_and_tag_job_does(tag_wf: dict):
    assert set(tag_wf["on"]) == {"push"}
    assert tag_wf["on"]["push"]["branches"] == ["main"]
    guard, approve, tag = (tag_wf["jobs"][n] for n in ("guard", "approve", "tag"))
    assert not _env_names(guard)
    assert guard["permissions"]["contents"] == "read"
    assert guard["permissions"]["pull-requests"] == "read"
    assert "write" not in guard["permissions"].values()
    assert set(guard["outputs"]) >= {"release", "version"}
    # A job takes one environment: approval and App secrets are separate jobs.
    for job in (approve, tag):
        assert "needs.guard.outputs.release == 'true'" in job["if"]
    assert approve["needs"] == "guard"
    assert _env_names(approve) == {"release-approval"}
    assert set(tag["needs"]) == {"guard", "approve"}
    assert _env_names(tag) == {"orb-cicd"}


def _guard_script(tag_wf: dict) -> str:
    step = next(s for s in tag_wf["jobs"]["guard"]["steps"] if s.get("id") == "check")
    return step["run"]


def test_release_tag_concurrency_is_per_commit(tag_wf: dict):
    group = tag_wf["concurrency"]["group"]
    assert "${{ github.sha }}" in group, "constant group cancels pending release runs"
    assert tag_wf["concurrency"]["cancel-in-progress"] is False


def test_release_pr_installs_from_lockfile(pr_wf: dict):
    steps = pr_wf["jobs"]["release-pr"]["steps"]
    assert any("uv sync --frozen" in s.get("run", "") for s in steps)
    assert "DRY_RUN" not in pr_wf["jobs"]["release-pr"]["env"]


def test_release_pr_version_probe_keeps_stderr_and_handles_empty(pr_wf: dict):
    step = next(s for s in pr_wf["jobs"]["release-pr"]["steps"] if s.get("id") == "next")
    run = step["run"]
    probe = next(line for line in run.splitlines() if "version --print" in line)
    assert "2>" not in probe
    assert '-z "$next"' in run
    assert run.index('-z "$next"') < run.index("Unexpected version output")


def _allowed_files(code: str) -> str:
    m = re.search(r"allowed=\$\(printf(.*?)\| sort\)", code, re.S)
    assert m
    return m.group(1)


def _bash(script: str, cwd: Path, **env: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-c", script], check=False, cwd=cwd, capture_output=True, text=True,
        env={"PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": str(cwd), **env},
    )  # fmt: skip


def _stamp_check_script(pr_wf: dict) -> str:
    """The diff-set check of the stamp step: everything from `changed=` on."""
    run = next(s for s in pr_wf["jobs"]["release-pr"]["steps"] if s.get("id") == "stamp")["run"]
    return "set -euo pipefail\n" + run[run.index("# Compare against HEAD") :]


@pytest.fixture
def stamped_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    setup = (
        "git init -q . && git config user.email a@b.c && git config user.name t && "
        "mkdir -p sdk/go/orb sdk/spec && "
        + " && ".join(f"echo old > {f}" for f in STAMPED_FILES)
        + " && echo old > CHANGELOG.md && git add -A && git commit -qm init"
    )
    assert _bash(setup, repo).returncode == 0
    return repo


def _run_stamp_check(pr_wf: dict, repo: Path, tmp_path: Path) -> subprocess.CompletedProcess:
    out = tmp_path / "out"
    out.touch()
    return _bash(
        _stamp_check_script(pr_wf), repo, RUNNER_TEMP=str(tmp_path), GITHUB_OUTPUT=str(out)
    )


def test_stamp_check_accepts_staged_and_unstaged_changes(pr_wf, stamped_repo, tmp_path):
    # semantic-release stages its files; the make target leaves its own unstaged.
    _bash("echo new > pyproject.toml && echo new > .project.yml && git add pyproject.toml .project.yml"
          " && echo new > sdk/go/orb/version.go && echo new > sdk/spec/openapi.json", stamped_repo)  # fmt: skip
    result = _run_stamp_check(pr_wf, stamped_repo, tmp_path)
    assert result.returncode == 0, result.stderr + result.stdout
    diff = (tmp_path / "release.diff").read_text()
    for f in STAMPED_FILES:
        assert f in diff, f


def test_stamp_check_rejects_missing_or_extra_files(pr_wf, stamped_repo, tmp_path):
    _bash("echo new > pyproject.toml && git add pyproject.toml", stamped_repo)
    assert _run_stamp_check(pr_wf, stamped_repo, tmp_path).returncode != 0
    _bash("echo new > .project.yml sdk/go/orb/version.go; "
          "echo new > sdk/go/orb/version.go; echo new > sdk/spec/openapi.json; echo x > CHANGELOG.md",
          stamped_repo)  # fmt: skip
    assert _run_stamp_check(pr_wf, stamped_repo, tmp_path).returncode != 0


def _guard_code(tag_wf: dict) -> str:
    return "\n".join(
        line for line in _guard_script(tag_wf).splitlines() if not line.lstrip().startswith("#")
    )


@pytest.mark.parametrize(
    ("toml", "expected"),
    [
        ('[project]\nname = "x"\nversion = "1.2.3"\n', "1.2.3"),
        ('[tool.a]\nversion = "9.9.9"\n[project]\nversion = "1.2.30"\n[tool.b]\nversion = "7.7.7"\n', "1.2.30"),
    ],
)  # fmt: skip
def test_guard_pyproject_awk_reads_project_version(tag_wf, tmp_path, toml, expected):
    code = _guard_code(tag_wf)
    awk = re.search(r"\| (awk '[^']*')", code)
    assert awk
    f = tmp_path / "pyproject.toml"
    f.write_text(toml)
    result = _bash(f"{awk.group(1)} < {f}", tmp_path)
    assert result.stdout.strip() == expected


@pytest.mark.parametrize(
    ("subject", "pr"),
    [
        ("Merge pull request #12 from finos/chore/release-next", "12"),
        ("chore(release): v1.2.3 (#45)", "45"),
        ("fix: something unrelated", None),
        ("Merge pull request #x from a/b", None),
    ],
)
def test_guard_subject_regex(tag_wf, tmp_path, subject, pr):
    code = _guard_code(tag_wf)
    cond = re.search(r"if (\[\[ \"\$subject\" =~ \^Merge.*?); then", code)
    assert cond
    script = (
        f'subject="$1"; pr=""; if {cond.group(1)}; then pr="${{BASH_REMATCH[1]}}"; fi; echo "$pr"'
    )
    result = subprocess.run(
        ["bash", "-c", script, "_", subject], check=False, capture_output=True, text=True
    )
    assert result.stdout.strip() == (pr or "")


def test_release_tag_guard_checks(tag_wf: dict):
    guard = tag_wf["jobs"]["guard"]
    script = _guard_script(tag_wf)
    env = guard["env"]
    assert env["RELEASE_BRANCH"] == "chore/release-next"
    assert "RELEASE_BOT" in env
    # Every gate is an executable skip, not text in a comment.
    code = "\n".join(line for line in script.splitlines() if not line.lstrip().startswith("#"))
    for gate in (
        '.head.ref)" == "$RELEASE_BRANCH"',
        '.head.repo.full_name)" == "$(field .base.repo.full_name)"',
        '.user.login)" == "$RELEASE_BOT"',
        '.merge_commit_sha)" == "$SHA"',
        r"^Merge\ pull\ request\ \#",
    ):
        assert gate in code, gate
    assert code.count("skip ") >= 8
    # The check-name loop must iterate over both aggregate checks and skip otherwise.
    loop = re.search(r"for name in (.*?); do\n(.*?)\n\s*done", code, re.S)
    assert loop and '"CI Passed"' in loop.group(1) and '"SDK CI Passed"' in loop.group(1)
    assert "skip" in loop.group(2)
    allowed = _allowed_files(code)
    for f in STAMPED_FILES:
        assert f in allowed, f
    assert "secrets." not in yaml.safe_dump(guard).replace("secrets.GITHUB_TOKEN", "")


def test_release_tag_creates_release_on_merge_sha_with_app_token(tag_wf: dict):
    steps = tag_wf["jobs"]["tag"]["steps"]
    text = yaml.safe_dump(steps)
    assert "gh release create" in text
    assert "--target" in text
    mint = next(s for s in steps if "create-github-app-token" in s.get("uses", ""))
    assert mint["with"]["permission-contents"] == "write"
    assert mint["with"]["permission-pull-requests"] == "read"
    assert not any("checkout" in s.get("uses", "") for s in steps)


def test_actions_are_sha_pinned():
    for path in (RELEASE_PR, RELEASE_TAG):
        for line in path.read_text().splitlines():
            m = re.search(r"uses:\s*(\S+)", line)
            if m and not m.group(1).startswith("./"):
                assert re.search(r"@[0-9a-f]{40}$", m.group(1)), line


def test_legacy_flow_left_in_place():
    legacy = _load(LEGACY)
    assert "workflow_dispatch" in legacy["on"]
    assert {"preview", "approve", "release"} <= set(legacy["jobs"])
