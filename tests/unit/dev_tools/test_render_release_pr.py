"""The release pull request description: placeholders, requester, bump reason and the size limit."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest
import render_release_pr as rr  # type: ignore[import]
from release_common import Red  # type: ignore[import]

ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = ROOT / ".github" / "PULL_REQUEST_TEMPLATE" / "release.md"
SCRIPT = ROOT / "dev-tools" / "release" / "render_release_pr.py"
LEFTOVER = re.compile(r"\{\{\w+\}\}")

CHANGELOG = """# Changelog

<!-- insertion marker -->

## v1.12.0 (2027-01-04)

### Features

- Add a thing with `code`, $HOME, "quotes" and {{version}} ([`abc`](https://x/abc))

### Bug Fixes

- Fix a thing ([`def`](https://x/def))

## v1.11.0 (2026-11-27)

### Bug Fixes

- old
"""


def values(**over: str) -> dict[str, str]:
    base = {
        "version": "1.12.0",
        "previous": "1.11.0",
        "level_reason": rr.bump_reason("1.12.0", "1.11.0"),
        "requester": rr.requester_text("manual:fgogolli"),
        "requester_note": rr.requester_note("manual:fgogolli"),
        "changelog": "- entry\n",
        "changelog_link": "https://github.com/o/r/blob/b/CHANGELOG.md",
    }
    return {**base, **over}


def run(tmp_path: Path, requester: str, **extra: str) -> str:
    log = tmp_path / "CHANGELOG.md"
    log.write_text(CHANGELOG, encoding="utf-8")
    out = tmp_path / "body.md"
    args = {"version": "1.12.0", "previous": "1.11.0", "requester": requester, **extra}
    cmd = [sys.executable, "-I", str(SCRIPT), "--template", str(TEMPLATE), "--changelog", str(log)]
    cmd += ["--repo", "o/r", "--out", str(out)]
    for k, v in args.items():
        cmd += [f"--{k}", v]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    return out.read_text(encoding="utf-8")


def test_placeholders_filled_and_none_left(tmp_path):
    body = run(tmp_path, "manual:fgogolli")
    assert not LEFTOVER.search(body.replace("{{version}} (", ""))  # only the changelog's own text
    assert "Release v1.12.0 of ORB. Previous release: v1.11.0." in body
    assert "minor: new features since v1.11.0" in body
    assert "- Fix a thing" in body and "## v1.12.0" not in body


def test_template_placeholders_all_known():
    names = set(rr.PLACEHOLDER_RE.findall(TEMPLATE.read_text(encoding="utf-8")))
    assert names == set(values()) - {"changelog_link"}


def test_special_characters_preserved_and_not_expanded(tmp_path):
    body = run(tmp_path, "schedule")
    assert 'with `code`, $HOME, "quotes" and {{version}} (' in body


@pytest.mark.parametrize(
    ("value", "text", "note"),
    [
        ("schedule", "the monthly schedule", "names no person"),
        ("scan", "the weekly image scan", "names no person"),
        ("manual:fgogolli", "@fgogolli", "@fgogolli requested this release, so their approval"),
        ("manual:some-app[bot]", "@some-app[bot]", "@some-app[bot] requested"),
        ("manual:a`b c", "`manual:ab c`", "names no person"),
    ],
)
def test_requester(value, text, note):
    assert rr.requester_text(value) == text
    assert note in rr.requester_note(value)


@pytest.mark.parametrize(
    ("version", "previous", "force", "origin", "expect"),
    [
        ("2.0.0", "1.11.0", "auto", "manual", "major: breaking changes since v1.11.0"),
        ("1.12.0", "1.11.0", "auto", "manual", "minor: new features since v1.11.0"),
        ("1.11.1", "1.11.0", "auto", "manual", "patch: fixes and maintenance since v1.11.0"),
        ("1.11.1", "1.11.0", "auto", "scan", "weekly image scan"),
        ("1.12.0", "1.11.0", "minor", "manual", "minor: requested with force level `minor`"),
        ("1.12.0-rc.1", "1.11.0", "prerelease", "manual", "pre-release of 1.12.0"),
    ],
)
def test_bump_reason(version, previous, force, origin, expect):
    assert expect in rr.bump_reason(version, previous, force, origin)


def test_truncation_at_entry_boundary_with_link():
    entries = "\n\n".join(f"- entry number {i} " + "x" * 80 for i in range(2000)) + "\n"
    body = rr.render(TEMPLATE.read_text(encoding="utf-8"), values(changelog=entries))
    assert len(body) <= rr.BODY_LIMIT
    assert "truncated; the full list is at https://github.com/o/r/blob/b/CHANGELOG.md" in body
    kept = body.split("## Files changed")[0]
    assert re.search(r"x{80}\n\n\.\.\. truncated", kept)  # the last kept entry is whole
    assert "## Reviewers" in body and not LEFTOVER.search(body)


def test_small_changelog_untouched():
    body = rr.render(TEMPLATE.read_text(encoding="utf-8"), values())
    assert "truncated" not in body and "- entry\n" in body


def test_truncation_closes_open_code_fence():
    text = "- a\n\n```\ncode\n\nmore\n\n" + "- b\n\n" * 20
    note = len("\n\n... truncated; the full list is at L\n")
    cut = rr.cut_section(text, note + 19, "L")
    assert "code\n```" in cut and cut.count("```") % 2 == 0 and "- b" not in cut


def test_missing_value_fails():
    with pytest.raises(Red, match="requester_note"):
        rr.render("{{requester_note}}", {"changelog": "", "changelog_link": ""})


def test_unknown_version_section_fails(tmp_path):
    log = tmp_path / "c.md"
    log.write_text(CHANGELOG, encoding="utf-8")
    rc = rr.main(
        ["--template", str(TEMPLATE), "--changelog", str(log), "--version", "9.9.9"]
        + ["--previous", "1.11.0", "--requester", "schedule", "--repo", "o/r"]
        + ["--out", str(tmp_path / "o.md")]
    )
    assert rc == 1


@pytest.mark.parametrize(
    ("raw", "safe"),
    [
        ("fixes #12", "fixes `#12`"),
        ("Closes: #3", "Closes: `#3`"),
        ("resolved org/repo#7", "resolved `org/repo#7`"),
        ("closed https://github.com/o/r/issues/9", "closed `https://github.com/o/r/issues/9`"),
        ("thanks @someone and @org/team", "thanks `@someone` and `@org/team`"),
        ("mail a@b.com", "mail a@b.com"),
        ("see #12 and the fix for it", "see #12 and the fix for it"),
    ],
)
def test_neutralise(raw, safe):
    assert rr.neutralise(raw) == safe


def test_changelog_made_inert_but_requester_and_reviewers_still_notify():
    entries = "- Fix a bug, fixes #12 (thanks @someone)\n"
    body = rr.render(TEMPLATE.read_text(encoding="utf-8"), values(changelog=entries))
    assert "fixes `#12` (thanks `@someone`)" in body
    assert "- **Requested by:** @fgogolli" in body
    assert "@fgogolli requested this release" in body
    assert body.rstrip().endswith("@finos/open-resource-broker-maintainers")


def test_cut_section_without_room_for_the_note_fails():
    with pytest.raises(Red, match="no room"):
        rr.cut_section("x" * 100, 10, "L")
    with pytest.raises(Red, match="no room"):
        rr.render("{{changelog}}{{changelog_link}}", values(changelog="x" * 100), limit=5)


@pytest.mark.parametrize(
    ("raw", "safe"),
    [
        ("Fixes:#1", "Fixes:`#1`"),
        ("Fixes#1", "Fixes`#1`"),
        ("fixes GH-4", "fixes `GH-4`"),
        ("closes: GH-4", "closes: `GH-4`"),
        ("fixes [#1](https://x/1)", "fixes [`#1`](https://x/1)"),
        ("resolves [org/r#2](https://x/2)", "resolves [`org/r#2`](https://x/2)"),
        ("prefix#1 and suffixes #2", "prefix#1 and suffixes #2"),
    ],
)
def test_neutralise_keyword_forms(raw, safe):
    assert rr.neutralise(raw) == safe


@pytest.mark.parametrize(
    "text",
    [
        "- see `fixes #1` and `@someone` here\n",
        "- ``closes #2 `x` @a``\n",
        "```\nfixes #1\n@someone\n```\n",
        "```sh\nfixes #1\n",
    ],
)
def test_code_is_left_byte_identical(text):
    assert rr.neutralise(text) == text


def test_text_around_code_is_still_neutralised():
    raw = "- fixes #1 `fixes #2` @a\n\n```\nfixes #3\n```\n\nand closes #4 @b\n"
    want = "- fixes `#1` `fixes #2` `@a`\n\n```\nfixes #3\n```\n\nand closes `#4` `@b`\n"
    assert rr.neutralise(raw) == want


@pytest.mark.parametrize(
    ("raw", "safe"),
    [
        ("\\`fixes #1\\`", "\\`fixes `#1`\\`"),
        ("\\`fixes #1`", "\\`fixes `#1``"),
        ("\\`@bob\\` and `fixes #2`", "\\``@bob`\\` and `fixes #2`"),
    ],
)
def test_escaped_backticks_do_not_make_a_code_span(raw, safe):
    assert rr.neutralise(raw) == safe


@pytest.mark.parametrize(
    "text",
    [
        "````\n```\nfixes #1\n```\n````\n",
        "~~~\nfixes #1\n~~~\n",
        "   ```py\nfixes #1\n   ```\n",
        "```\nfixes #1\n```x\nstill fixes #2\n",  # a closer takes no info string
        "````\nfixes #1\n```\nstill fixes #2\n",  # a shorter run does not close
        "~~~\nfixes #1\n```\nstill fixes #2\n",  # a different character does not close
    ],
)
def test_fences_hold_until_a_real_closer(text):
    assert rr.neutralise(text) == text


def test_text_after_the_real_closer_is_neutralised():
    raw = "````\n```\nfixes #1\n```\n````\nfixes #2\n"
    assert rr.neutralise(raw) == "````\n```\nfixes #1\n```\n````\nfixes `#2`\n"


@pytest.mark.parametrize(
    "line",
    [
        "```a`b fixes #1",  # a backtick in the info string: not a fence
        "    ```\n    fixes #1",  # four spaces of indent: not a fence
        "x ```\nfixes #1",  # not at line start
    ],
)
def test_not_a_fence(line):
    assert "`#1`" in rr.neutralise(line)
