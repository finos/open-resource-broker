"""Render the release pull request description from ``.github/PULL_REQUEST_TEMPLATE/release.md``.

Standard library only; run as ``python3 dev-tools/release/render_release_pr.py``. Every value comes
in as an argument and is substituted as plain text in a single pass, so nothing in a value (the
changelog may hold backticks, ``$``, quotes or ``{{...}}``) is expanded or executed.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_changelog
from release_common import RELEASE_BRANCH, VERSION_RE, Red, base_of, bump_rank, error

# GitHub rejects bodies over 65536 characters; the margin covers how it counts them.
BODY_LIMIT = 65_000
PLACEHOLDER_RE = re.compile(r"\{\{(\w+)\}\}")
LOGIN_RE = re.compile(r"^[a-z0-9][a-z0-9-]*(\[bot\])?$", re.I)
# Changelog entries are commit subjects. In a pull request description a closing keyword would
# close issues on merge and a bare @name would notify; both are made inert inside code spans.
CLOSING_RE = re.compile(
    r"\b((?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b:?\s*\[?)"
    r"((?:[\w.-]+/[\w.-]+)?#\d+|GH-\d+|https://github\.com/\S+?/issues/\d+)",
    re.I,
)
# Inline code spans on one line. A backslash before a backtick escapes it, so an escaped
# backtick opens or closes nothing; when in doubt the text is neutralised, never skipped.
INLINE_CODE_RE = re.compile(r"(?<![`\\])(`+)(?!`)[^\n]+?(?<![`\\])\1(?!`)")
FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
FENCE_CLOSE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")
MENTION_RE = re.compile(r"(?<![\w/@.])@([A-Za-z0-9][\w-]*(?:/[\w-]+)?)")
REASONS = {
    3: "major: breaking changes since v{previous}",
    2: "minor: new features since v{previous}",
    1: "patch: fixes and maintenance since v{previous}",
}
SCAN_REASON = "patch: the weekly image scan found fixes that only a new release publishes"


def bump_reason(version: str, previous: str, force: str = "auto", origin: str = "manual") -> str:
    """Bump level of ``version`` over ``previous`` and why it was chosen."""
    if "-" in version:
        return f"pre-release of {version.split('-', maxsplit=1)[0]}, requested by hand; commits since v{previous}"
    rank = bump_rank(base_of(version), base_of(previous))
    level = REASONS[rank].split(":")[0] if rank else "patch"
    if force != "auto":
        return f"{level}: requested with force level `{force}`"
    if origin == "scan" and rank <= 1:
        return SCAN_REASON
    return REASONS[rank or 1].format(previous=previous)


def requester_text(value: str) -> str:
    """The ``Release-Requested-By`` value as text: a login becomes an @mention."""
    if value == "schedule":
        return "the monthly schedule"
    if value == "scan":
        return "the weekly image scan"
    login = value[len("manual:") :] if value.startswith("manual:") else ""
    if login and LOGIN_RE.match(login):
        return f"@{login}"
    return "`" + value.replace("`", "")[:80] + "`"


def requester_note(value: str) -> str:
    """Who cannot approve, matching ``release_guard.check_approvals``."""
    login = value[len("manual:") :] if value.startswith("manual:") else ""
    if login and LOGIN_RE.match(login):
        return f"@{login} requested this release, so their approval does not count."
    return "This request names no person, so any such maintainer may approve."


def _inert(text: str) -> str:
    text = CLOSING_RE.sub(r"\1`\2`", text)
    return MENTION_RE.sub(r"`@\1`", text)


def _inert_line(text: str) -> str:
    out: list[str] = []
    pos = 0
    for m in INLINE_CODE_RE.finditer(text):
        out.append(_inert(text[pos : m.start()]))
        out.append(m.group(0))
        pos = m.end()
    out.append(_inert(text[pos:]))
    return "".join(out)


def neutralise(text: str) -> str:
    """``text`` with closing-keyword references and @mentions in code spans; code is left as is."""
    out: list[str] = []
    fence = ""  # the opening run of the fence being read, or empty outside a fence
    for line in text.splitlines(keepends=True):
        bare = line.rstrip("\r\n")
        if fence:
            m = FENCE_CLOSE_RE.match(bare)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = ""
            out.append(line)
            continue
        m = FENCE_OPEN_RE.match(bare)
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence = m.group(1)
            out.append(line)
            continue
        out.append(_inert_line(line))
    return "".join(out)


def cut_section(section: str, budget: int, link: str) -> str:
    """``section`` cut to ``budget`` characters at an entry boundary, with a link to the full text."""
    if len(section) <= budget:
        return section
    note = f"\n\n... truncated; the full list is at {link}\n"
    if budget < len(note):
        raise Red("the release description has no room left for the changelog section")
    cut = section[: budget - len(note)]
    end = cut.rfind("\n\n")
    cut = cut[:end] if end > 0 else ""
    if cut.count("```") % 2:
        cut += "\n```"
    return cut.rstrip("\n") + note


def render(template: str, values: dict[str, str], *, limit: int = BODY_LIMIT) -> str:
    """Fill ``{{name}}`` placeholders in one pass; the changelog is cut so the body fits ``limit``."""
    found = set(PLACEHOLDER_RE.findall(template))
    missing = found - set(values)
    if missing:
        raise Red(f"template placeholders without a value: {', '.join(sorted(missing))}")
    changelog = neutralise(values["changelog"])
    empty = {**values, "changelog": ""}
    fixed = len(PLACEHOLDER_RE.sub(lambda m: empty[m.group(1)], template))
    values = {
        **values,
        "changelog": cut_section(changelog, limit - fixed, values["changelog_link"]),
    }
    return PLACEHOLDER_RE.sub(lambda m: values[m.group(1)], template)


def main(argv: list[str] | None = None) -> int:
    """Write the rendered description to ``--out``; returns the process exit status."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--template", default=".github/PULL_REQUEST_TEMPLATE/release.md")
    ap.add_argument("--changelog", default="CHANGELOG.md")
    ap.add_argument("--version", required=True)
    ap.add_argument("--previous", required=True, help="latest stable version")
    ap.add_argument("--requester", required=True, help="Release-Requested-By value")
    ap.add_argument("--force", default="auto")
    ap.add_argument("--origin", default="manual")
    ap.add_argument("--repo", required=True)
    ap.add_argument("--branch", default=RELEASE_BRANCH)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        for v in (args.version, args.previous):
            if not VERSION_RE.match(v) or v.startswith("v"):
                raise Red(f"bad version {v}")
        section = release_changelog.extract_section(
            Path(args.changelog).read_text(encoding="utf-8"), args.version
        )
        if section is None:
            raise Red(f"no section for v{args.version}")
        # The heading repeats the title above it; the entries are what a reader needs.
        body = section.split("\n", 1)[1].strip("\n") + "\n"
        values = {
            "version": args.version,
            "previous": args.previous,
            "level_reason": bump_reason(args.version, args.previous, args.force, args.origin),
            "requester": requester_text(args.requester),
            "requester_note": requester_note(args.requester),
            "changelog": body,
            "changelog_link": f"https://github.com/{args.repo}/blob/{args.branch}/CHANGELOG.md",
        }
        text = render(Path(args.template).read_text(encoding="utf-8"), values)
        Path(args.out).write_text(text, encoding="utf-8")
        return 0
    except Red as exc:
        error(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
