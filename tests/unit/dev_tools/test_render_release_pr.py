"""The release pull request description: placeholders, requester, bump reason and the size limit."""

from __future__ import annotations

import html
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


def test_cut_section_without_room_for_the_note_fails():
    with pytest.raises(Red, match="no room"):
        rr.cut_section("x" * 100, 10, "L")
    with pytest.raises(Red, match="no room"):
        rr.render("{{changelog}}{{changelog_link}}", values(changelog="x" * 100), limit=5)


Z = "\u200b"
RAW_REF = re.compile(r"#\d|GH-\d|/issues/\d|/pull/\d|@[A-Za-z0-9]", re.I)


@pytest.mark.parametrize(
    ("raw", "safe"),
    [
        ("fixes #12", f"fixes #{Z}12"),
        ("resolved org/repo#7", f"resolved org/repo#{Z}7"),
        ("fixes gh-4 and GH-5", f"fixes gh-{Z}4 and GH-{Z}5"),
        ("https://github.com/o/r/issues/9", f"https://github.com/o/r/issues/{Z}9"),
        ("https://github.com/o/r/pull/9", f"https://github.com/o/r/pull/{Z}9"),
        ("thanks @someone and @org/team", f"thanks @{Z}someone and @{Z}org/team"),
        ("mail a@b.com", f"mail a@{Z}b.com"),
        ("`fixes #1` `@bob`", f"`fixes #{Z}1` `@{Z}bob`"),
        ("&#64;bob &commat;x", f"&{Z}#{Z}64;bob &{Z}commat;x"),
        ("a #tag, @ alone, # 5, R&D, a & b", f"a #tag, @ alone, # 5, R&{Z}D, a & b"),
    ],
)
def test_neutralise(raw, safe):
    assert rr.neutralise(raw) == safe
    assert rr.neutralise(safe) == safe  # idempotent


BYPASS_PROBES = [
    "&#64;bob",
    "&#x40;bob",
    "&#X40;bob",
    "&#0064;bob",
    "&commat;bob",
    "&#35;1",
    "&#x23;1",
    "&num;1",
    "fixes &#35;1",
    "**fixes** #1",
    "fixes (#1)",
    "fixes <!-- -->#1",
    "fixes: **#1**",
    "fixes\u200b #1",
    "fixes [x](https://github.com/o/r/issues/5)",
    "\\`fixes #1\\`",
    "\\`fixes #1`",
    "`a\\` fixes #1 `b`",
    "`a\\` @bob",
    "- one\u2028fixes #1\u2028@bob",
    "- one\x0bfixes #1\x0b@bob",
    "- one\x85fixes #1\x85@bob",
    "- one\x0cfixes #1\x0c@bob",
    "```\nfixes #1\n@bob\n```\nfixes #2 @carol",
    "````\n```\nfixes #1\n```\n````\nfixes #2 @bob",
    "```a`b fixes #1 @bob",
    "~~~\nfixes #1\n```\nfixes #2 @bob",
    "- a\r\n- fixes #1\r\n- closes #2 @bob\r\n",
    "``fixes #1 `x` @bob``",
]


@pytest.mark.parametrize("probe", BYPASS_PROBES)
def test_no_probe_leaves_a_raw_keyword_or_mention(probe):
    out = rr.neutralise(probe)
    assert not RAW_REF.search(out)
    assert not RAW_REF.search(html.unescape(out))  # nothing decodes into a reference
    assert out.replace(Z, "") == probe.replace(Z, "")  # only the invisible character was added


def test_code_text_is_kept_apart_from_the_invisible_character():
    raw = "- see `fixes #1` and ```\nfixes #2\n``` @bob\n"
    assert rr.neutralise(raw).replace(Z, "") == raw


def test_changelog_made_inert_but_requester_and_reviewers_still_notify():
    entries = "- Fix a bug, fixes #12 (thanks @someone)\n"
    body = rr.render(TEMPLATE.read_text(encoding="utf-8"), values(changelog=entries))
    assert f"fixes #{Z}12 (thanks @{Z}someone)" in body
    assert "- **Requested by:** @fgogolli" in body
    assert "@fgogolli requested this release" in body
    assert body.rstrip().endswith("@finos/open-resource-broker-maintainers")
    outside = body.replace(entries.replace("#12", f"#{Z}12").replace("@some", f"@{Z}some"), "")
    assert "@fgogolli" in outside and "@finos/open-resource-broker-maintainers" in outside
    assert Z not in outside
