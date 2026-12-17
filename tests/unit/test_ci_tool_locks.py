"""Keep CI tool installs hash-locked.

Tools that run in jobs holding security-events or id-token are installed from
``.github/requirements/*.txt`` with ``--require-hashes``. These tests fail if a
workflow installs a package unlocked (outside a short allow-list of installs
that are unlocked by design) or if a lock file loses its hashes or drifts from
its ``.in`` source.
"""

import fnmatch
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
GITHUB = ROOT / ".github"
REQUIREMENTS = GITHUB / "requirements"

# Installs that are unlocked by design: the wheel under test.
ALLOWED_UNLOCKED = (
    "${WHEEL}",
    "find dist",
)
INSTALL_COMMAND = re.compile(r"^((uv|python3?\s+-m)\s+)?pip\s+install\b")
PIN = re.compile(r"^([A-Za-z0-9_.\-]+)==([^\s\;]+)", re.MULTILINE)
REQUIREMENT = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.\-]*)", re.MULTILINE)


def _normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _run_scripts() -> list[tuple[str, str]]:
    scripts = []
    files = [*(GITHUB / "workflows").glob("*.yml"), *(GITHUB / "actions").glob("*/action.yml")]
    for path in files:
        data = yaml.safe_load(path.read_text())
        jobs = data.get("jobs") or {"action": data.get("runs", {})}
        for job in jobs.values():
            for step in job.get("steps", []):
                if "run" in step:
                    scripts.append((path.name, step["run"]))
    return scripts


def _install_lines() -> list[tuple[str, str]]:
    lines = []
    for name, script in _run_scripts():
        for raw in script.splitlines():
            line = raw.strip()
            if INSTALL_COMMAND.match(line):
                lines.append((name, line))
    return lines


@pytest.mark.unit
@pytest.mark.parametrize(
    "line",
    ["pip install x", "uv pip install x", "python -m pip install x", "python3 -m pip install x"],
)
def test_install_detector_recognises_every_pip_form(line: str) -> None:
    assert INSTALL_COMMAND.match(line)


@pytest.mark.unit
def test_python_dash_m_pip_installs_are_scanned() -> None:
    commands = [line for _, line in _install_lines()]
    assert any(line.startswith("python -m pip install") for line in commands)


@pytest.mark.unit
def test_workflow_pip_installs_are_hash_locked() -> None:
    offenders = [
        f"{name}: {line}"
        for name, line in _install_lines()
        if "--require-hashes" not in line
        and not any(allowed in line for allowed in ALLOWED_UNLOCKED)
    ]
    assert not offenders, offenders


@pytest.mark.unit
def test_hash_locked_installs_use_requirements_files_without_dependency_resolution() -> None:
    locked = [(n, line) for n, line in _install_lines() if "--require-hashes" in line]
    assert {n for n, _ in locked} >= {
        "reusable-security.yml",
        "validate-workflows.yml",
        "security-code.yml",
    }
    for name, line in locked:
        assert "--no-deps" in line, f"{name}: {line}"
        assert re.search(r"-r \.github/requirements/[\w\-]+\.txt", line), f"{name}: {line}"
        assert (ROOT / re.search(r"-r (\S+)", line).group(1)).exists(), f"{name}: {line}"


@pytest.mark.unit
def test_no_pip_self_upgrade_in_package_testing() -> None:
    assert "install --upgrade pip" not in (GITHUB / "workflows" / "package-testing.yml").read_text()


@pytest.mark.unit
@pytest.mark.parametrize("lock", sorted(REQUIREMENTS.glob("*.txt")), ids=lambda p: p.name)
def test_every_locked_requirement_has_hashes(lock: Path) -> None:
    # Join continuation lines, then check each requirement entry.
    text = lock.read_text().replace("\\\n", " ")
    entries = [line for line in text.splitlines() if re.match(r"^[A-Za-z0-9_.\-]+==", line)]
    assert entries
    for entry in entries:
        assert "--hash=sha256:" in entry, entry


@pytest.mark.unit
@pytest.mark.parametrize("source", sorted(REQUIREMENTS.glob("*.in")), ids=lambda p: p.name)
def test_lock_agrees_with_source_pins(source: Path) -> None:
    lock = source.with_suffix(".txt")
    assert lock.exists(), f"missing lock for {source.name}; run dev-tools/ci/update_tool_locks.sh"
    locked = {_normalise(k): v for k, v in PIN.findall(lock.read_text())}
    lines = [line for line in source.read_text().splitlines() if not line.startswith("#")]
    requirements = REQUIREMENT.findall("\n".join(lines))
    assert requirements
    for package in requirements:
        assert _normalise(package) in locked, f"{lock.name} does not lock {package}"
    for package, version in PIN.findall(source.read_text()):
        assert locked.get(_normalise(package)) == version, (
            f"{lock.name} does not pin {package}=={version}"
        )


@pytest.mark.unit
def test_pip_licenses_lock_includes_transitive_dependencies() -> None:
    locked = dict(PIN.findall((REQUIREMENTS / "pip-licenses.txt").read_text()))
    assert {"pip-licenses", "prettytable", "wcwidth"} <= set(locked)


def _workflow_path_filters(name: str) -> tuple[list[str], list[str]]:
    """Return the push ``paths`` and the pull-request ``paths-filter`` patterns."""
    path = GITHUB / "workflows" / name
    data = yaml.safe_load(path.read_text())
    triggers = data.get(True) or data["on"]
    text = path.read_text().split("filters:")[1]
    return triggers["push"]["paths"], re.findall(r"^\s+- '([^']+)'", text, re.MULTILINE)


def _covered(path: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(path, pattern) for pattern in patterns)


@pytest.mark.unit
def test_hashed_tools_run_on_requirements_changes() -> None:
    for name in ("validate-workflows.yml", "security-code.yml"):
        data = yaml.safe_load((GITHUB / "workflows" / name).read_text())
        triggers = data.get(True) or data["on"]
        assert ".github/requirements/**" in triggers["push"]["paths"], name
    # security-code.yml's pull_request path filter lives in the `changes` job.
    assert (
        ".github/requirements/**"
        in (GITHUB / "workflows" / "security-code.yml").read_text().split("filters:")[1]
    )


@pytest.mark.unit
def test_semgrep_project_changes_run_the_security_scan() -> None:
    push, pull_request = _workflow_path_filters("security-code.yml")
    for path in ("dev-tools/ci/semgrep/uv.lock", "dev-tools/ci/semgrep/pyproject.toml"):
        assert _covered(path, push), path
        assert _covered(path, pull_request), path


# Dependabot's uv ecosystem re-runs `uv pip compile` for every requirements file
# it finds in an update directory and in the directory's immediate subdirectories.
# It takes --universal, --generate-hashes and --python-version from the lock
# header and does not replay any other option.
REPLAYED_OPTIONS = ("--universal", "--generate-hashes", "--python-version")
NOT_REPLAYED_OPTIONS = ("--override", "--constraint", "--build-constraint", " -c ")
COMPILE_HEADER = re.compile(r"^#\s+uv pip compile (?P<args>.+)$", re.MULTILINE)


def _dependabot_requirement_dirs() -> list[Path]:
    config = yaml.safe_load((GITHUB / "dependabot.yml").read_text())
    dirs = []
    for update in config["updates"]:
        if update["package-ecosystem"] not in ("pip", "uv"):
            continue
        base = ROOT / update["directory"].lstrip("/")
        dirs.append(base)
        dirs.extend(sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")))
    return dirs


def _compiled_locks() -> list[Path]:
    return sorted(
        lock
        for directory in _dependabot_requirement_dirs()
        for lock in directory.glob("*.txt")
        if COMPILE_HEADER.search(lock.read_text())
    )


def _header_args(lock: Path) -> str:
    return COMPILE_HEADER.search(lock.read_text()).group("args")  # type: ignore[union-attr]


def _lock_id(lock: Path) -> str:
    return str(lock.relative_to(ROOT))


def _require_uv() -> str:
    uv = shutil.which("uv")
    assert uv, "uv is required for the Dependabot replay checks; install uv"
    return uv


def _lock_lines(text: str) -> list[str]:
    """Requirement and hash lines of a lock, without comments."""
    return [
        line.rstrip()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


@pytest.mark.unit
def test_compiled_locks_are_found() -> None:
    names = {p.name for p in _compiled_locks()}
    assert {"build-tools.txt", "requirements.txt"} <= names


@pytest.mark.unit
@pytest.mark.parametrize("lock", _compiled_locks(), ids=_lock_id)
def test_compiled_lock_header_only_uses_options_dependabot_replays(lock: Path) -> None:
    args = f" {_header_args(lock)} "
    for option in REPLAYED_OPTIONS:
        assert option in args, f"{_lock_id(lock)} header lacks {option}"
    for option in NOT_REPLAYED_OPTIONS:
        assert option not in args, (
            f"{_lock_id(lock)} uses {option.strip()}, which Dependabot cannot replay; "
            "make the project a native uv project (pyproject.toml and uv.lock)"
        )


@pytest.mark.unit
@pytest.mark.parametrize("directory", _dependabot_requirement_dirs(), ids=_lock_id)
def test_dependabot_requirement_dirs_have_no_override_files(directory: Path) -> None:
    assert not list(directory.glob("*.override")), (
        f"{_lock_id(directory)} has an override file; Dependabot cannot replay --override"
    )


@pytest.mark.unit
@pytest.mark.parametrize("lock", _compiled_locks(), ids=_lock_id)
def test_dependabot_replay_reproduces_the_lock(lock: Path, tmp_path: Path) -> None:
    """Re-run the compile as Dependabot does and expect the committed lock back.

    The scratch directory is outside the repository so the root ``[tool.uv]``
    settings cannot leak in. The committed lock seeds the output file, so its
    pins are preferences and a newer upstream release does not fail the test.
    A lock that cannot resolve at its own --python-version fails here.
    """
    uv = _require_uv()
    args = _header_args(lock).split()
    source = args[args.index(next(a for a in args if a.endswith(".in")))]
    python_version = args[args.index("--python-version") + 1]
    shutil.copy(lock.parent / source, tmp_path / source)
    shutil.copy(lock, tmp_path / lock.name)
    result = subprocess.run(
        [
            uv,
            "pip",
            "compile",
            "--quiet",
            "--universal",
            "--generate-hashes",
            "--python-version",
            python_version,
            source,
            "-o",
            lock.name,
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"{_lock_id(lock)} does not resolve:\n{result.stderr}"
    assert _lock_lines((tmp_path / lock.name).read_text()) == _lock_lines(lock.read_text()), (
        f"{_lock_id(lock)} differs from a Dependabot-style recompile; "
        "run dev-tools/ci/update_tool_locks.sh"
    )


@pytest.mark.unit
def test_dependabot_tracks_requirements_directory() -> None:
    config = yaml.safe_load((GITHUB / "dependabot.yml").read_text())
    ecosystems = {u.get("directory"): u["package-ecosystem"] for u in config["updates"]}
    for directory in (
        "/.github/requirements",
        "/tests/e2e/microvm/worker",
        "/dev-tools/ci/semgrep",
    ):
        assert ecosystems.get(directory) == "uv", directory


SEMGREP_PROJECT = ROOT / "dev-tools" / "ci" / "semgrep"
SEMGREP_OVERRIDES = (
    "mcp",
    "opentelemetry-api",
    "opentelemetry-sdk",
    "opentelemetry-exporter-otlp-proto-http",
    "opentelemetry-instrumentation-requests",
    "opentelemetry-instrumentation-threading",
    "wcmatch",
)


@pytest.mark.unit
def test_semgrep_project_lock_keeps_its_overrides() -> None:
    lock = (SEMGREP_PROJECT / "uv.lock").read_text()
    manifest = lock.split("[manifest]")[1].split("[[package]]")[0]
    for name in SEMGREP_OVERRIDES:
        assert f'name = "{name}"' in manifest, name
    assert 'name = "semgrep"' in lock


@pytest.mark.unit
def test_semgrep_has_no_requirements_file_left_behind() -> None:
    assert not list(REQUIREMENTS.glob("semgrep.*"))


@pytest.mark.unit
def test_semgrep_installs_from_its_lock_with_the_workflow_interpreter() -> None:
    data = yaml.safe_load((GITHUB / "workflows" / "reusable-security.yml").read_text())
    steps = data["jobs"]["security-scan"]["steps"]
    install = next(s for s in steps if s.get("name") == "Install Semgrep")
    assert "uv sync --locked" in install["run"]
    assert "--frozen" not in install["run"]
    assert "--python" in install["run"]
    assert install["env"]["UV_PYTHON_DOWNLOADS"] == "never"
    assert any(s.get("id") == "semgrep-python" for s in steps)
    text = (GITHUB / "workflows" / "reusable-security.yml").read_text()
    assert "requirements/semgrep" not in text
    assert "pip install semgrep" not in text


@pytest.mark.unit
def test_semgrep_upgrade_is_compared_with_the_base_commit() -> None:
    data = yaml.safe_load((GITHUB / "workflows" / "reusable-security.yml").read_text())
    steps = data["jobs"]["security-scan"]["steps"]
    canary = next(
        s for s in steps if s.get("name") == "Compare Semgrep results with the base commit"
    )
    assert "semgrep_baseline_check.py" in canary["run"]
    assert "uv sync --locked" in canary["run"]
    assert (ROOT / "dev-tools" / "ci" / "semgrep_baseline_check.py").exists()


CSHARP_LOCK_GUARD = ROOT / "dev-tools" / "ci" / "check_csharp_lock_selftest.sh"


@pytest.mark.unit
def test_csharp_lock_guard_accepts_and_rejects_the_right_locks() -> None:
    """Run the guard's own accept/reject cases against the committed lock."""
    assert shutil.which("jq"), "jq is required for the C# lock guard test"
    result = subprocess.run(
        [str(CSHARP_LOCK_GUARD), "--no-restore"], capture_output=True, text=True, cwd=ROOT
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.unit
def test_csharp_restore_is_not_locked_and_ci_runs_the_guard() -> None:
    csproj = ROOT / "sdk/csharp/src/FINOS.OpenResourceBroker/FINOS.OpenResourceBroker.csproj"
    assert "<RestoreLockedMode" not in csproj.read_text()
    assert "<RestorePackagesWithLockFile>true<" in csproj.read_text()
    makefile = (ROOT / "makefiles" / "sdk.mk").read_text()
    assert "sdk-csharp-check-lock:" in makefile
    assert (
        "sdk-csharp-check-lock"
        in makefile.split("sdk-csharp-check-drift:")[1].split("sdk-check-drift:")[0]
    )
    assert "check_csharp_lock_selftest.sh" in (GITHUB / "workflows" / "sdk.yml").read_text()


# The guard runs only where the probe found the version absent, and only on the OIDC path.
NPM_GUARD_IF = (
    "steps.probe.outputs.exists != 'true' && "
    "(matrix.destination != 'github' && inputs.auth-mode != 'token')"
)
GLOBAL_NPM_INSTALL = re.compile(r"\bnpm\s+(install|i|add)\b[^\n]*(\s-g\b|--global\b)")


@pytest.mark.unit
def test_no_global_npm_installs() -> None:
    offenders = [name for name, script in _run_scripts() if GLOBAL_NPM_INSTALL.search(script)]
    assert offenders == []


def _npm_guard_step() -> dict:
    data = yaml.safe_load((GITHUB / "workflows" / "reusable-sdk-publish.yml").read_text())
    steps = [
        step
        for job in data["jobs"].values()
        for step in job.get("steps", [])
        if str(step.get("if", "")) == NPM_GUARD_IF
    ]
    assert len(steps) == 1
    return steps[0]


@pytest.mark.unit
@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
@pytest.mark.parametrize(
    ("reported", "ok"),
    [
        ("11.5.0", False),
        ("11.5.1", True),
        ("11.21.3", True),
        ("12.0.0", True),
        ("10.9.9", False),
        ("", False),
        ("garbage", False),
        ("11.5", False),
        ("11.6.0-beta.1", False),
    ],
)
def test_npm_guard_fails_closed(tmp_path: Path, reported: str, ok: bool) -> None:
    step = _npm_guard_step()
    assert step["if"] == NPM_GUARD_IF
    shim = tmp_path / "npm"
    shim.write_text(f'#!/bin/sh\n[ "$1" = "--version" ] || exit 2\nprintf "%s" "{reported}"\n')
    shim.chmod(0o755)
    # The Actions shell is `bash -e {0}`; a failing `$(npm --version)` must fail the step.
    result = subprocess.run(
        ["bash", "-e", "-c", step["run"]],
        env={"PATH": f"{tmp_path}:/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert (result.returncode == 0) is ok, result.stdout + result.stderr
    if not ok:
        assert "::error::" in result.stdout


@pytest.mark.unit
def test_npm_guard_fails_when_npm_itself_fails(tmp_path: Path) -> None:
    shim = tmp_path / "npm"
    shim.write_text("#!/bin/sh\nexit 1\n")
    shim.chmod(0o755)
    result = subprocess.run(
        ["bash", "-e", "-c", _npm_guard_step()["run"]],
        env={"PATH": f"{tmp_path}:/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0


@pytest.mark.unit
def test_go_sdk_has_no_third_party_requires() -> None:
    # No dependencies means nothing to licence-check; a first `require` must
    # come with a licence step for Go.
    go_mod = (ROOT / "sdk" / "go" / "go.mod").read_text()
    assert not re.search(r"^\s*require\b", go_mod, re.MULTILINE)


@pytest.mark.unit
def test_benchmark_job_gates_pull_requests() -> None:
    data = yaml.safe_load((GITHUB / "workflows" / "ci-tests.yml").read_text())
    job = data["jobs"]["benchmarks"]
    assert "benchmarks" in data["jobs"]["ci-passed"]["needs"]
    assert job["if"] == "github.event_name == 'pull_request'"
    assert "continue-on-error" not in job
    assert job["permissions"] == {"contents": "read"}
    assert job["timeout-minutes"] == 30
    checkout = job["steps"][0]
    assert re.fullmatch(r"actions/checkout@[0-9a-f]{40}", checkout["uses"])
    assert checkout["with"]["persist-credentials"] is False
    restore = next(s for s in job["steps"] if s.get("name") == "Restore pull request code")
    assert restore["if"] == "always()"
    base_run = next(s for s in job["steps"] if s.get("id") == "base_run")
    assert base_run["continue-on-error"] is True


def test_benchmark_rerun_selection_is_written_by_the_comparison() -> None:
    data = yaml.safe_load((GITHUB / "workflows" / "ci-tests.yml").read_text())
    compare = next(s for s in data["jobs"]["benchmarks"]["steps"] if s.get("id") == "compare")
    script = compare["run"]
    assert "--k-out slow-k.txt" in script
    assert "paste" not in script and "sed " not in script
    assert "[ ! -s slow-k.txt ]" in script


def _gate_step() -> dict:
    data = yaml.safe_load((GITHUB / "workflows" / "ci-tests.yml").read_text())
    return next(s for s in data["jobs"]["ci-passed"]["steps"] if "run" in s)


def _run_gate(results: dict[str, str]) -> int:
    step = _gate_step()
    needed = {name: {"result": result} for name, result in results.items()}
    env = {
        "PATH": "/usr/bin:/bin",
        "NEEDED_JOBS": json.dumps(needed),
        "ALLOWED_SKIPS": step["env"]["ALLOWED_SKIPS"],
    }
    return subprocess.run(["bash", "-c", step["run"]], env=env, capture_output=True).returncode


@pytest.mark.unit
@pytest.mark.skipif(shutil.which("jq") is None, reason="jq required")
@pytest.mark.parametrize(
    ("benchmarks", "expected"),
    [("success", 0), ("skipped", 0), ("failure", 1), ("cancelled", 1)],
)
def test_ci_passed_gate_handles_benchmark_results(benchmarks: str, expected: int) -> None:
    assert _run_gate({"config": "success", "benchmarks": benchmarks}) == expected


@pytest.mark.unit
@pytest.mark.skipif(shutil.which("jq") is None, reason="jq required")
def test_release_pr_gate_is_required_and_never_skippable() -> None:
    """The release PR gate sits in CI Passed's needs; a skipped gate fails the aggregate."""
    data = yaml.safe_load((ROOT / ".github" / "workflows" / "ci-tests.yml").read_text())
    assert "release-pr-gate" in data["jobs"]["ci-passed"]["needs"]
    assert "if" not in data["jobs"]["release-pr-gate"]
    assert _run_gate({"config": "success", "release-pr-gate": "success"}) == 0
    assert _run_gate({"config": "success", "release-pr-gate": "skipped"}) == 1
    assert _run_gate({"config": "success", "release-pr-gate": "failure"}) == 1


def test_ci_passed_gate_does_not_allow_other_skips() -> None:
    assert _run_gate({"config": "skipped", "benchmarks": "skipped"}) == 1


# First releases without the published advisories for the TypeScript SDK's
# transitive dependencies; compared as int tuples so 11.0.10 > 11.0.8.
NPM_FLOORS = {"minimatch": (11, 0, 8), "cross-spawn": (7, 1, 0)}


def _version_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("-")[0].split("."))


@pytest.mark.parametrize("package", sorted(NPM_FLOORS))
def test_typescript_sdk_lock_is_at_or_above_advisory_floor(package: str) -> None:
    lock = json.loads((ROOT / "sdk/typescript/package-lock.json").read_text())
    locked = lock["packages"][f"node_modules/{package}"]["version"]
    assert _version_tuple(locked) >= NPM_FLOORS[package]


def test_version_tuple_compares_numerically() -> None:
    assert _version_tuple("11.0.10") > _version_tuple("11.0.8")


def test_uv_conflicts_block_stays_removed() -> None:
    """The `ui` extra and the `ci`/`dev` groups resolve together.

    The old ``[tool.uv].conflicts`` block cited semgrep capping click<8.2, but
    semgrep is in no dependency group and nothing else caps click below the
    8.2 that reflex needs.
    """
    text = (ROOT / "pyproject.toml").read_text()
    assert "conflicts" not in text.split("[tool.uv]", 1)[1].split("\n[", 1)[0]
    assert "conflicts" not in (ROOT / "uv.lock").read_text().split("[[package]]", 1)[0]


def test_src_does_not_import_filelock() -> None:
    """filelock stays a dev-only transitive dependency (its newer releases need Python 3.11)."""
    offenders = [
        str(path.relative_to(ROOT))
        for path in (ROOT / "src").rglob("*.py")
        if re.search(r"^\s*(import|from)\s+filelock\b", path.read_text(), re.MULTILINE)
    ]
    assert offenders == []


@pytest.mark.parametrize(
    "path",
    [
        GITHUB / "workflows" / "dev-pypi.yml",
        GITHUB / "actions" / "build-release-wheel" / "action.yml",
    ],
    ids=lambda p: p.name,
)
def test_spa_web_cache_key_does_not_hash_uv_lock(path: Path) -> None:
    """The frontend cache keys on bun.lock/package.json and the reflex version, so a Python lock change does not evict it."""
    keys = re.findall(r"key:\s*(spa-web-.*)", path.read_text())
    assert keys
    assert all("uv.lock" not in key for key in keys)
    assert all("bun.lock" in key for key in keys)
