"""The repo's python-semantic-release settings give the intended bump rules and changelog.

Runs the real tool in a throwaway git repository (dummy GitHub-shaped origin, push disabled)
with this repository's own ``[tool.semantic_release]`` tables. The tests skip only when the
tool is absent and ORB_REQUIRE_PSR is unset; CI sets it, so a missing tool is a failure.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import release_changelog as rc  # type: ignore[import]
import release_guard as rg  # type: ignore[import]

ROOT = Path(__file__).resolve().parents[3]
PSR = shutil.which("semantic-release") or str(Path(sys.executable).parent / "semantic-release")
HAVE_PSR = Path(PSR).exists()


def should_skip(have_tool: bool, require: str | None) -> bool:
    """Skip only when the tool is absent and the requirement marker is unset."""
    return not have_tool and not require


if should_skip(HAVE_PSR, os.environ.get("ORB_REQUIRE_PSR")):
    pytest.skip("python-semantic-release is not installed", allow_module_level=True)


def psr_tables() -> str:
    """The repo's [tool.semantic_release*] tables, verbatim."""
    out, keep = [], False
    for line in (ROOT / "pyproject.toml").read_text().splitlines():
        if line.startswith("["):
            keep = line.startswith("[tool.semantic_release")
        if keep:
            out.append(line)
    return "\n".join(out) + "\n"


class Repo:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.git("remote", "add", "origin", "https://github.com/example/example.git")
        self.git("remote", "set-url", "--push", "origin", "DISABLED")
        (path / "pyproject.toml").write_text(
            '[project]\nname = "x"\nversion = "1.0.0"\n\n' + psr_tables()
        )
        (path / ".project.yml").write_text("project:\n  version: 1.0.0\n")
        (path / "CHANGELOG.md").write_text(
            "# Changelog\n\n<!-- insertion marker -->\n## Earlier 1.x releases, hand-written notes\n\nold\n"
        )
        self.git("add", "-A")
        self.git("commit", "-qm", "chore: Initial commit")
        self.git("tag", "v1.0.0")

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=self.path, check=True, capture_output=True, text=True
        ).stdout

    def commit(self, subject: str, body: str = "") -> None:
        n = len(self.git("log", "--format=%h").split())
        (self.path / "f.txt").write_text(f"{n}\n")
        self.git("add", "-A")
        self.git("commit", "-qm", subject if not body else f"{subject}\n\n{body}")

    def psr(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = {**os.environ, "GH_TOKEN": "", "GITHUB_TOKEN": ""}
        return subprocess.run(
            [PSR, *args], cwd=self.path, capture_output=True, text=True, env=env, check=False
        )

    def printed(self, *flags: str) -> str:
        r = self.psr("version", "--print", *flags)
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()

    def stamp(self, *flags: str) -> str:
        r = self.psr(
            "version",
            "--no-commit",
            "--no-tag",
            "--no-push",
            "--no-vcs-release",
            "--skip-build",
            *flags,
        )
        assert r.returncode == 0, r.stderr
        return (self.path / "CHANGELOG.md").read_text()


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path / "r")


@pytest.mark.parametrize(
    "subjects",
    [
        [
            "chore: tidy",
            "docs: x",
            "ci: y",
            "test: z",
            "refactor: r",
            "style: s",
            "build(deps): bump foo",
            "chore(deps): bump bar",
            "not conventional at all",
        ],
    ],
)
def test_non_releasing_types_give_no_bump(repo, subjects):  # (a)
    for s in subjects:
        repo.commit(s)
    assert repo.printed() == "1.0.0"


@pytest.mark.parametrize(
    ("subject", "body", "expected"),
    [
        ("fix: a", "", "1.0.1"),
        ("perf: a", "", "1.0.1"),
        ("feat: a", "", "1.1.0"),
        ("docs!: a", "", "2.0.0"),
        ("feat(api)!: a", "", "2.0.0"),
        ("chore: a", "BREAKING CHANGE: gone", "2.0.0"),
    ],
)
def test_releasing_types(repo, subject, body, expected):  # (b), (c), (d)
    repo.commit("chore: tidy")
    repo.commit(subject, body)
    assert repo.printed() == expected


def test_forced_patch_ignores_pending_commits(repo):  # (e), (f)
    assert repo.printed("--patch") == "1.0.1"  # zero commits since the tag still prints a bump
    repo.commit("feat: a")
    assert repo.printed() == "1.1.0"
    assert repo.printed("--patch") == "1.0.1"


def test_forced_patch_over_excluded_commits_stamps_an_empty_heading_that_ensure_entries_fills(
    repo,
):  # (g)
    repo.commit("build(deps): bump foo")
    repo.commit("chore: tidy")
    text = repo.stamp("--patch")
    section = rc.extract_section(text, "1.0.1")
    assert section is not None and "- " not in section
    assert any("no entries" in p for p in rc.validate(text, "1.0.1"))
    subjects = [
        (s.split()[0], s.split(" ", 1)[1])
        for s in repo.git("log", "v1.0.0..HEAD", "--format=%H %s").splitlines()
    ]
    filled = rc.ensure_entries(text, "1.0.1", subjects, scan=True, issue="12")
    assert rc.validate(filled, "1.0.1") == []
    assert "tracked in #12" in filled and "build(deps): bump foo" in filled
    maint = rc.ensure_entries(text, "1.0.1", subjects, scan=False)
    assert "### Maintenance" in maint and rc.validate(maint, "1.0.1") == []


def test_stamped_section_has_only_release_headings_under_the_marker(repo):  # (h)
    for s in (
        "chore: tidy",
        "docs: x",
        "ci: y",
        "test: z",
        "refactor: r",
        "build: b",
        "fix: repaired thing",
        "feat: new thing",
    ):
        repo.commit(s)
    text = repo.stamp()
    section = rc.extract_section(text, "1.1.0")
    headings = set(re.findall(r"^### (.+)$", section or "", re.M))
    assert headings == {"Bug Fixes", "Features"}
    assert text.index("<!-- insertion marker -->") < text.index("## v1.1.0")
    assert text.count("<!-- insertion marker -->") == 1
    assert rc.validate(text, "1.1.0") == []
    assert (repo.path / "pyproject.toml").read_text().count('version = "1.1.0"') == 1


def test_stamped_changelog_passes_the_release_pr_additions_check(repo):
    """The marker sits directly above the first heading, as in the repo's CHANGELOG.md."""
    repo.commit("feat: new thing")
    base = (repo.path / "CHANGELOG.md").read_text()
    stamped = repo.stamp()
    assert rg.changelog_additions_only(base, stamped, "1.1.0") == []
    assert rg.changelog_additions_only(base, stamped.replace("old", "edited"), "1.1.0")


def test_prerelease_versions(repo):  # (i)
    repo.commit("feat: a")
    assert repo.printed("--as-prerelease") == "1.1.0-rc.1"
    assert repo.printed("--as-prerelease", "--prerelease-token", "alpha") == "1.1.0-alpha.1"
    assert repo.printed("--as-prerelease", "--prerelease-token", "beta") == "1.1.0-beta.1"
    repo.git("tag", "v1.1.0-rc.1")
    repo.commit("fix: b")
    assert repo.printed("--as-prerelease") == "1.1.0-rc.2"


def test_auto_ignores_prerelease_tags_and_promotes(repo):  # (j), (k)
    repo.commit("feat: a")
    repo.git("tag", "v1.1.0-rc.1")
    repo.commit("fix: b")
    assert repo.printed() == "1.1.0"
    repo.git("tag", "v1.1.0-rc.2")
    assert (
        repo.printed("--as-prerelease") == "1.1.0-rc.2"
    )  # nothing new: the tool says already released
    assert repo.printed() == "1.1.0"


def test_stable_stamp_after_prereleases_needs_the_prerelease_tags_removed(repo):  # (l)
    repo.commit("feat: first thing")
    repo.git("tag", "v1.1.0-rc.1")
    repo.commit("fix: second thing")
    repo.git("tag", "v1.1.0-rc.2")
    repo.commit("feat: third thing")
    kept = (rc.extract_section(repo.stamp(), "1.1.0") or "").lower()
    assert "third thing" in kept and "first thing" not in kept
    repo.git("reset", "-q", "--hard", "HEAD")
    repo.git("tag", "-d", "v1.1.0-rc.1", "v1.1.0-rc.2")
    full = (rc.extract_section(repo.stamp(), "1.1.0") or "").lower()
    assert all(w in full for w in ("first thing", "second thing", "third thing"))


def test_prerelease_stamp_covers_only_the_commits_since_the_previous_prerelease(repo):  # (m)
    repo.commit("feat: first thing")
    repo.git("tag", "v1.1.0-rc.1")
    repo.commit("fix: second thing")
    text = repo.stamp("--as-prerelease")
    assert "## v1.1.0-rc.2" in text
    section = (rc.extract_section(text, "1.1.0-rc.2") or "").lower()
    assert "second thing" in section and "first thing" not in section
    assert 'version = "1.1.0-rc.2"' in (repo.path / "pyproject.toml").read_text()


@pytest.mark.parametrize(
    ("have", "require", "skip"),
    [(True, None, False), (False, None, True), (False, "1", False), (True, "1", False)],
)
def test_the_marker_makes_a_missing_tool_a_failure_not_a_skip(have, require, skip):
    assert should_skip(have, require) is skip
