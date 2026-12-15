"""Release decision logic: schedule gate, requester, bump decision, stamp helpers, settings checks.

Every decision lives here, not in workflow YAML, so it is unit-tested as a table.
Standard library only; run as ``python3 dev-tools/release/release_decision.py <command>``.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from release_common import (
    RELEASE_BRANCH,
    SIX_FILES,
    TITLE_RE,
    TRAILER_VALUE_RE,
    VERSION_RE,
    Api,
    ApiError,
    Red,
    emit,
    error,
    latest_tags,
    lower,
    project_version,
    pypi_version,
    set_output,
    summary,
    version_key,
)

SECURITY_WORKFLOW = ".github/workflows/security-code.yml"
BOT_ACTOR = "github-actions[bot]"
CRON_HOUR = 8


# --------------------------------------------------------------------------- gate
def slot_date(event: str, started_at: dt.datetime | None, today: dt.date | None) -> dt.date:
    """The date of the cron slot: a delayed run still counts for the Monday it was scheduled for."""
    if today is not None:
        return today
    if started_at is None:
        raise Red("a schedule run needs --started-at or --today")
    return (started_at - dt.timedelta(hours=CRON_HOUR)).date()


def parse_iso(text: str) -> dt.datetime:
    """Parse an ISO 8601 timestamp, including a trailing ``Z``, to an aware datetime."""
    return (
        dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
        .astimezone(dt.timezone.utc)
        .replace(tzinfo=None)
    )


def gate(
    event: str, *, started_at: dt.datetime | None = None, today: dt.date | None = None
) -> tuple[bool, str]:
    """(proceed, reason): first Monday of the month for the schedule, always for a dispatch."""
    if event == "workflow_dispatch":
        return True, "manual dispatch"
    if event != "schedule":
        raise Red(f"release-pr runs only from schedule or workflow_dispatch, not {event}")
    day = slot_date(event, started_at, today)
    if day.weekday() == 0 and day.day <= 7:
        return True, f"first Monday of the month ({day.isoformat()})"
    return False, f"not the first Monday of the month ({day.isoformat()}, {day.strftime('%A')})"


def check_fresh(sha: str, main_tip: str) -> None:
    """Fail unless the run's checkout is the current tip of main."""
    if sha != main_tip:
        raise Red(
            f"this run's checkout ({sha[:9]}) is not current main ({main_tip[:9]}); dispatch a new run"
        )


# --------------------------------------------------------------------------- scan issue
def validate_scan_issue(api: Api, number: str) -> None:
    """Fail unless ``number`` names an open issue that is not a pull request."""
    if not number.isdigit():
        raise Red(f"scan_issue '{number}' is not an issue number")
    try:
        issue = api.get(f"issues/{number}")
    except ApiError as exc:
        raise Red(f"scan_issue #{number} cannot be read: {exc}") from exc
    if issue.get("pull_request") is not None:
        raise Red(f"scan_issue #{number} is a pull request")
    if issue.get("state") != "open":
        raise Red(f"scan_issue #{number} is not open")


# --------------------------------------------------------------------------- requester
def _manual(login: str) -> str:
    value = f"manual:{lower(login)}"
    if not TRAILER_VALUE_RE.match(value):
        raise Red(f"login '{login}' cannot be recorded as a requester")
    return value


def _on_main(api: Api, sha: str) -> bool:
    try:
        status = api.get(f"compare/main...{sha}").get("status")
    except ApiError:
        return False
    return status in {"identical", "behind"}


def derive_requester(
    *,
    event: str,
    actor: str,
    triggering_actor: str,
    run_attempt: str | int,
    scan_run_id: str = "",
    api: Api | None = None,
) -> str:
    """Value of the ``Release-Requested-By`` trailer. The person who runs it is the requester."""
    if int(run_attempt) != 1 or lower(triggering_actor) != lower(actor):
        return _manual(triggering_actor)
    if event == "schedule":
        return "schedule"
    if event != "workflow_dispatch":
        raise Red(f"no requester for event {event}")
    if not actor.endswith("[bot]"):
        return _manual(actor)
    if actor != BOT_ACTOR:
        raise Red(f"bot actor {actor} cannot request a release")
    return _scan_requester(scan_run_id, api)


def _scan_requester(scan_run_id: str, api: Api | None) -> str:
    if not scan_run_id.isdigit() or api is None:
        raise Red("a scan dispatch needs the numeric id of the dispatching security scan run")
    try:
        run = api.get(f"actions/runs/{scan_run_id}")
    except ApiError as exc:
        raise Red(f"cannot read scan run {scan_run_id}: {exc}") from exc
    if (run.get("repository") or {}).get("full_name", api.repo).lower() != api.repo.lower():
        raise Red("scan run belongs to another repository")
    if str(run.get("path", "")).split("@")[0] != SECURITY_WORKFLOW:
        raise Red("scan run is not the security scan workflow")
    if run.get("head_branch") != "main" or not _on_main(api, str(run.get("head_sha", ""))):
        raise Red("scan run is not on main")
    if run.get("status") != "in_progress":
        raise Red("scan run is not in progress; a completed run cannot show independence")
    event = run.get("event")
    trigger = (run.get("triggering_actor") or {}).get("login", "")
    actor = (run.get("actor") or {}).get("login", "")
    if event == "schedule":
        if int(run.get("run_attempt", 1)) == 1 and lower(trigger) == lower(actor):
            return "scan"
        return _manual(trigger)
    if event == "workflow_dispatch":
        return _manual(trigger)
    raise Red(f"scan run event '{event}' cannot show independence")


# --------------------------------------------------------------------------- classify
_CONVENTIONAL = re.compile(r"^(?P<type>[A-Za-z]+)(?:\((?P<scope>[^)]*)\))?(?P<bang>!)?:\s*\S")
_BREAKING_FOOTER = re.compile(r"^BREAKING[ -]CHANGE:", re.M)


def classify(subject: str, body: str = "") -> str:
    """Bump level of a commit under the repo's level-0 rules: major, minor, patch or none."""
    m = _CONVENTIONAL.match(subject)
    if not m:
        return "none"
    if m.group("bang") or _BREAKING_FOOTER.search(body):
        return "major"
    kind = m.group("type").lower()
    if kind == "feat":
        return "minor"
    if kind in {"fix", "perf"}:
        return "patch"
    return "none"


# --------------------------------------------------------------------------- decide
@dataclass
class Decision:
    """What the decision step tells the workflow to do next."""

    action: str  # nothing, keep, open, refresh, stop
    version: str = ""
    psr_flag: str = ""
    red: bool = False
    reason: str = ""
    note: str = ""
    check_same_tree: bool = False


def _stop(reason: str) -> Decision:
    return Decision("stop", red=True, reason=reason)


def _plus(version: str, kind: str) -> str:
    major, minor, patch = version_key(version)[:3]
    return {
        "major": f"{major + 1}.0.0",
        "minor": f"{major}.{minor + 1}.0",
        "patch": f"{major}.{minor}.{patch + 1}",
    }[kind]


def decide(
    *,
    event: str,
    origin: str = "manual",
    force: str = "auto",
    pre_kind: str = "rc",
    latest: str,
    pre_latest: str | None = None,
    pyproject: str,
    psr_auto: str = "",
    psr_forced: str = "",
    psr_pre: str = "",
    commits_since_l: int,
    commits_since_p: int | None = None,
    open_title: str | None = None,
    same_tree: bool | None = None,
) -> Decision:
    """The release decision, in the order of the design's rules."""
    pre_latest = pre_latest or latest
    for label, value in (("auto", psr_auto), ("forced", psr_forced), ("prerelease", psr_pre)):
        if value and not VERSION_RE.match(value):
            return _stop(
                f"Unexpected version output from the version tool ({label}): {value.strip()[:300]}"
            )
    if pyproject != pre_latest:
        return _stop(f"pyproject.toml has {pyproject} but the latest tag is v{pre_latest}")
    scan = event == "workflow_dispatch" and origin == "scan"
    if event == "schedule" and force != "auto":
        return _stop("a schedule run takes no force level")
    if scan and force != "auto":
        return _stop("a scan dispatch must use force_level auto")
    if event not in {"schedule", "workflow_dispatch"}:
        return _stop(f"unsupported event {event}")
    if commits_since_p is None:
        commits_since_p = commits_since_l

    target = ""
    psr_flag = ""
    latest_key = version_key(latest)
    if force == "prerelease":
        if pre_kind not in {"alpha", "beta", "rc"}:
            return _stop(f"bad prerelease token {pre_kind}")
        if commits_since_p == 0:
            return Decision("nothing", reason="no commits since the latest tag")
        if not psr_pre:
            return _stop("Unexpected version output from the version tool: empty (prerelease)")
        target = psr_pre
        psr_flag = f"--as-prerelease --prerelease-token {pre_kind}"
        if version_key(target) <= version_key(pre_latest):
            return _stop(f"pre-release target {target} is not above the latest tag v{pre_latest}")
    elif force in {"major", "minor", "patch"}:
        if commits_since_l == 0:
            return Decision("nothing", reason="no commits since the latest release")
        if not psr_forced:
            return _stop("Unexpected version output from the version tool: empty (forced)")
        target = psr_forced
        psr_flag = f"--{force}"
        if version_key(target) <= latest_key:
            return _stop(f"forced {force} target {target} is not above v{latest}")
    elif scan:
        if commits_since_l == 0:
            return Decision("nothing", reason="no commits since the latest release")
        if not psr_auto:
            return _stop("Unexpected version output from the version tool: empty")
        if version_key(psr_auto) > latest_key:
            target = psr_auto
        else:
            target = _plus(latest, "patch")
            psr_flag = "--patch"
    else:
        if not psr_auto:
            return _stop("Unexpected version output from the version tool: empty")
        if version_key(psr_auto) <= latest_key:
            return Decision("nothing", reason="no releasable commits")
        target = psr_auto

    if (event == "schedule" or scan) and version_key(target)[0] > latest_key[0]:
        return _stop(
            f"v{target} is a major release; a maintainer cuts it by dispatching with origin manual"
        )

    if open_title is None:
        return Decision("open", target, psr_flag, reason=f"open the release PR for v{target}")
    m = TITLE_RE.match(open_title)
    if not m:
        return _stop(f"open release PR title '{open_title}' is not a release title")
    open_version = m.group(1)
    ok, tk = version_key(open_version), version_key(target)
    if ok <= latest_key:
        return Decision(
            "refresh", target, psr_flag, reason=f"open PR v{open_version} is not above v{latest}"
        )
    if ok > tk:
        note = ""
        if force != "auto" and not scan:
            note = f"requested {force}, ignored: open PR v{open_version} is higher; a dispatch never lowers it, close the PR to lower"
        elif "-" in open_version and "-" not in target:
            note = f"no stable v{target} ships until the open pre-release PR v{open_version} is resolved"
        return Decision(
            "keep", open_version, reason=f"open PR v{open_version} is above v{target}", note=note
        )
    if ok == tk:
        if scan:
            return Decision(
                "keep", open_version, reason=f"open PR v{open_version} already covers the scan"
            )
        if same_tree is True:
            return Decision("keep", open_version, reason=f"open PR v{open_version} is identical")
        return Decision(
            "refresh",
            target,
            psr_flag,
            reason=f"open PR v{open_version} may be stale",
            check_same_tree=same_tree is None,
        )
    return Decision(
        "refresh", target, psr_flag, reason=f"open PR v{open_version} is below v{target}"
    )


# --------------------------------------------------------------------------- stamp helpers
_DATE_HEADING = re.compile(r"^(## v\S+) \(\d{4}-\d{2}-\d{2}\)$", re.M)


def _normalise_for_compare(name: str, text: str) -> str:
    return _DATE_HEADING.sub(r"\1", text) if name == "CHANGELOG.md" else text


def same_tree(local: dict[str, str], other: dict[str, str]) -> bool:
    """True when the six stamped files agree, ignoring the date in the CHANGELOG heading."""
    return all(
        _normalise_for_compare(n, local.get(n, ""))
        == _normalise_for_compare(n, other.get(n, "<missing>"))
        for n in SIX_FILES
    )


def stamp_lock(text: str, version: str) -> str:
    """Set the ``orb-py`` package version in uv.lock: exactly one block, exactly one changed line."""
    wanted = pypi_version(version)
    lines = text.split("\n")
    hits = [
        i
        for i, line in enumerate(lines)
        if line == 'name = "orb-py"' and i > 0 and lines[i - 1] == "[[package]]"
    ]
    if len(hits) != 1:
        raise Red(f"expected one orb-py package block in uv.lock, found {len(hits)}")
    i = hits[0] + 1
    if not re.fullmatch(r'version = "[^"]+"', lines[i]):
        raise Red(f"line after the orb-py name is not a version line: {lines[i]!r}")
    lines[i] = f'version = "{wanted}"'
    return "\n".join(lines)


def lock_diff_problems(diff: str, version: str) -> list[str]:
    """Problems with a git diff of uv.lock; empty when it is exactly the orb-py version line."""
    removed = [ln[1:] for ln in diff.split("\n") if ln.startswith("-") and not ln.startswith("---")]
    added = [ln[1:] for ln in diff.split("\n") if ln.startswith("+") and not ln.startswith("+++")]
    if len(removed) != 1 or len(added) != 1:
        return [
            f"uv.lock: expected one removed and one added line, found {len(removed)} and {len(added)}"
        ]
    problems = []
    if not re.fullmatch(r'version = "[^"]+"', removed[0]):
        problems.append(f"uv.lock: the removed line is not a version line: {removed[0][:80]!r}")
    wanted = f'version = "{pypi_version(version)}"'
    if added[0] != wanted:
        problems.append(f"uv.lock: the added line is {added[0][:80]!r}, expected {wanted!r}")
    return problems


def changed_set(names: list[str]) -> list[str]:
    """Problems with the set of changed files; empty when exactly the six stamped files changed."""
    got, want = sorted(set(names)), sorted(SIX_FILES)
    problems = []
    if missing := [n for n in want if n not in got]:
        problems.append(f"missing: {', '.join(missing)}")
    if extra := [n for n in got if n not in want]:
        problems.append(f"unexpected: {', '.join(extra)}")
    return problems


# --------------------------------------------------------------------------- settings checks
def _rule_types(rs: dict[str, Any]) -> set[str]:
    return {r.get("type") for r in rs.get("rules", [])}


def check_ruleset(
    rs: dict[str, Any],
    *,
    target: str,
    include: list[str],
    rules: set[str],
    require_bypass: int | None = None,
    exclude_empty: bool = True,
) -> list[str]:
    """Problems found when a ruleset differs from the required target, includes and rules."""
    problems = []
    if rs.get("target") != target:
        problems.append(f"target is {rs.get('target')}, expected {target}")
    if rs.get("enforcement") != "active":
        problems.append(f"enforcement is {rs.get('enforcement')}, expected active")
    ref = (rs.get("conditions") or {}).get("ref_name") or {}
    if sorted(ref.get("include", [])) != sorted(include):
        problems.append(f"include is {ref.get('include')}, expected {include}")
    if exclude_empty and ref.get("exclude"):
        problems.append(f"exclude must be empty, got {ref.get('exclude')}")
    if _rule_types(rs) != rules:
        problems.append(f"rules are {sorted(_rule_types(rs))}, expected {sorted(rules)}")
    if require_bypass is not None:
        problems += check_bypass(rs, require_bypass)
    return problems


def check_bypass(rs: dict[str, Any], app_id: int) -> list[str]:
    """Problems with the ruleset's bypass list; only the release App may bypass."""
    actors = rs.get("bypass_actors")
    if actors is None:
        return ["bypass not visible: use an admin credential"]
    want = [{"actor_id": app_id, "actor_type": "Integration", "bypass_mode": "always"}]
    got = [{k: a.get(k) for k in ("actor_id", "actor_type", "bypass_mode")} for a in actors]
    return [] if got == want else [f"bypass actors are {got}, expected {want}"]


RULESETS: dict[str, dict[str, Any]] = {
    "release-branch": dict(
        target="branch",
        include=[f"refs/heads/{RELEASE_BRANCH}"],
        rules={"creation", "update", "non_fast_forward"},
    ),
    "release-tags": dict(
        target="tag",
        include=["refs/tags/v*", "refs/tags/sdk/go/v*"],
        rules={"creation", "update", "deletion", "non_fast_forward"},
    ),
    "docs-branch": dict(
        target="branch",
        include=["refs/heads/gh-pages"],
        rules={"creation", "update", "deletion", "non_fast_forward"},
    ),
}
REQUIRED_CONTEXTS = ["CI Passed", "Ruff (Code Quality)", "Validate Workflow Files", "SDK CI Passed"]
PUBLISH_ENVIRONMENTS = [
    "pypi",
    "npmjs",
    "nuget",
    "maven-central",
    "github-pages",
    "testpypi",
    "orb-cicd",
]


def fetch_ruleset(api: Api, name: str) -> dict[str, Any]:
    """The named ruleset with its rules, or a failure when it does not exist."""
    for item in api.get("rulesets"):
        if item.get("name") == name:
            return api.get(f"rulesets/{item['id']}")
    raise Red(f"ruleset '{name}' does not exist")


def check_required_contexts(rs: dict[str, Any]) -> list[str]:
    """Problems with the required status check contexts of a ruleset."""
    found: set[str] = set()
    for rule in rs.get("rules", []):
        if rule.get("type") == "required_status_checks":
            found |= {
                c.get("context")
                for c in rule.get("parameters", {}).get("required_status_checks", [])
            }
    return [
        f"required check '{c}' is missing from the ruleset"
        for c in REQUIRED_CONTEXTS
        if c not in found
    ]


def check_environment_policies(name: str, policies: dict[str, Any]) -> list[str]:
    """Problems with the deployment branch policies of an environment."""
    items = policies.get("branch_policies", [])
    got = [(p.get("name"), p.get("type", "branch")) for p in items]
    if got != [("main", "branch")]:
        return [f"environment {name} policies are {got}, expected only main (branch)"]
    return []


def check_sdk_bootstrap(env: dict[str, Any]) -> list[str]:
    """Problems with the required reviewers of the SDK bootstrap environment."""
    rules = env.get("protection_rules", []) or []
    reviewers = [r for r in rules if r.get("type") == "required_reviewers"]
    if not reviewers or not reviewers[0].get("reviewers"):
        return ["environment sdk-bootstrap has no required reviewers"]
    if not reviewers[0].get("prevent_self_review"):
        return ["environment sdk-bootstrap does not prevent self review"]
    return []


def check_app_permissions(installation: dict[str, Any]) -> list[str]:
    """Problems with the permissions granted to the release App installation."""
    want = {"contents": "write", "metadata": "read", "pull_requests": "write"}
    got = installation.get("permissions", {})
    problems = [
        f"{k} missing or wrong (have {got.get(k)}, need {v})"
        for k, v in want.items()
        if got.get(k) != v
    ]
    problems += [f"extra permission {k}: {v}" for k, v in got.items() if k not in want]
    return problems


def run_settings_check(api: Api, args: argparse.Namespace) -> list[str]:
    """Run the settings checks selected by the arguments; returns the problems."""
    problems: list[str] = []
    if args.ruleset == "main-merge-requirements":
        rs = fetch_ruleset(api, "main-merge-requirements")
        if args.required_contexts:
            problems += check_required_contexts(rs)
        if args.require_no_bypass:
            actors = rs.get("bypass_actors")
            if actors is None:
                problems.append("bypass not visible: use an admin credential")
            elif actors:
                problems.append(f"bypass actors remain: {actors}")
    elif args.ruleset:
        rs = fetch_ruleset(api, args.ruleset)
        problems += check_ruleset(rs, require_bypass=args.require_bypass, **RULESETS[args.ruleset])
    if args.environments or args.sdk_bootstrap:
        for name in () if args.sdk_bootstrap and not args.environments else PUBLISH_ENVIRONMENTS:
            try:
                problems += check_environment_policies(
                    name, api.get(f"environments/{name}/deployment-branch-policies")
                )
            except ApiError as exc:
                problems.append(f"environment {name} cannot be read: {exc}")
        try:
            problems += check_sdk_bootstrap(api.get("environments/sdk-bootstrap"))
        except ApiError as exc:
            problems.append(f"environment sdk-bootstrap cannot be read: {exc}")
    if args.app_permissions:
        problems += check_app_permissions(json.loads(Path(args.app_permissions).read_text()))
    if args.absent_environment:
        try:
            api.get(f"environments/{args.absent_environment}")
            problems.append(f"environment {args.absent_environment} still exists")
        except ApiError as exc:
            if exc.status != 404:
                problems.append(f"cannot read environment {args.absent_environment}: {exc}")
    return problems


# --------------------------------------------------------------------------- CLI
def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout  # noqa: S603, S607


def _bool_flag(text: str) -> bool | None:
    return {"true": True, "false": False}.get(text.lower())


def _api(args: argparse.Namespace) -> Api:
    return Api(args.repo or os.environ["GITHUB_REPOSITORY"])


def main(argv: list[str] | None = None) -> int:
    """Run the decision or settings-check command; returns the process exit status."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default="")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("gate")
    p.add_argument("--event", required=True)
    p.add_argument("--started-at", default="")
    p.add_argument("--today", default="")
    p.add_argument("--sha", default="")
    p.add_argument("--scan-issue", default="")

    p = sub.add_parser("requester")
    p.add_argument("--event", required=True)
    p.add_argument("--actor", required=True)
    p.add_argument("--triggering-actor", required=True)
    p.add_argument("--run-attempt", required=True)
    p.add_argument("--scan-run-id", default="")

    p = sub.add_parser("classify")
    p.add_argument("--subject", required=True)
    p.add_argument("--body", default="")

    sub.add_parser("collect")

    p = sub.add_parser("decide")
    p.add_argument("--event", required=True)
    p.add_argument("--origin", default="manual")
    p.add_argument("--force", default="auto")
    p.add_argument("--token", default="rc")
    p.add_argument("--latest", required=True)
    p.add_argument("--pre-latest", default="")
    p.add_argument("--pyproject", required=True)
    p.add_argument("--psr-auto", default="")
    p.add_argument("--psr-forced", default="")
    p.add_argument("--psr-pre", default="")
    p.add_argument("--commits-since-l", type=int, required=True)
    p.add_argument("--commits-since-p", type=int)
    p.add_argument("--open-title", default="")
    p.add_argument("--same-tree", default="unknown")

    p = sub.add_parser("same-tree")
    p.add_argument("--against", required=True)

    p = sub.add_parser("stamp-lock")
    p.add_argument("--version", required=True)
    p.add_argument("--file", default="uv.lock")

    p = sub.add_parser("changed-set")
    p.add_argument("--diff-out", default="release.diff")
    p.add_argument(
        "--version", help="when given, uv.lock must differ only in the orb-py version line"
    )

    p = sub.add_parser("scan-issue")
    p.add_argument("--number", required=True)

    p = sub.add_parser("settings-check")
    p.add_argument("--ruleset", default="")
    p.add_argument("--require-bypass", type=int)
    p.add_argument("--require-no-bypass", action="store_true")
    p.add_argument("--required-contexts", action="store_true")
    p.add_argument("--environments", action="store_true")
    p.add_argument("--sdk-bootstrap", action="store_true")
    p.add_argument("--app-permissions", default="")
    p.add_argument("--absent-environment", default="")

    args = ap.parse_args(argv)
    try:
        return _dispatch(args)
    except Red as exc:
        error(str(exc))
        return 1


def _dispatch(args: argparse.Namespace) -> int:
    if args.cmd == "gate":
        started = parse_iso(args.started_at) if args.started_at else None
        today = dt.date.fromisoformat(args.today) if args.today else None
        api = None
        if args.event == "schedule" and started is None and today is None:
            api = _api(args)
            started = parse_iso(
                api.get(f"actions/runs/{os.environ['GITHUB_RUN_ID']}")["run_started_at"]
            )
        if args.sha:
            api = api or _api(args)
            check_fresh(args.sha, api.get("git/ref/heads/main")["object"]["sha"])
        if args.scan_issue:
            validate_scan_issue(api or _api(args), args.scan_issue)
        proceed, reason = gate(args.event, started_at=started, today=today)
        set_output("proceed", "true" if proceed else "false")
        summary(f"### Schedule gate\n\n{reason}: {'proceed' if proceed else 'skip'}")
        return 0
    if args.cmd == "requester":
        api = _api(args) if args.scan_run_id else None
        value = derive_requester(
            event=args.event,
            actor=args.actor,
            triggering_actor=args.triggering_actor,
            run_attempt=args.run_attempt,
            scan_run_id=args.scan_run_id,
            api=api,
        )
        set_output("requester", value)
        summary(f"Requester: `{value}`")
        return 0
    if args.cmd == "classify":
        emit(classify(args.subject, args.body))
        return 0
    if args.cmd == "collect":
        tags = _git("tag", "--merged", "HEAD").split()
        latest, pre_latest = latest_tags(tags)
        if latest is None:
            raise Red("no stable release tag is reachable from HEAD")
        since_l = int(_git("rev-list", "--count", f"v{latest}..HEAD").strip())
        since_p = int(_git("rev-list", "--count", f"v{pre_latest}..HEAD").strip())
        py = project_version(Path("pyproject.toml").read_text(encoding="utf-8"))
        for k, v in {
            "latest": latest,
            "pre_latest": pre_latest,
            "pyproject": py,
            "commits_since_l": since_l,
            "commits_since_p": since_p,
        }.items():
            set_output(k, str(v))
        return 0
    if args.cmd == "decide":
        result = decide(
            event=args.event,
            origin=args.origin,
            force=args.force,
            pre_kind=args.token,
            latest=args.latest,
            pre_latest=args.pre_latest or None,
            pyproject=args.pyproject,
            psr_auto=args.psr_auto,
            psr_forced=args.psr_forced,
            psr_pre=args.psr_pre,
            commits_since_l=args.commits_since_l,
            commits_since_p=args.commits_since_p,
            open_title=args.open_title or None,
            same_tree=_bool_flag(args.same_tree),
        )
        for k, v in {
            "action": result.action,
            "version": result.version,
            "psr_flag": result.psr_flag,
            "check_same_tree": str(result.check_same_tree).lower(),
            "reason": result.reason,
        }.items():
            set_output(k, v)
        lines = [
            f"### Release decision\n\n- action: `{result.action}`",
            f"- version: `{result.version or '-'}`",
            f"- reason: {result.reason}",
        ]
        if result.note:
            lines.append(f"- note: {result.note}")
        summary("\n".join(lines))
        if result.red:
            error(result.reason)
            return 1
        return 0
    if args.cmd == "same-tree":
        local = {n: Path(n).read_text(encoding="utf-8") for n in SIX_FILES}
        other = {}
        for n in SIX_FILES:
            try:
                other[n] = _git("show", f"{args.against}:{n}")
            except subprocess.CalledProcessError:
                other[n] = "<missing>"
        same = same_tree(local, other)
        set_output("same_tree", "true" if same else "false")
        return 0
    if args.cmd == "stamp-lock":
        path = Path(args.file)
        text = path.read_text(encoding="utf-8")
        new = stamp_lock(text, args.version)
        path.write_text(new, encoding="utf-8")
        return 0
    if args.cmd == "changed-set":
        names = _git("diff", "HEAD", "--name-only").split()
        problems = changed_set(names)
        if args.version and not problems:
            problems = lock_diff_problems(_git("diff", "HEAD", "--", "uv.lock"), args.version)
        if problems:
            raise Red("unexpected set of changed files: " + "; ".join(problems))
        Path(args.diff_out).write_text(_git("diff", "HEAD"), encoding="utf-8")
        set_output("diff", args.diff_out)
        return 0
    if args.cmd == "scan-issue":
        validate_scan_issue(_api(args), args.number)
        return 0
    if args.cmd == "settings-check":
        problems = run_settings_check(_api(args), args)
        for item in problems:
            error(item)
        if not problems:
            emit("settings check passed")
        return 1 if problems else 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
