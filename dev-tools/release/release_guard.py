"""Release guard: approvals, merge-group checks, post-merge guard, provenance, run lookup, tags.

Every check that decides whether a release may proceed lives here so the
pre-merge gate, the post-merge guard, the recovery dispatch and the publish
workflow agree. Standard library only; run as ``python3 dev-tools/release/release_guard.py``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_changelog as changelog
from release_common import (
    DEFAULT_RELEASE_BOT,
    MERGE_SUBJECT_RE,
    PRE_TAG_RE,
    RELEASE_BRANCH,
    SIX_FILES,
    SQUASH_SUBJECT_RE,
    STABLE_TAG_RE,
    TITLE_RE,
    TRAILER_NAME,
    TRAILER_VALUE_RE,
    Api,
    ApiError,
    Red,
    base_of,
    bump_rank,
    emit,
    error,
    git_trailers,
    latest_tags,
    lower,
    project_version,
    pypi_version,
    set_output,
    summary,
    version_key,
)
from release_decision import classify

ZERO_SHA = "0" * 40
REQUIRED_CHECKS = ("CI Passed", "SDK CI Passed")
APPROVER_ROLES = {"admin", "maintain"}
PRIOR_STATES = {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}
APPENDIX_HEADING = "### Merged after the release notes were prepared"
APPENDIX_ORDER = [
    "Breaking Changes",
    "Features",
    "Bug Fixes",
    "Performance Improvements",
    "Dependency Updates",
]
DEPENDENCY_SUBJECT_RE = re.compile(r"^(?:chore|ci|build)\(deps(?:-dev)?\)")
DEPENDENCY_LIMIT = 50
RELEASE_MERGE_RE = re.compile(
    rf"^Merge pull request #(\d+) from [^/\s]+/{re.escape(RELEASE_BRANCH)}$"
)


def release_bot() -> str:
    """Login of the account that must author release commits."""
    return os.environ.get("RELEASE_BOT") or DEFAULT_RELEASE_BOT


# --------------------------------------------------------------------------- small parsers
def parse_merge_subject(subject: str) -> int | None:
    """PR number from a merge subject (``Merge pull request #N from ...`` or ``... (#N)``)."""
    m = MERGE_SUBJECT_RE.match(subject)
    if m:
        return int(m.group(1))
    m = SQUASH_SUBJECT_RE.search(subject)
    return int(m.group(1)) if m else None


def read_project_version(text: str) -> str:
    """The project version in a pyproject.toml text."""
    return project_version(text)


def subject_of(commit: dict[str, Any]) -> str:
    """First line of a commit's message."""
    return str(commit["commit"]["message"]).split("\n", 1)[0]


def parents_of(commit: dict[str, Any]) -> list[str]:
    """SHAs of a commit's parents."""
    return [p["sha"] for p in commit.get("parents", [])]


def commit_login(commit: dict[str, Any]) -> str:
    """Login of a commit's author, or empty when unknown."""
    return (commit.get("author") or {}).get("login", "") or ""


# --------------------------------------------------------------------------- approvals (1.2)
@dataclass
class ApprovalResult:
    """Whether the release pull request has an acceptable approval, and why not."""

    ok: bool
    approvers: list[str] = field(default_factory=list)
    reason: str = ""
    source: str = "role_name"


def _latest_reviews(reviews: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    for rv in sorted(reviews, key=lambda r: r.get("submitted_at") or ""):
        if rv.get("state") not in PRIOR_STATES:
            continue
        login = lower((rv.get("user") or {}).get("login"))
        if login:
            latest[login] = rv
    return latest


def approver_pool_member(api: Api, login: str, fallback_list: str) -> tuple[bool, str]:
    """(is a maintain or admin approver, source). The variable is used only when the API refuses the call."""
    try:
        data = api.get(f"collaborators/{login}/permission")
        return data.get("role_name") in APPROVER_ROLES, "role_name"
    except ApiError as exc:
        if exc.status in {401, 403, 404}:
            names = {n.strip().lower() for n in fallback_list.split(",") if n.strip()}
            if not names:
                raise Red(
                    "the collaborators-permission call was refused and RELEASE_APPROVERS is empty"
                ) from exc
            return login.lower() in names, "RELEASE_APPROVERS"
        raise Red(f"cannot read the role of {login}: {exc}") from exc


def check_approvals(
    api: Api, pr_number: int, trailer: str, *, fallback_list: str = ""
) -> ApprovalResult:
    """Approvals bound to the live head SHA, from the maintainer pool, independent of the requester."""
    pr = api.get(f"pulls/{pr_number}")
    head = pr["head"]["sha"]
    reviews = api.paginate(f"pulls/{pr_number}/reviews")
    approvers: list[str] = []
    source = "role_name"
    excluded = trailer[len("manual:") :] if trailer.startswith("manual:") else ""
    for login, rv in _latest_reviews(reviews).items():
        if rv.get("state") != "APPROVED" or rv.get("commit_id") != head:
            continue
        if (rv.get("user") or {}).get("type") != "User":
            continue
        member, src = approver_pool_member(api, login, fallback_list)
        source = src
        if member and login != excluded.lower():
            approvers.append(login)
    if approvers:
        return ApprovalResult(True, approvers, source=source)
    return ApprovalResult(
        False,
        [],
        "no approval from a maintainer other than the requester on the current head",
        source,
    )


# --------------------------------------------------------------------------- merge group (1.3)
@dataclass
class Entry:
    """One entry of the merge queue group under guard."""

    sha: str
    kind: str  # merge or squash
    pr: int
    release: bool
    pull: dict[str, Any] | None = None


def enumerate_entries(api: Api, base: str, head: str) -> list[Entry]:
    """First-parent entries between ``base`` and ``head``; fails closed on anything unexpected."""
    cmp = api.compare(base, head)
    commits = {c["sha"]: c for c in cmp["commits"]}
    merge_base = cmp["merge_base_commit"]["sha"]
    if not commits:
        return []
    chain: list[dict[str, Any]] = []
    cur = head
    while True:
        commit = commits.get(cur)
        if commit is None:
            raise Red(f"first-parent chain leaves the compare range at {cur[:9]}")
        chain.append(commit)
        parent = parents_of(commit)[0]
        if parent == merge_base:
            break
        if parent not in commits:
            raise Red(
                f"first parent {parent[:9]} of {cur[:9]} is neither in the range nor the merge base"
            )
        cur = parent
    reachable = {c["sha"] for c in chain}
    stack = [p for c in chain if len(parents_of(c)) == 2 for p in parents_of(c)[1:]]
    while stack:
        sha = stack.pop()
        if sha in reachable or sha not in commits:
            continue
        reachable.add(sha)
        stack.extend(parents_of(commits[sha]))
    if reachable != set(commits) or len(commits) != int(cmp.get("ahead_by", len(commits))):
        raise Red("the compare range does not reconcile with the first-parent walk")
    entries: list[Entry] = []
    for commit in chain:
        subject = subject_of(commit)
        ps = parents_of(commit)
        merge = MERGE_SUBJECT_RE.match(subject)
        if len(ps) == 2 and merge:
            kind, pr = "merge", int(merge.group(1))
            if not RELEASE_MERGE_RE.match(subject):
                entries.append(Entry(commit["sha"], kind, pr, False))
                continue
        elif len(ps) == 1 and SQUASH_SUBJECT_RE.search(subject):
            kind, pr = "squash", int(SQUASH_SUBJECT_RE.search(subject).group(1))  # type: ignore[union-attr]
        else:
            raise Red(
                f"first-parent commit {commit['sha'][:9]} has an unexpected shape: {subject!r}"
            )
        try:
            pull = api.get(f"pulls/{pr}")
        except ApiError as exc:
            raise Red(f"cannot resolve PR #{pr}: {exc}") from exc
        is_release = pull["head"]["ref"] == RELEASE_BRANCH
        if is_release and pull["head"]["repo"]["full_name"] != pull["base"]["repo"]["full_name"]:
            raise Red(f"PR #{pr} carries the release branch name from a fork")
        entries.append(Entry(commit["sha"], kind, pr, is_release, pull))
    return entries


def group_verdict(entries: list[Entry]) -> tuple[str, Entry | None]:
    """('none' | 'alone' | 'mixed', release entry)."""
    releases = [e for e in entries if e.release]
    if not releases:
        return "none", None
    return ("alone" if len(entries) == 1 else "mixed"), releases[0]


# --------------------------------------------------------------------------- reading the release tree
def version_files(api: Api, ref: str) -> tuple[dict[str, str], dict[str, str]]:
    """(versions per file, file texts) read at ``ref``."""
    texts = {n: api.raw(f"contents/{n}", ref=ref) for n in SIX_FILES}
    versions: dict[str, str] = {"pyproject.toml": project_version(texts["pyproject.toml"])}
    m = re.search(r"^  version:\s*(\S+)\s*$", texts[".project.yml"], re.M)
    versions[".project.yml"] = m.group(1).strip("\"'") if m else ""
    m = re.search(r'MinCompatibleVersion = "([^"]+)"', texts["sdk/go/orb/version.go"])
    versions["sdk/go/orb/version.go"] = m.group(1) if m else ""
    versions["sdk/spec/openapi.json"] = str(
        json.loads(texts["sdk/spec/openapi.json"]).get("info", {}).get("version", "")
    )
    lock = texts["uv.lock"].split("\n")
    versions["uv.lock"] = ""
    for i, line in enumerate(lock):
        if line == 'name = "orb-py"' and i > 0 and lock[i - 1] == "[[package]]":
            versions["uv.lock"] = lock[i + 1].replace("version = ", "").strip('"')
    m = changelog.HEADING_RE.search(
        next((ln for ln in texts["CHANGELOG.md"].split("\n") if ln.startswith("## v")), "")
    )
    versions["CHANGELOG.md"] = m.group(1) if m else ""
    return versions, texts


def check_versions(api: Api, ref: str, version: str) -> tuple[list[str], dict[str, str]]:
    """Problems with the version each stamped file carries at ``ref``, and the file texts."""
    versions, texts = version_files(api, ref)
    problems = []
    for name, found in versions.items():
        want = pypi_version(version) if name == "uv.lock" else version
        if found != want:
            problems.append(f"{name} has version {found!r}, expected {want!r}")
    return problems, texts


def check_patch_shape(name: str, patch: str, version: str) -> list[str]:
    """The diff of a stamped file touches only its version line(s)."""
    if name == "CHANGELOG.md":
        return []
    removed = [
        ln[1:] for ln in patch.split("\n") if ln.startswith("-") and not ln.startswith("---")
    ]
    added = [ln[1:] for ln in patch.split("\n") if ln.startswith("+") and not ln.startswith("+++")]
    problems = []
    if not added or not removed:
        problems.append(f"{name}: expected a version change")
    for line in removed + added:
        if "version" not in line.lower():
            problems.append(
                f"{name}: changes a line that is not a version line: {line.strip()[:80]}"
            )
    want = pypi_version(version) if name == "uv.lock" else version
    if added and not any(want in ln for ln in added):
        problems.append(f"{name}: the added line does not name {want}")
    if name == "uv.lock":
        if len(added) != 1 or len(removed) != 1:
            problems.append("uv.lock: expected exactly one changed line")
        elif added[0] != f'version = "{want}"' or not re.fullmatch(
            r'version = "[^"]+"', removed[0]
        ):
            problems.append("uv.lock: the change is not the orb-py version line")
    return problems


def changelog_additions_only(base_text: str, head_text: str, version: str) -> list[str]:
    """CHANGELOG changes are additions, except the removal of this base version's pre-release sections."""
    expected = changelog.fold_prereleases(base_text, version) if "-" not in version else base_text
    stripped = changelog.strip_section(head_text, version)
    # The stamped section is inserted under the marker; compare without it.
    return (
        []
        if _squash(stripped) == _squash(expected)
        else ["CHANGELOG.md changes more than the new section"]
    )


def _squash(text: str) -> str:
    """Drop blank lines: the stamp adds a blank line after the marker that stripping its section leaves behind."""
    return "\n".join(line for line in text.splitlines() if line.strip())


def check_checks(api: Api, sha: str) -> list[str]:
    """Each required aggregate check has a completed success from github-actions on ``sha``."""
    runs = api.paginate(f"commits/{sha}/check-runs", key="check_runs")
    problems = []
    for name in REQUIRED_CHECKS:
        ok = any(
            r.get("name") == name
            and (r.get("app") or {}).get("slug", "github-actions") == "github-actions"
            and r.get("status") == "completed"
            and r.get("conclusion") == "success"
            for r in runs
        )
        if not ok:
            problems.append(f"check '{name}' has no completed success on {sha[:9]}")
    return problems


def find_check_commit(api: Api, merge: str) -> str:
    """M itself, or the nearest first-parent descendant on main (at most 5 above M) that carries both checks."""
    if not check_checks(api, merge):
        return merge
    cmp = api.compare(merge, "main")
    commits = {c["sha"]: c for c in cmp["commits"]}
    chain: list[str] = []
    tip = api.get("git/ref/heads/main")["object"]["sha"]
    cur = tip
    while cur in commits:
        chain.append(cur)
        cur = parents_of(commits[cur])[0]
    for sha in list(reversed(chain))[:5]:
        if not check_checks(api, sha):
            return sha
    raise Red(f"no commit within 5 above {merge[:9]} carries a passing CI Passed and SDK CI Passed")


# --------------------------------------------------------------------------- structural check (1.4 steps 1-5)
@dataclass
class ReleaseInfo:
    """What is known about the release pull request behind a merge."""

    version: str
    pr: int
    head_sha: str
    trailer: str
    title: str
    base_sha: str = ""
    problems: list[str] = field(default_factory=list)


def check_release_pr(api: Api, pull: dict[str, Any], *, ref: str, merged: bool) -> ReleaseInfo:
    """Is this pull request exactly what release-pr produces? Raises Red with every problem found."""
    problems: list[str] = []
    number = pull["number"]
    bot = release_bot()
    if merged and not pull.get("merged"):
        problems.append(f"PR #{number} is not merged")
    if pull["head"]["ref"] != RELEASE_BRANCH:
        problems.append(f"PR #{number} head is {pull['head']['ref']}, not {RELEASE_BRANCH}")
    if pull["head"]["repo"]["full_name"] != pull["base"]["repo"]["full_name"]:
        problems.append(f"PR #{number} head is from a fork")
    if (pull.get("user") or {}).get("login") != bot:
        problems.append(
            f"PR #{number} was opened by {(pull.get('user') or {}).get('login')}, not {bot}"
        )
    title = pull.get("title", "")
    m = TITLE_RE.match(title)
    if not m:
        raise Red("\n".join([*problems, f"PR #{number} title is not a release title: {title!r}"]))
    version = m.group(1)
    commits = api.paginate(f"pulls/{number}/commits")
    trailer = ""
    if len(commits) != 1:
        problems.append(f"PR #{number} has {len(commits)} commits, expected exactly one")
    else:
        c = commits[0]
        message = c["commit"]["message"]
        if commit_login(c) != bot:
            problems.append(
                f"the release commit is authored by {commit_login(c) or 'unknown'}, not {bot}"
            )
        values = git_trailers(message)
        if len(values) != 1 or not TRAILER_VALUE_RE.match(values[0]):
            problems.append(
                f"the release commit needs exactly one valid {TRAILER_NAME} trailer, found {values}"
            )
        else:
            trailer = values[0]
        if "release:" in message:
            problems.append("the release commit message contains 'release:'")
    files = api.paginate(f"pulls/{number}/files")
    names = sorted(f["filename"] for f in files)
    if names != sorted(SIX_FILES):
        problems.append(f"changed files are {names}, expected exactly {sorted(SIX_FILES)}")
    for f in files:
        problems += check_patch_shape(f["filename"], f.get("patch", ""), version)
    version_problems, texts = check_versions(api, ref, version)
    problems += version_problems
    problems += [f"CHANGELOG.md: {p}" for p in changelog.validate(texts["CHANGELOG.md"], version)]
    base_sha = pull["base"]["sha"]
    try:
        base_changelog = api.raw("contents/CHANGELOG.md", ref=base_sha)
        problems += changelog_additions_only(base_changelog, texts["CHANGELOG.md"], version)
    except ApiError as exc:
        problems.append(f"cannot read the base CHANGELOG.md: {exc}")
    tags = [r["ref"].removeprefix("refs/tags/") for r in api.get("git/matching-refs/tags/v")]
    latest, pre_latest = latest_tags(tags)
    if pre_latest and version_key(version) <= version_key(pre_latest):
        problems.append(f"v{version} does not exceed the latest tag v{pre_latest}")
    if f"v{version}" in tags:
        problems.append(f"tag v{version} already exists")
    if problems:
        raise Red("\n".join(problems))
    return ReleaseInfo(version, number, pull["head"]["sha"], trailer, title, base_sha)


# --------------------------------------------------------------------------- late commits (1.5)
def late_kind(subject: str, body: str = "") -> str | None:
    """Changelog heading for a commit that landed after the release head, or None."""
    level = classify(subject, body)
    if level == "major":
        return "Breaking Changes"
    if level == "minor":
        return "Features"
    if level == "patch":
        return "Performance Improvements" if re.match(r"^perf\b", subject, re.I) else "Bug Fixes"
    if DEPENDENCY_SUBJECT_RE.match(subject):
        return "Dependency Updates"
    return None


def late_rank(late: list[dict[str, Any]]) -> int:
    """Highest bump level among the late commits: 0 none, 1 patch, 2 minor, 3 major."""
    rank = 0
    for c in late:
        message = c["commit"]["message"]
        level = classify(message.split("\n", 1)[0], message)
        rank = max(rank, {"none": 0, "patch": 1, "minor": 2, "major": 3}[level])
    return rank


def late_commits(api: Api, release_head: str, tip: str) -> list[dict[str, Any]]:
    """Commits reachable from ``tip`` and not from the release head (never via merge_group.base_sha)."""
    return api.compare(release_head, tip)["commits"]


def check_stale_bump(version: str, latest: str, late: list[dict[str, Any]]) -> None:
    """Fail when a late commit needs a larger bump than the stamped version."""
    stamped = bump_rank(base_of(version), base_of(latest))
    if late_rank(late) > stamped:
        raise Red(
            "release notes and version are stale: a feat or breaking commit landed; refresh the release PR"
        )


def render_appendix(late: list[dict[str, Any]]) -> str:
    """The release-notes appendix listing the late commits by heading."""
    groups: dict[str, list[str]] = {h: [] for h in APPENDIX_ORDER}
    for c in late:
        message = c["commit"]["message"]
        subject = message.split("\n", 1)[0]
        kind = late_kind(subject, message)
        if kind:
            groups[kind].append(f"- {subject} ({c['sha'][:7]})")
    out = []
    for heading in APPENDIX_ORDER:
        items = groups[heading]
        if not items:
            continue
        if heading == "Dependency Updates" and len(items) > DEPENDENCY_LIMIT:
            items = [*items[:DEPENDENCY_LIMIT], f"- and {len(items) - DEPENDENCY_LIMIT} more"]
        out.append(f"#### {heading}\n\n" + "\n".join(items))
    return f"\n{APPENDIX_HEADING}\n\n" + "\n\n".join(out) + "\n" if out else ""


# --------------------------------------------------------------------------- premerge (1.3a)
def premerge(
    api: Api,
    *,
    event: str,
    head_ref: str = "",
    head_repo: str = "",
    repo: str = "",
    pr_number: int = 0,
    merge_head: str = "",
    base_ref: str = "",
    fallback_list: str = "",
) -> str:
    """Pre-merge verdict text; raises Red when the PR must not merge."""
    if event not in {"pull_request", "merge_group"}:
        return "not a pull_request or merge_group event"
    if event == "pull_request":
        if head_ref != RELEASE_BRANCH:
            return "not a release PR"
        if head_repo != repo:
            raise Red("a fork cannot carry the release branch")
        pull = api.get(f"pulls/{pr_number}")
        info = check_release_pr(api, pull, ref=pull["head"]["sha"], merged=False)
        tip = api.get("git/ref/heads/main")["object"]["sha"]
        check_stale_bump(info.version, latest_stable(api), late_commits(api, info.head_sha, tip))
        res = check_approvals(api, pr_number, info.trailer, fallback_list=fallback_list)
        return f"release PR #{pr_number} v{info.version}: structure and bump ok; approvals (report only): {'ok' if res.ok else res.reason}"
    if base_ref != "refs/heads/main":
        raise Red(f"merge group base_ref is {base_ref!r}, expected refs/heads/main")
    entries = enumerate_entries(api, "main", merge_head)
    verdict, release = group_verdict(entries)
    if verdict == "none":
        return "not a release group"
    if verdict == "mixed" or release is None or release.pull is None:
        raise Red("the release PR must merge alone; other entries are queued with it")
    info = check_release_pr(api, release.pull, ref=release.pull["head"]["sha"], merged=False)
    tip = api.get("git/ref/heads/main")["object"]["sha"]
    check_stale_bump(info.version, latest_stable(api), late_commits(api, info.head_sha, tip))
    res = check_approvals(api, release.pr, info.trailer, fallback_list=fallback_list)
    if not res.ok:
        raise Red(res.reason)
    return f"release PR #{release.pr} v{info.version} may merge; approved by {', '.join(res.approvers)}"


def latest_stable(api: Api) -> str:
    """Version of the latest stable release."""
    tags = [r["ref"].removeprefix("refs/tags/") for r in api.get("git/matching-refs/tags/v")]
    latest, _ = latest_tags(tags)
    if latest is None:
        raise Red("no stable release tag exists")
    return latest


# --------------------------------------------------------------------------- post-merge guard (1.4)
@dataclass
class GuardResult:
    """The guard's verdict for a merge and the values it hands to later jobs."""

    release: bool
    version: str = ""
    sha: str = ""
    pr: int = 0
    note: str = ""
    appendix: str = ""
    approvers: list[str] = field(default_factory=list)


def _payload_has_release(payload: dict[str, Any]) -> bool | None:
    """True/False from the push payload when it is complete; None when it cannot be trusted (20 commits)."""
    commits = payload.get("commits") or []
    if len(commits) >= 20:
        return None
    messages = [(payload.get("head_commit") or {}).get("message", "")] + [
        c.get("message", "") for c in commits
    ]
    return any(
        re.match(r"^Merge pull request #\d+ from [^/\s]+/chore/release-next", m) for m in messages
    )


def guard(
    api: Api,
    *,
    sha: str,
    before: str = "",
    payload: dict[str, Any] | None = None,
    recovery: bool = False,
    dispatcher: str = "",
    fallback_list: str = "",
) -> GuardResult:
    """The post-merge guard; ``recovery`` skips the push-range scan and counts the dispatcher's approval."""
    merge = api.get(f"commits/{sha}")
    ps = parents_of(merge)
    if not recovery:
        if not before or before == ZERO_SHA:
            entries = [
                Entry(
                    sha,
                    "merge" if len(ps) == 2 else "squash",
                    parse_merge_subject(subject_of(merge)) or 0,
                    bool(RELEASE_MERGE_RE.match(subject_of(merge))),
                )
            ]
        else:
            try:
                entries = enumerate_entries(api, before, sha)
            except ApiError as exc:
                has = _payload_has_release(payload or {})
                if has is False:
                    return GuardResult(
                        False,
                        note=f"range scan skipped (API error: {exc}); the payload shows no release merge",
                    )
                raise Red(
                    f"range scan failed ({exc}) and the push payload cannot show there is no release merge"
                ) from exc
        verdict, release = group_verdict(entries)
        if verdict == "none":
            return GuardResult(False, note="not a release")
        if verdict == "mixed":
            raise Red(
                f"release merged inside a group of {len(entries)} PRs; no tag created; run the recovery dispatch with sha={sha}"
            )
        if release is None:
            raise Red("a release verdict without a release entry")
        if release.sha != sha:
            raise Red(
                f"release merge {release.sha[:9]} is not the tip; run the recovery dispatch with sha={release.sha}"
            )
    pr_number = parse_merge_subject(subject_of(merge))
    pull = None
    for p in _pulls_for_commit(api, sha):
        if p.get("merged_at") and p.get("merge_commit_sha") == sha:
            pull = api.get(f"pulls/{p['number']}")
    if pull is None and pr_number:
        pull = api.get(f"pulls/{pr_number}")
    if pull is None:
        if recovery:
            raise Red(f"no pull request found for {sha}")
        return GuardResult(False, note=f"no pull request found for {sha}")
    if pull["head"]["ref"] != RELEASE_BRANCH:
        if recovery:
            raise Red(f"{sha[:9]} is not the merge of a release PR")
        return GuardResult(False, note="not a release")
    bound = (len(ps) == 2 and ps[1] == pull["head"]["sha"]) or pull.get("merge_commit_sha") == sha
    if not bound:
        raise Red(f"merge commit {sha[:9]} is not bound to the head of PR #{pull['number']}")
    info = check_release_pr(api, pull, ref=sha, merged=True)
    cmp_names = sorted(f["filename"] for f in api.compare(ps[0], sha).get("files", []))
    if cmp_names != sorted(SIX_FILES):
        raise Red(f"the merge changes {cmp_names}, expected exactly the six release files")
    check_sha = find_check_commit(api, sha)
    res = check_approvals(api, info.pr, info.trailer, fallback_list=fallback_list)
    approvers = res.approvers
    if not res.ok:
        if recovery and dispatcher and lower(dispatcher) != _requester_login(info.trailer):
            member, _ = approver_pool_member(api, dispatcher, fallback_list)
            if member:
                approvers = [lower(dispatcher)]
                res = ApprovalResult(True, approvers, f"recovery approved by {dispatcher}")
        if not res.ok:
            raise Red(res.reason)
    latest = latest_stable(api)
    late = late_commits(api, info.head_sha, ps[0])
    check_stale_bump(info.version, latest, late)
    return GuardResult(
        True,
        info.version,
        sha,
        info.pr,
        f"checks read on {check_sha[:9]}",
        render_appendix(late),
        approvers,
    )


def _requester_login(trailer: str) -> str:
    return trailer[len("manual:") :] if trailer.startswith("manual:") else ""


def _pulls_for_commit(api: Api, sha: str) -> list[dict[str, Any]]:
    try:
        return api.get(f"commits/{sha}/pulls")
    except ApiError:
        return []


def latest_release_merge(api: Api) -> dict[str, Any] | None:
    """The most recently merged release PR."""
    pulls = api.get(
        "pulls",
        state="closed",
        head=f"{api.repo.split('/')[0]}:{RELEASE_BRANCH}",
        sort="updated",
        direction="desc",
    )
    merged = [p for p in pulls if p.get("merged_at")]
    return max(merged, key=lambda p: p["merged_at"]) if merged else None


def recovery_checks(api: Api, sha: str, dispatcher: str, fallback_list: str) -> None:
    """Gates of 2.4 that only the recovery dispatch needs, on top of ``guard(recovery=True)``."""
    member, _ = approver_pool_member(api, dispatcher, fallback_list)
    if not member:
        raise Red(f"{dispatcher} is not a maintainer or admin")
    latest = latest_release_merge(api)
    if latest is None or latest.get("merge_commit_sha") != sha:
        raise Red(f"{sha[:9]} is not the merge of the most recent release PR")
    if api.compare("main", sha).get("status") not in {"identical", "behind"}:
        raise Red(f"{sha[:9]} is not reachable from main")


# --------------------------------------------------------------------------- tags and releases
def resolve_tag(api: Api, tag: str) -> str | None:
    """Commit SHA a tag points at (through an annotated tag object), or None."""
    try:
        ref = api.get(f"git/ref/tags/{tag}")
    except ApiError as exc:
        if exc.status == 404:
            return None
        raise
    obj = ref["object"]
    while obj["type"] == "tag":
        obj = api.get(f"git/tags/{obj['sha']}")["object"]
    return obj["sha"]


def ensure_tags(
    api: Api, version: str, sha: str, *, tagger: dict[str, str], message: str
) -> list[str]:
    """Create annotated ``v<version>`` and lightweight ``sdk/go/v<version>`` at ``sha`` if missing.

    The release tag is annotated to match the existing history; the Go module tags are
    lightweight, as every earlier ``sdk/go/*`` tag is. An existing tag at another SHA is an error.
    """
    done: list[str] = []
    for tag, annotated in ((f"v{version}", True), (f"sdk/go/v{version}", False)):
        current = resolve_tag(api, tag)
        if current == sha:
            continue
        if current is not None:
            raise Red(f"tag {tag} exists at {current[:9]}, not {sha[:9]}")
        target = sha
        if annotated:
            obj = api.post(
                "git/tags",
                {"tag": tag, "message": message, "object": sha, "type": "commit", "tagger": tagger},
            )
            target = obj["sha"]
        api.post("git/refs", {"ref": f"refs/tags/{tag}", "sha": target})
        done.append(tag)
    return done


# --------------------------------------------------------------------------- run lookup (2.3)
def list_runs(api: Api, workflow: str = "prod-release.yml") -> list[dict[str, Any]]:
    """Runs of the workflow that really ran from main: branch runs cannot spoof a title."""
    raw = api.paginate(
        f"actions/workflows/{workflow}/runs",
        key="workflow_runs",
        branch="main",
        event="workflow_dispatch",
    )
    cache: dict[str, bool] = {}
    keep = []
    for run in raw:
        if run.get("head_branch") != "main" or run.get("event") != "workflow_dispatch":
            continue
        if str(run.get("path", "")).split("@")[0] != f".github/workflows/{workflow}":
            continue
        sha = run.get("head_sha", "")
        if sha not in cache:
            try:
                cache[sha] = api.get(f"compare/main...{sha}").get("status") in {
                    "identical",
                    "behind",
                }
            except ApiError:
                cache[sha] = False
        if cache[sha]:
            keep.append(run)
    return keep


def release_runs(
    runs: list[dict[str, Any]], version: str, exclude_run_id: int | None = None
) -> list[dict[str, Any]]:
    """Runs titled for ``version``, leaving out one run id."""
    return [
        r
        for r in runs
        if r.get("display_title") == f"Release {version}" and r.get("id") != exclude_run_id
    ]


def counts_as_started(run: dict[str, Any]) -> bool:
    """True when a run is active or finished successfully."""
    return run.get("status") in {"queued", "in_progress", "waiting", "pending"} or (
        run.get("status") == "completed" and run.get("conclusion") == "success"
    )


# --------------------------------------------------------------------------- provenance (2.3)
def check_release_object(release: dict[str, Any], version: str) -> list[str]:
    """Conditions on the GitHub release; ``target_commitish`` is deliberately not read."""
    problems = []
    if release.get("tag_name") != f"v{version}":
        problems.append(f"release tag_name is {release.get('tag_name')}, expected v{version}")
    if release.get("draft"):
        problems.append("the release is a draft")
    if (release.get("author") or {}).get("login") != release_bot():
        problems.append(
            f"the release author is {(release.get('author') or {}).get('login')}, not {release_bot()}"
        )
    if bool(release.get("prerelease")) != ("-" in version):
        problems.append(
            f"release prerelease flag is {release.get('prerelease')} for version {version}"
        )
    return problems


def check_release_commit(api: Api, sha: str) -> list[str]:
    """Problems with the release commit: author, parents and contents."""
    commit = api.get(f"commits/{sha}")
    ps = parents_of(commit)
    r = api.get(f"commits/{ps[1]}") if len(ps) == 2 else commit
    problems = []
    if commit_login(r) != release_bot():
        problems.append(
            f"the release commit is authored by {commit_login(r) or 'unknown'}, not {release_bot()}"
        )
    message = r["commit"]["message"]
    values = git_trailers(message)
    if len(values) != 1 or not TRAILER_VALUE_RE.match(values[0]):
        problems.append(
            f"the release commit carries no valid {TRAILER_NAME} trailer (found {values}); only releases made by the release flow can be published"
        )
    if "release:" in message:
        problems.append("the release commit message contains 'release:'")
    return problems


def provenance(
    api: Api,
    *,
    version: str,
    sha: str,
    ref: str,
    bootstrap_sdk: str,
    run_id: int | None = None,
) -> list[str]:
    """Every reason the dispatch must not publish; empty when the release is genuine."""
    problems: list[str] = []
    if bootstrap_sdk != "none":
        problems.append("a bootstrap dispatch never carries a release sha")
    if ref != "refs/heads/main":
        problems.append(f"the run ref is {ref}, expected refs/heads/main")
    if not re.fullmatch(r"\d+\.\d+\.\d+(-(alpha|beta|rc)\.\d+)?", version):
        problems.append(f"version {version!r} is not a release version")
        return problems
    tag = f"v{version}"
    resolved = resolve_tag(api, tag)
    if resolved != sha:
        problems.append(f"tag {tag} dereferences to {resolved or 'nothing'}, not {sha}")
    tags = [r["ref"].removeprefix("refs/tags/") for r in api.get("git/matching-refs/tags/v")]
    candidates = [t for t in tags if STABLE_TAG_RE.match(t) or PRE_TAG_RE.match(t)]
    if candidates and max(candidates, key=version_key) != tag:
        problems.append(
            f"{tag} is not the highest release tag ({max(candidates, key=version_key)})"
        )
    try:
        problems += check_release_object(api.get(f"releases/tags/{tag}"), version)
    except ApiError as exc:
        problems.append(f"the GitHub release for {tag} cannot be read: {exc}")
    try:
        if api.get(f"compare/main...{sha}").get("status") not in {"identical", "behind"}:
            problems.append(f"{sha[:9]} is not on main")
    except ApiError as exc:
        problems.append(f"{sha[:9]} cannot be compared with main: {exc}")
    try:
        problems += check_release_commit(api, sha)
        problems += [f"the release commit {p}" for p in check_versions(api, sha, version)[0]]
    except ApiError as exc:
        problems.append(f"the release commit cannot be read: {exc}")
    done = [
        r for r in release_runs(list_runs(api), version, run_id) if r.get("conclusion") == "success"
    ]
    if done:
        problems.append(f"release {version} was already published by run {done[0].get('id')}")
    return problems


def rehearsal_plan(*, event: str, head_ref: str, head_repo: str, repo: str) -> bool:
    """True when the release rehearsal should run.

    A schedule or a manual run always rehearses. A pull request rehearses only when it is
    the release PR branch of this repository; a fork or any other branch never does.
    """
    if event == "pull_request":
        return head_ref == RELEASE_BRANCH and head_repo == repo
    return event in {"schedule", "workflow_dispatch"}


def workflow_drift(api: Api, sha: str) -> list[str]:
    """Workflow and action files that differ between the release SHA and main (a warning, never red)."""

    def blobs(ref: str) -> dict[str, str]:
        """Map of path to blob SHA for a ref."""
        tree = api.get(f"git/trees/{ref}", recursive="1")["tree"]
        return {
            t["path"]: t["sha"]
            for t in tree
            if t["path"].startswith((".github/workflows/", ".github/actions/"))
        }

    a, b = blobs(sha), blobs("main")
    return sorted(p for p in set(a) | set(b) if a.get(p) != b.get(p))


# --------------------------------------------------------------------------- CLI
def _api(args: argparse.Namespace) -> Api:
    return Api(args.repo or os.environ["GITHUB_REPOSITORY"])


def _pr_env() -> dict[str, Any]:
    path = os.environ.get("GITHUB_EVENT_PATH")
    return json.loads(Path(path).read_text()) if path and Path(path).exists() else {}


def main(argv: list[str] | None = None) -> int:
    """Run the guard command; returns the process exit status."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default="")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("premerge")
    p = sub.add_parser("guard")
    p.add_argument("--sha", required=True)
    p.add_argument("--before", default="")
    p.add_argument("--recovery", action="store_true")
    p.add_argument("--dispatcher", default="")
    p = sub.add_parser("provenance")
    p.add_argument("--version", required=True)
    p.add_argument("--sha", required=True)
    p.add_argument("--ref", required=True)
    p.add_argument("--bootstrap-sdk", default="none")
    p.add_argument("--run-id", type=int)
    sub.add_parser("plan")
    p = sub.add_parser("runs")
    p.add_argument("--workflow", default="prod-release.yml")
    p.add_argument("--version", default="")
    p.add_argument("--exclude-run-id", type=int)
    p = sub.add_parser("ensure-tags")
    p.add_argument("--version", required=True)
    p.add_argument("--sha", required=True)
    p = sub.add_parser("release-notes")
    p.add_argument("--version", required=True)
    p.add_argument("--sha", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--recovery-by", default="")
    args = ap.parse_args(argv)
    fallback = os.environ.get("RELEASE_APPROVERS", "")
    try:
        return _run(args, fallback)
    except Red as exc:
        error(str(exc))
        return 1


def _run(args: argparse.Namespace, fallback: str) -> int:
    if args.cmd == "plan":
        go = rehearsal_plan(
            event=os.environ.get("EVENT_NAME", ""),
            head_ref=os.environ.get("HEAD_REF", ""),
            head_repo=os.environ.get("HEAD_REPO", ""),
            repo=os.environ.get("GITHUB_REPOSITORY", ""),
        )
        set_output("release", "true" if go else "false")
        summary(f"### Release rehearsal\n\n{'rehearsing' if go else 'nothing to rehearse'}")
        return 0
    api = _api(args)
    if args.cmd == "premerge":
        event = os.environ["EVENT_NAME"]
        ev = _pr_env()
        verdict = premerge(
            api,
            event=event,
            head_ref=os.environ.get("HEAD_REF", ""),
            head_repo=os.environ.get("HEAD_REPO", ""),
            repo=api.repo,
            pr_number=int(os.environ.get("PR_NUMBER") or 0),
            merge_head=(ev.get("merge_group") or {}).get("head_sha", ""),
            base_ref=(ev.get("merge_group") or {}).get("base_ref", ""),
            fallback_list=fallback,
        )
        summary(f"### Release PR gate\n\n{verdict}")
        return 0
    if args.cmd == "guard":
        payload = _pr_env() if os.environ.get("EVENT_NAME") == "push" else None
        if args.recovery:
            recovery_checks(api, args.sha, args.dispatcher, fallback)
        result = guard(
            api,
            sha=args.sha,
            before=args.before,
            payload=payload,
            recovery=args.recovery,
            dispatcher=args.dispatcher,
            fallback_list=fallback,
        )
        set_output("release", "true" if result.release else "false")
        set_output("version", result.version)
        set_output("sha", result.sha or args.sha)
        set_output("approvers", ",".join(result.approvers))
        if result.release:
            Path(os.environ.get("RUNNER_TEMP", ".")).joinpath("appendix.md").write_text(
                result.appendix, encoding="utf-8"
            )
            summary(
                f"### Release guard\n\nReleasing v{result.version} from PR #{result.pr}; approved by {', '.join(result.approvers)}; {result.note}"
            )
        else:
            summary(f"### Release guard\n\nNot releasing: {result.note}")
        return 0
    if args.cmd == "provenance":
        problems = provenance(
            api,
            version=args.version,
            sha=args.sha,
            ref=args.ref,
            bootstrap_sdk=args.bootstrap_sdk,
            run_id=args.run_id,
        )
        drift: list[str] = []
        drift_unread = ""
        try:
            drift = workflow_drift(api, args.sha)
        except ApiError as exc:
            drift_unread = f"the workflow comparison with main could not be read: {exc}"
        lines = (
            ["### Release provenance", ""]
            + [f"- FAIL: {p}" for p in problems]
            + (["- ok"] if not problems else [])
        )
        if drift_unread:
            lines.append(f"- warning: {drift_unread}")
        if drift:
            lines.append(
                f"- warning: workflows or actions differ between {args.sha[:9]} and main: {', '.join(drift[:10])}"
            )
        summary("\n".join(lines))
        if problems:
            raise Red("provenance failed:\n" + "\n".join(problems))
        return 0
    if args.cmd == "runs":
        runs = list_runs(api, args.workflow)
        if args.version:
            runs = release_runs(runs, args.version, args.exclude_run_id)
        emit(
            json.dumps(
                [
                    {
                        k: r.get(k)
                        for k in (
                            "id",
                            "display_title",
                            "status",
                            "conclusion",
                            "created_at",
                            "head_sha",
                        )
                    }
                    for r in runs
                ]
            )
        )
        return 0
    if args.cmd == "ensure-tags":
        tagger = {
            "name": os.environ["TAGGER_NAME"],
            "email": os.environ["TAGGER_EMAIL"],
            "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        done = ensure_tags(api, args.version, args.sha, tagger=tagger, message=f"v{args.version}")
        emit("created: " + (", ".join(done) or "nothing (already present)"))
        return 0
    if args.cmd == "release-notes":
        text = api.raw("contents/CHANGELOG.md", ref=args.sha)
        section = changelog.extract_section(text, args.version)
        if section is None:
            raise Red(f"no CHANGELOG section for v{args.version} at {args.sha[:9]}")
        merge = api.get(f"commits/{args.sha}")
        ps = parents_of(merge)
        pull_head = ps[1] if len(ps) == 2 else args.sha
        late = late_commits(api, pull_head, ps[0])
        body = section + render_appendix(late)
        if args.recovery_by:
            body += f"\nRecovery approved by {args.recovery_by}.\n"
        link = f"https://github.com/{api.repo}/blob/{args.sha}/CHANGELOG.md"
        Path(args.out).write_text(changelog.truncate_body(body, link), encoding="utf-8")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
