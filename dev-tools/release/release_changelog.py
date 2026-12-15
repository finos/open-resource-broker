"""CHANGELOG.md checks and edits for the release flow.

``validate``         the generated region is well formed and the section has entries
``ensure-entries``   fill a stamped section that has a heading and no entries
``fold-prereleases`` drop the pre-release sections of a version about to be stamped stable
``extract``          print one version's section (the release notes)
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from release_common import VERSION_RE, Red, emit, error, version_key

MARKER = "<!-- insertion marker -->"
HISTORICAL_HEADING = "## Earlier 1.x releases"
HEADING_RE = re.compile(
    r"^## v(\d+\.\d+\.\d+(?:-(?:alpha|beta|rc)\.\d+)?) \((\d{4}-\d{2}-\d{2})\)\s*$"
)
ALLOWED_HEADINGS = [
    "Breaking Changes",
    "Features",
    "Bug Fixes",
    "Performance Improvements",
    "Security and Dependency Updates",
    "Maintenance",
    "Additional Release Information",
]
BODY_LIMIT = 125_000
DEP_SUBJECT_RE = re.compile(
    r"^(?:(?:build|chore|ci)\(deps(?:-dev)?\)|chore\(security\)|chore(?:\([^)]*\))?:\s*[Bb]ump)",
)
SCAN_ENTRY = (
    "- Rebuilt the published container image and refreshed dependencies to include security fixes"
)
MAINTENANCE_ENTRY = "- Maintenance release; no user-facing changes."
COMMIT_LIST_LIMIT = 50


def section_bounds(lines: list[str], version: str) -> tuple[int, int] | None:
    """(start, end) line indexes of ``## v<version> (date)`` up to the next ``## `` heading."""
    for i, line in enumerate(lines):
        m = HEADING_RE.match(line)
        if m and m.group(1) == version:
            end = len(lines)
            for j in range(i + 1, len(lines)):
                if lines[j].startswith("## ") or lines[j] == MARKER:
                    end = j
                    break
            return i, end
    return None


def extract_section(text: str, version: str) -> str | None:
    """The text of one version's section, or None when the version has no section."""
    lines = text.split("\n")
    bounds = section_bounds(lines, version)
    if bounds is None:
        return None
    return "\n".join(lines[bounds[0] : bounds[1]]).rstrip("\n") + "\n"


def strip_section(text: str, version: str) -> str:
    """``text`` with one version's section removed."""
    lines = text.split("\n")
    bounds = section_bounds(lines, version)
    if bounds is None:
        return text
    return "\n".join(lines[: bounds[0]] + lines[bounds[1] :])


def validate(text: str, version: str | None = None) -> list[str]:
    """Problems found in the generated region; empty when valid."""
    problems: list[str] = []
    lines = text.split("\n")
    markers = [i for i, line in enumerate(lines) if line == MARKER]
    if len(markers) != 1:
        problems.append(f"expected exactly one '{MARKER}', found {len(markers)}")
        if not markers:
            return problems
    seen: dict[str, int] = {}
    for i, line in enumerate(lines):
        if not line.startswith("## v"):
            continue
        m = HEADING_RE.match(line)
        if m is None:
            problems.append(f"line {i + 1}: malformed version heading '{line}'")
            continue
        seen[m.group(1)] = seen.get(m.group(1), 0) + 1
    for v, count in seen.items():
        if count > 1:
            problems.append(f"duplicate heading for v{v}")
    bases: dict[tuple[int, int, int], list[str]] = {}
    for v in seen:
        bases.setdefault(version_key(v)[:3], []).append(v)
    for base, variants in bases.items():
        stable = [v for v in variants if "-" not in v]
        if stable and len(variants) > len(stable):
            problems.append(
                f"stable and pre-release sections of {'.'.join(map(str, base))} side by side"
            )
    if version is None:
        return problems
    first = next((i for i in range(markers[0] + 1, len(lines)) if lines[i].startswith("## ")), None)
    bounds = section_bounds(lines, version)
    if bounds is None:
        problems.append(f"no section for v{version}")
        return problems
    if first != bounds[0]:
        problems.append(f"v{version} is not the first section after the marker")
    current = None
    entries = 0
    for line in lines[bounds[0] + 1 : bounds[1]]:
        if line.startswith("### "):
            current = line[4:].strip()
            if current not in ALLOWED_HEADINGS:
                problems.append(
                    f"heading '### {current}' is not allowed (allowed: {', '.join(ALLOWED_HEADINGS)})"
                )
        elif line.startswith("- ") and current in ALLOWED_HEADINGS:
            entries += 1
    if entries == 0:
        problems.append(f"section v{version} has no entries under an allowed heading")
    return problems


def generated_region(text: str) -> str:
    """The generated part of the changelog: from the insertion marker to the historical heading."""
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line == MARKER)
    except StopIteration:
        return ""
    end = next(
        (i for i in range(start, len(lines)) if lines[i].startswith(HISTORICAL_HEADING)),
        len(lines),
    )
    return "\n".join(lines[start:end])


def dependency_commits(subjects: list[tuple[str, str]]) -> list[str]:
    """Entry lines for dependency or security commits, capped with an 'and N more' line."""
    matches = [(sha, subj) for sha, subj in subjects if DEP_SUBJECT_RE.match(subj)]
    lines = [f"- {subj} ({sha[:7]})" for sha, subj in matches[:COMMIT_LIST_LIMIT]]
    if len(matches) > COMMIT_LIST_LIMIT:
        lines.append(f"- and {len(matches) - COMMIT_LIST_LIMIT} more")
    return lines


def ensure_entries(
    text: str, version: str, subjects: list[tuple[str, str]], *, scan: bool, issue: str = ""
) -> str:
    """Give a section with a heading and no entries a defined body; otherwise return ``text`` unchanged."""
    lines = text.split("\n")
    bounds = section_bounds(lines, version)
    if bounds is None:
        raise Red(f"no section for v{version} to fill")
    if any(line.startswith("- ") for line in lines[bounds[0] + 1 : bounds[1]]):
        return text
    if scan:
        ref = f" (tracked in #{issue})" if issue else ""
        block = ["### Security and Dependency Updates", "", f"{SCAN_ENTRY}{ref}."]
    else:
        block = ["### Maintenance", "", MAINTENANCE_ENTRY]
    block += dependency_commits(subjects)
    return "\n".join(lines[: bounds[0] + 1] + [""] + block + [""] + lines[bounds[1] :])


def fold_prereleases(text: str, version: str) -> str:
    """Remove the pre-release sections whose base is ``version`` (a stable stamp covers their range)."""
    base = version_key(version)[:3]
    out: list[str] = []
    skipping = False
    for line in text.split("\n"):
        if line.startswith("## "):
            m = HEADING_RE.match(line)
            skipping = bool(m and "-" in m.group(1) and version_key(m.group(1))[:3] == base)
        elif line == MARKER:
            skipping = False
        if not skipping:
            out.append(line)
    return "\n".join(out)


def truncate_body(body: str, link: str, limit: int = BODY_LIMIT) -> str:
    """``body`` cut to ``limit`` characters with a pointer to the full list at ``link``."""
    if len(body) <= limit:
        return body
    note = f"\n\n... truncated; the full list is at {link}\n"
    cut = body[: limit - len(note)]
    cut = cut[: cut.rfind("\n")] if "\n" in cut else cut
    return cut + note


def _subjects_since(since: str) -> list[tuple[str, str]]:
    out = subprocess.run(  # noqa: S603
        ["git", "log", f"{since}..HEAD", "--format=%H%x09%s"],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    pairs = []
    for line in out.splitlines():
        sha, _, subject = line.partition("\t")
        if subject:
            pairs.append((sha, subject))
    return pairs


def main(argv: list[str] | None = None) -> int:
    """Run one of the changelog subcommands; returns the process exit status."""
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("validate")
    p.add_argument("--file", default="CHANGELOG.md")
    p.add_argument("--version")
    p = sub.add_parser("ensure-entries")
    p.add_argument("--file", default="CHANGELOG.md")
    p.add_argument("--version", required=True)
    p.add_argument("--since", required=True)
    p.add_argument("--origin", default="manual")
    p.add_argument("--issue", default="")
    p = sub.add_parser("fold-prereleases")
    p.add_argument("--file", default="CHANGELOG.md")
    p.add_argument("--version", required=True)
    p = sub.add_parser("check-frozen")
    p.add_argument("--file", default="CHANGELOG.md")
    p.add_argument("--base", required=True, help="CHANGELOG.md as it is on the base branch")
    p = sub.add_parser("extract")
    p.add_argument("--file", default="CHANGELOG.md")
    p.add_argument("--version", required=True)
    args = ap.parse_args(argv)
    path = Path(args.file)
    try:
        text = path.read_text(encoding="utf-8")
        if args.cmd == "validate":
            problems = validate(text, args.version)
            for item in problems:
                error(item)
            if not problems:
                emit("CHANGELOG.md is valid")
            return 1 if problems else 0
        if args.cmd == "check-frozen":
            base = Path(args.base).read_text(encoding="utf-8")
            if HISTORICAL_HEADING not in base:
                # The base still has the hand-written layout: this change is the one that
                # introduces the generated region, so there is nothing yet to freeze.
                print("base changelog has no generated region yet; nothing to freeze")
                return 0
            if generated_region(base) != generated_region(text):
                raise Red(
                    "the generated part of CHANGELOG.md changed; it is written by the release "
                    "pull request only"
                )
            emit("generated changelog region unchanged")
            return 0
        if args.cmd == "ensure-entries":
            if not VERSION_RE.match(args.version):
                raise Red(f"bad version {args.version}")
            new = ensure_entries(
                text,
                args.version,
                _subjects_since(args.since),
                scan=args.origin == "scan",
                issue=args.issue,
            )
            if new != text:
                path.write_text(new, encoding="utf-8")
                emit(f"filled the empty section for v{args.version}")
            return 0
        if args.cmd == "fold-prereleases":
            new = fold_prereleases(text, args.version)
            if new != text:
                path.write_text(new, encoding="utf-8")
            return 0
        section = extract_section(text, args.version)
        if section is None:
            raise Red(f"no section for v{args.version}")
        sys.stdout.write(section)
        return 0
    except Red as exc:
        error(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
