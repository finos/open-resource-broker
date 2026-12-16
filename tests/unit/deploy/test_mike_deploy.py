"""mike_deploy.sh: retry on a lost push race, credential-free mike."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "dev-tools" / "docs" / "mike_deploy.sh"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="bash is not available")

STUB_UV = """#!/bin/sh
echo "$PUSH_AUTH_HEADER|$*" >> "$STUB_LOG"
case "$*" in
  *"mike list"*) echo "dev" ;;
esac
exit 0
"""


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", str(origin))
    work = tmp_path / "work"
    work.mkdir()
    _git(work, "init", "-q", "-b", "main")
    _git(work, "config", "user.email", "t@example.com")
    _git(work, "config", "user.name", "t")
    (work / "a").write_text("a")
    _git(work, "add", "a")
    _git(work, "commit", "-q", "-m", "init")
    _git(work, "remote", "add", "origin", str(origin))
    _git(work, "branch", "gh-pages")
    return work


def _run(repo: Path, tmp_path: Path, *args: str, header: str = "", hook: str = ""):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    uv = bin_dir / "uv"
    uv.write_text(STUB_UV)
    uv.chmod(0o755)
    log = tmp_path / "uv.log"
    if hook:
        hooks = Path(_git(repo, "rev-parse", "--git-dir").strip())
        hooks = (repo / hooks) if not hooks.is_absolute() else hooks
        pre = hooks / "hooks" / "pre-push"
        pre.parent.mkdir(exist_ok=True)
        pre.write_text(hook)
        pre.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "STUB_LOG": str(log),
        "MIKE_RETRY_SLEEP": "0",
        "PUSH_AUTH_HEADER": header,
    }
    env.pop("CI", None)
    env.pop("GITHUB_ACTIONS", None)
    result = subprocess.run(
        ["bash", str(SCRIPT), *args], cwd=repo, env=env, capture_output=True, text=True, check=False
    )
    return result, (log.read_text() if log.exists() else "")


@pytest.mark.unit
def test_release_mode_sets_alias_and_runs_frozen(repo: Path, tmp_path: Path) -> None:
    (repo / "docs" / "site").mkdir(parents=True)
    result, log = _run(repo, tmp_path, "release", "1.7", "--push", header="secret")
    assert result.returncode == 0, result.stderr
    assert "mike deploy" in log
    assert "--update-aliases 1.7 latest" in log
    assert "mike set-default" in log
    assert log.rstrip().endswith("latest")
    # mike never sees the push credential.
    assert "secret" not in log
    assert "--frozen --no-sync" in log


@pytest.mark.unit
def test_release_requires_a_version(repo: Path, tmp_path: Path) -> None:
    result, _ = _run(repo, tmp_path, "release")
    assert result.returncode == 1
    assert "requires a version" in result.stderr


@pytest.mark.unit
def test_unknown_mode_fails(repo: Path, tmp_path: Path) -> None:
    result, _ = _run(repo, tmp_path, "bogus")
    assert result.returncode == 1


@pytest.mark.unit
def test_always_rejected_push_gives_three_attempts(repo: Path, tmp_path: Path) -> None:
    result, log = _run(repo, tmp_path, "dev", "--push", hook="#!/bin/sh\nexit 1\n")
    assert result.returncode == 1
    assert result.stdout.count("Pushing gh-pages to origin (attempt") == 3
    assert "failed after 3 attempts" in result.stderr
    assert log.count("mike deploy") == 3


@pytest.mark.unit
def test_no_push_without_the_flag(repo: Path, tmp_path: Path) -> None:
    result, _ = _run(repo, tmp_path, "dev", hook="#!/bin/sh\nexit 1\n")
    assert "Pushing gh-pages" not in result.stdout
