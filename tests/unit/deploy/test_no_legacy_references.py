"""The retired release commands, files and dependencies stay gone."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
RELEASES_DOC = "docs/root/developer_guide/releases.md"
START = "<!-- legacy-references:start -->"
END = "<!-- legacy-references:end -->"
SELF = "tests/unit/deploy/test_no_legacy_references.py"

TOKENS = [
    "changelog_manager",
    "setup_changelog",
    "changelog_management",
    "changelog-validate",
    "changelog-preview",
    "changelog-generate",
    "changelog-update",
    "changelog-regenerate",
    "changelog-delete",
    "changelog-backfill",
    "changelog-sync-check",
    "changelog-status",
    "changelog-install-deps",
    "changelog-check-deps",
    "release-version",
    "release-backfill",
    "release-notes-preview",
    "release-notes-generate",
    "git-changelog-since",
    "git-unreleased-commits",
    "git-last-release",
    "git-changelog",
    ".git-changelog.toml",
    "release_notes.sh",
    "semantic-release-build",
    "version-bump",
    "version-bump-patch",
    "version-bump-minor",
    "version-bump-major",
    "release-historical",
    "release-analysis",
    "release-alpha-if-needed",
    "release-beta-if-needed",
    "release-rc-if-needed",
    "release-dry-run",
    "promote-alpha",
    "promote-beta",
    "promote-rc",
    "promote-stable",
    "_promote",
    "build_historical",
    "orb-cicd-app-token",
    "release-approval",
    "semantic-release.yml",
    "sdk-go-tag",
]
PATTERNS = [re.compile(rf"(?<![\w-]){re.escape(t)}(?![\w-])") for t in TOKENS]
PATTERNS.append(re.compile(r"\bmake release(-[a-z]+)*\b"))


def _tracked() -> list[str]:
    git = shutil.which("git")
    if git is None:
        pytest.skip("git is not available")
    out = subprocess.run(
        [git, "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    return [f for f in out.split("\0") if f]


def _strip_legacy_region(path: str, text: str) -> str:
    if path != RELEASES_DOC:
        return text
    head, _, rest = text.partition(START)
    _, _, tail = rest.partition(END)
    return head + tail


@pytest.mark.unit
def test_no_tracked_file_names_a_removed_path() -> None:
    hits: list[str] = []
    for path in _tracked():
        if path == "CHANGELOG.md" or path == SELF or path.startswith(".claude/"):
            continue
        file = ROOT / path
        if not file.is_file():
            continue
        try:
            text = file.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        text = _strip_legacy_region(path, text)
        for pattern in PATTERNS:
            for match in pattern.finditer(text):
                hits.append(f"{path}: {match.group(0)}")
    assert not hits, "\n".join(sorted(set(hits)))


@pytest.mark.unit
def test_legacy_region_is_marked_once_and_only_in_the_release_guide() -> None:
    carriers = []
    for path in _tracked():
        file = ROOT / path
        if path == SELF or path.startswith(".claude/") or not file.is_file():
            continue
        try:
            text = file.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        count = text.count(START) + text.count(END)
        if count:
            carriers.append((path, text.count(START), text.count(END)))
    assert carriers == [(RELEASES_DOC, 1, 1)]


@pytest.mark.unit
def test_legacy_region_holds_only_the_removed_name_table() -> None:
    text = (ROOT / RELEASES_DOC).read_text()
    region = text.split(START, 1)[1].split(END, 1)[0]
    for line in region.strip().splitlines():
        assert not line.strip() or line.startswith("|"), line


@pytest.mark.unit
def test_legacy_workflow_and_files_are_gone() -> None:
    assert not (ROOT / ".github/workflows/semantic-release.yml").exists()
    assert not (ROOT / ".github/actions/orb-cicd-app-token").exists()
    assert not (ROOT / "makefiles/changelog.mk").exists()
    assert not (ROOT / "docs/root/developer_guide/changelog_management.md").exists()


@pytest.mark.unit
def test_removed_dependencies_are_absent_from_the_project_and_lock() -> None:
    for name in ("pyproject.toml", "uv.lock"):
        text = (ROOT / name).read_text()
        assert not re.search(r"(?<![\w-])git-changelog(?![\w-])", text), name
        assert not re.search(r'(?m)^name = "semver"', text), name
        assert not re.search(r"(?m)^\s*\"semver[>=<\s\"]", text), name


@pytest.mark.unit
def test_phony_and_makefiles_name_no_removed_target() -> None:
    names = {t for t in TOKENS if not t.endswith((".yml", ".sh", ".toml"))}
    texts = [(ROOT / "Makefile").read_text()]
    texts += [p.read_text() for p in (ROOT / "makefiles").glob("*.mk")]
    for text in texts:
        for name in names:
            assert not re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text), name


@pytest.mark.unit
def test_make_help_names_no_removed_target() -> None:
    make = shutil.which("make")
    if make is None:
        pytest.skip("make is not available")
    result = subprocess.run([make, "help"], cwd=ROOT, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    for pattern in PATTERNS:
        assert not pattern.search(result.stdout), pattern.pattern


@pytest.mark.unit
def test_docs_nav_names_no_removed_page() -> None:
    assert "changelog_management" not in (ROOT / "docs/mkdocs.yml").read_text()
