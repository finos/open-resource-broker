"""Tests for --diff-base scoping in dev-tools/quality/quality_check.py."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "dev-tools" / "quality" / "quality_check.py"

CLEAN = '"""Module."""\n\n\ndef old():\n    """Old."""\n    return 1\n'
BAD_OLD = '"""Module."""\n\n\ndef old():\n    return 1\n'  # missing docstring on line 4


@pytest.fixture(scope="module")
def qc():
    spec = importlib.util.spec_from_file_location("quality_check_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _git(repo, *args):
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "mod.py").write_text(BAD_OLD, encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "base")
    _git(tmp_path, "checkout", "-q", "-b", "topic")
    return tmp_path


def _commit(repo, name, text):
    (repo / name).write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "change")


def _run(repo, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--strict", *args],
        cwd=repo,
        capture_output=True,
        text=True,
    )


def _out(proc):
    return proc.stdout + proc.stderr


def test_finding_on_added_line_blocks(repo):
    _commit(repo, "src/mod.py", BAD_OLD + "\n\ndef new():\n    return 2\n")
    proc = _run(repo, "--diff-base", "main", "--files", "src/mod.py")
    assert proc.returncode == 1
    assert "quality issues found" in _out(proc)


def test_finding_on_untouched_line_is_information_only(repo):
    _commit(repo, "src/mod.py", BAD_OLD + "\n\nVALUE = 1\n")
    proc = _run(repo, "--diff-base", "main", "--files", "src/mod.py")
    assert proc.returncode == 0
    out = _out(proc)
    assert "information only" in out
    assert "src/mod.py" in out
    assert "No quality issues on changed lines" in out


def test_new_file_is_fully_blocking(repo):
    _commit(repo, "src/new.py", BAD_OLD)
    proc = _run(repo, "--diff-base", "main", "--files", "src/new.py")
    assert proc.returncode == 1


def test_pure_deletion_blocks_nothing(repo):
    _commit(repo, "src/mod.py", BAD_OLD.replace("    return 1\n", "    pass\n"))
    _commit(repo, "src/mod.py", BAD_OLD.replace("    return 1\n", ""))
    # the def line (the finding) is untouched; only its body changed or was deleted
    proc = _run(repo, "--diff-base", "main", "--files", "src/mod.py")
    assert proc.returncode == 0


def test_git_failure_fails_closed(repo):
    proc = _run(repo, "--diff-base", "no-such-ref", "--files", "src/mod.py")
    assert proc.returncode == 1


def test_git_failure_for_one_file_fails_closed(qc, repo, monkeypatch):
    monkeypatch.chdir(repo)
    violation = qc.Violation("src/mod.py", 4, "def old():", "Missing docstring")
    monkeypatch.setattr(qc.subprocess, "run", _raise_subprocess_error)
    blocking, info = qc.partition_by_diff([violation], "main")
    assert blocking == [violation]
    assert info == []


def _raise_subprocess_error(*args, **kwargs):
    raise subprocess.CalledProcessError(128, args[0])


def test_without_diff_base_any_finding_fails(repo):
    proc = _run(repo, "--files", "src/mod.py")
    assert proc.returncode == 1


@pytest.mark.parametrize(
    ("diff", "expected"),
    [
        ("@@ -1 +5 @@\n", {5}),
        ("@@ -3,2 +5,0 @@\n", set()),
        ("@@ -3,2 +5,3 @@\n", {5, 6, 7}),
        ("@@ -0,0 +1,2 @@\n@@ -9 +12 @@\n", {1, 2, 12}),
    ],
)
def test_parse_changed_lines(qc, diff, expected):
    assert qc.parse_changed_lines(diff) == expected


def test_ci_target_passes_the_base_ref_and_stays_pull_request_only():
    mk = (SCRIPT.parents[2] / "makefiles" / "ci.mk").read_text(encoding="utf-8")
    block = mk[mk.index("ci-quality-custom-changed:") :].split("\n\n", 1)[0]
    assert '--diff-base "origin/$$GITHUB_BASE_REF"' in block
    assert 'GITHUB_EVENT_NAME" = "pull_request"' in block


def test_unused_import_added_mid_file_blocks(repo):
    text = CLEAN + '\n\ndef other():\n    """Other."""\n    return 2\n'
    _commit(repo, "src/mod.py", text)
    _git(repo, "checkout", "-q", "-b", "next")
    _commit(repo, "src/mod.py", text.replace("def other", "import json\n\n\ndef other"))
    proc = _run(repo, "--diff-base", "topic", "--files", "src/mod.py")
    assert proc.returncode == 1
    assert "Unused imports detected" in _out(proc)
    assert "Line 9: Unused imports" in _out(proc)


def test_import_checker_skips_used_quoted_noqa_and_reexported(qc):
    code = (
        "from __future__ import annotations\n"
        "import os\n"
        "import json  # noqa: F401\n"
        "import sys as sys\n"
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        "    from decimal import Decimal\n"
        "import re\n"
        "def f(x: 'Decimal'):\n"
        "    return os.name\n"
    )
    found = qc.ImportChecker().check_content("src/m.py", code)
    assert [v.line_num for v in found] == [8]
