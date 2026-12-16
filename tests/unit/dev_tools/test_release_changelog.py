"""CHANGELOG validation, empty-section filling, pre-release folding and body truncation."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import release_changelog as rc  # type: ignore[import]
from release_common import Red  # type: ignore[import]

HEAD = "# Changelog\n\n<!-- insertion marker -->\n"
HIST = "## v1.11.0 (2026-11-27)\n\n### Bug Fixes\n\n- old\n"
SECTION = "## v1.12.0 (2027-01-04)\n\n### Features\n\n- a thing (abc)\n\n### Bug Fixes\n\n- a fix (def)\n\n"


def doc(*sections: str) -> str:
    return HEAD + "".join(sections) + HIST


def test_valid_document():
    assert rc.validate(doc(SECTION), "1.12.0") == []


@pytest.mark.parametrize(
    ("text", "version", "needle"),
    [
        (doc("## v1.12.0 (2027-01-04)\n\n"), "1.12.0", "no entries"),
        (doc("## v1.12.0 (2027-01-04)\n\n### Features\n\n"), "1.12.0", "no entries"),
        (doc(SECTION, SECTION), "1.12.0", "duplicate"),
        (doc(SECTION) + "<!-- insertion marker -->\n", "1.12.0", "exactly one"),
        (doc("## v1.12.0 (2027-01-04)\n\n### Chores\n\n- x\n"), "1.12.0", "not allowed"),
        (
            doc("## v1.11.5 (2026-12-01)\n\n### Features\n\n- x\n\n", SECTION),
            "1.12.0",
            "not the first",
        ),
        (doc(SECTION), "1.13.0", "no section"),
        (
            doc(
                "## v1.12.0 (2027-01-04)\n\n### Features\n\n- x\n\n## v1.12.0-rc.1 (2027-01-01)\n\n### Features\n\n- y\n"
            ),
            "1.12.0",
            "side by side",
        ),
        (doc("## v1.12.0 2027-01-04\n\n### Features\n\n- x\n"), "1.12.0", "malformed"),
        ("# Changelog\n", "1.12.0", "exactly one"),
    ],
)
def test_validate_rejects(text, version, needle):
    problems = rc.validate(text, version)
    assert any(needle in p for p in problems), problems


def test_prerelease_heading_is_valid_and_rc10_is_not_confused():
    text = doc(
        "## v1.12.0-rc.10 (2027-01-04)\n\n### Features\n\n- x\n\n## v1.12.0-rc.2 (2027-01-01)\n\n### Features\n\n- y\n\n"
    )
    assert rc.validate(text, "1.12.0-rc.10") == []


def test_extract_and_strip_section():
    text = doc(SECTION, "## v1.11.0 (2026-11-27)\n\n### Features\n\n- old\n\n")
    assert rc.extract_section(text, "1.12.0") == SECTION.rstrip("\n") + "\n"
    assert "v1.12.0" not in rc.strip_section(text, "1.12.0")
    assert rc.extract_section(text, "9.9.9") is None


def test_ensure_entries_scan_and_maintenance():
    empty = doc("## v1.11.1 (2027-01-04)\n\n")
    subjects = [
        ("a" * 40, "build(deps): bump x"),
        ("b" * 40, "chore: Bump the group"),
        ("c" * 40, "ci(deps): bump y"),
        ("d" * 40, "chore(deps-dev): z"),
        ("e" * 40, "docs: not a dependency"),
    ]
    scan = rc.ensure_entries(empty, "1.11.1", subjects, scan=True, issue="7")
    assert "### Security and Dependency Updates" in scan and "tracked in #7" in scan
    for want in (
        "build(deps): bump x",
        "chore: Bump the group",
        "ci(deps): bump y",
        "chore(deps-dev): z",
    ):
        assert want in scan
    assert "not a dependency" not in scan and rc.validate(scan, "1.11.1") == []
    no_issue = rc.ensure_entries(empty, "1.11.1", [], scan=True)
    assert "tracked in" not in no_issue
    maint = rc.ensure_entries(empty, "1.11.1", subjects, scan=False)
    assert (
        "### Maintenance" in maint
        and "Maintenance release; no user-facing changes." in maint
        and rc.validate(maint, "1.11.1") == []
    )


def test_ensure_entries_leaves_a_filled_section_alone_and_caps_the_list():
    assert rc.ensure_entries(doc(SECTION), "1.12.0", [], scan=True) == doc(SECTION)
    many = [(f"{i:040d}", f"chore(deps): bump p{i}") for i in range(60)]
    out = rc.ensure_entries(doc("## v1.11.1 (2027-01-04)\n\n"), "1.11.1", many, scan=True)
    assert out.count("chore(deps): bump p") == 50 and "- and 10 more" in out
    with pytest.raises(Red):
        rc.ensure_entries(doc(SECTION), "9.9.9", [], scan=True)


def test_fold_prereleases_removes_only_that_base_versions_sections():
    rc1 = "## v1.12.0-rc.1 (2027-01-01)\n\n### Features\n\n- a\n\n"
    rc2 = "## v1.12.0-rc.2 (2027-01-02)\n\n### Bug Fixes\n\n- b\n\n"
    other = "## v1.13.0-rc.1 (2026-12-01)\n\n### Features\n\n- c\n\n"
    stable = "## v1.11.0 (2026-11-27)\n\n### Features\n\n- d\n\n"
    text = doc(SECTION, rc2, rc1, other, stable)
    folded = rc.fold_prereleases(text, "1.12.0")
    assert (
        "v1.12.0-rc" not in folded
        and "v1.13.0-rc.1" in folded
        and "v1.11.0" in folded
        and "v1.12.0 (" in folded
    )
    assert rc.fold_prereleases(folded, "1.12.0") == folded


def test_truncation_links_to_the_full_list():
    body = "\n".join(f"- line {i}" for i in range(40000))
    cut = rc.truncate_body(body, "https://example.test/full")
    assert len(cut) <= rc.BODY_LIMIT and cut.endswith("https://example.test/full\n")
    assert rc.truncate_body("short", "x") == "short"


def test_real_changelog_marker_layout_validates():
    text = (Path(__file__).resolve().parents[3] / "CHANGELOG.md").read_text()
    assert text.count(rc.MARKER) == 1
    assert "## Unreleased" not in text
    assert rc.validate(text) == []


def test_cli_validate_and_extract(tmp_path, capsys):
    f = tmp_path / "CHANGELOG.md"
    f.write_text(doc(SECTION))
    assert rc.main(["validate", "--file", str(f), "--version", "1.12.0"]) == 0
    assert rc.main(["extract", "--file", str(f), "--version", "1.12.0"]) == 0
    assert "### Features" in capsys.readouterr().out
    assert rc.main(["validate", "--file", str(f), "--version", "2.0.0"]) == 1


def test_cli_ensure_entries_reads_git_history(tmp_path):
    def git(*a):
        return subprocess.run(
            ["git", *a], cwd=tmp_path, check=True, capture_output=True, text=True
        ).stdout

    git("init", "-q")
    git("config", "user.email", "a@b.c")
    git("config", "user.name", "t")
    (tmp_path / "x").write_text("1")
    git("add", "-A")
    git("commit", "-qm", "init")
    git("tag", "v1.0.0")
    (tmp_path / "x").write_text("2")
    git("commit", "-qam", "build(deps): bump foo")
    f = tmp_path / "CHANGELOG.md"
    f.write_text(doc("## v1.0.1 (2027-01-04)\n\n"))
    import os

    cwd = os.getcwd()
    os.chdir(tmp_path)
    try:
        assert (
            rc.main(
                [
                    "ensure-entries",
                    "--file",
                    str(f),
                    "--version",
                    "1.0.1",
                    "--since",
                    "v1.0.0",
                    "--origin",
                    "scan",
                    "--issue",
                    "3",
                ]
            )
            == 0
        )
    finally:
        os.chdir(cwd)
    assert "build(deps): bump foo" in f.read_text() and rc.validate(f.read_text(), "1.0.1") == []


def test_generated_region_runs_from_the_marker_to_the_end_of_the_file():
    text = HEAD + SECTION + HIST
    assert rc.generated_region(text) == "<!-- insertion marker -->\n" + SECTION + HIST.rstrip("\n")
    assert rc.generated_region(text.replace("old", "edited")) != rc.generated_region(text)
    assert rc.generated_region(text.replace("a thing", "b")) != rc.generated_region(text)
    assert rc.generated_region("# Changelog\n") == ""


def test_extract_stops_at_the_next_version_heading():
    text = HEAD + SECTION + HIST
    assert rc.extract_section(text, "1.12.0") == SECTION.rstrip("\n") + "\n"
    assert rc.extract_section(text, "1.11.0") == HIST
    assert rc.extract_section(text, "1.10.0") is None


def test_no_boundary_heading_is_required():
    text = HEAD + SECTION + HIST
    assert "Earlier" not in text
    assert rc.validate(text, "1.12.0") == []
    assert rc.validate(HEAD + HIST) == []


def test_release_section_inserted_above_the_previous_release_validates():
    base = HEAD + HIST
    stamped = base.replace(rc.MARKER + "\n", rc.MARKER + "\n\n" + SECTION, 1)
    assert rc.validate(stamped, "1.12.0") == []
    assert rc.extract_section(stamped, "1.12.0") == SECTION.rstrip("\n") + "\n"
    assert rc.strip_section(stamped, "1.12.0").replace("\n\n", "\n") == base.replace("\n\n", "\n")


def _frozen(tmp_path, base_text, head_text):
    base = tmp_path / "base.md"
    head = tmp_path / "head.md"
    base.write_text(base_text)
    head.write_text(head_text)
    return rc.main(["check-frozen", "--file", str(head), "--base", str(base)])


def test_check_frozen_rejects_an_edit_to_an_old_release_section(tmp_path):
    base = HEAD + SECTION + HIST
    assert _frozen(tmp_path, base, base) == 0
    assert _frozen(tmp_path, base, base.replace("- old", "- rewritten")) == 1
    assert _frozen(tmp_path, base, base.replace("a fix", "a sneaky fix")) == 1
    assert _frozen(tmp_path, base, base + "\n## v0.1.0 (2025-09-04)\n\n- x\n") == 1


def test_check_frozen_allows_text_above_the_marker(tmp_path):
    base = HEAD + SECTION + HIST
    assert _frozen(tmp_path, base, base.replace("# Changelog", "# Release notes")) == 0


def test_check_frozen_allows_the_change_that_introduces_the_release_sections(tmp_path):
    base = "# Changelog\n\n<!-- insertion marker -->\n## Unreleased\n\n- old\n"
    assert _frozen(tmp_path, base, HEAD + SECTION + HIST) == 0
    # once the base has a release section, dropping the marker is an edit of it
    assert _frozen(tmp_path, HEAD + HIST, "# Changelog\n\n" + HIST) == 1
