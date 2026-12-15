"""Release reporting: alerts on the tracking issue and drift checks of the published state.

Checks return findings; ``post`` writes each one as a single de-duplicated comment on
the tracking issue. With ``--dry-run`` nothing is posted and the findings are printed.
Standard library only; run as ``python3 dev-tools/release/release_watch.py <command>``.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_decision as decision
import release_guard as guard
from release_common import (
    RELEASE_BRANCH,
    TITLE_RE,
    Api,
    ApiError,
    Red,
    emit,
    error,
    latest_tags,
    summary,
    version_key,
)

ISSUE_TITLE = "Release automation needs attention"
ISSUE_LABEL = "release"
WATCHED_WORKFLOWS = {
    "release-pr.yml": "Release PR",
    "release-tag.yml": "Release Tag",
    "prod-release.yml": "Release Pipeline",
}
UNRELEASED_AFTER = dt.timedelta(hours=2)
VERIFY_AFTER = dt.timedelta(minutes=30)
DEV_VERSION_RE = re.compile(r"-dev\.\d+$")
KNOWN_UNTAGGED = Path(__file__).with_name("ghpackages_known_untagged.json")
PAGES_DEPLOY_GRACE = dt.timedelta(hours=1)


@dataclass
class Finding:
    """One drift or staleness finding, reported as an issue comment."""

    kind: str
    subject: str
    text: str
    week: bool = False

    def key(self, today: dt.date) -> str:
        """Key that identifies the finding so a repeat is not reported twice."""
        suffix = today.strftime("%G-W%V") if self.week else self.subject
        return f"{self.kind}:{suffix}"


Http = Callable[[str, dict[str, str] | None], "tuple[int, bytes]"]


def http_get(url: str, headers: dict[str, str] | None = None) -> tuple[int, bytes]:
    """GET a URL and return (status, body); a failed connection gives status 0."""
    if not url.startswith("https://"):
        raise ValueError(f"only https URLs are fetched, got {url.split(':', 1)[0]}")
    req = urllib.request.Request(  # noqa: S310 - only https URLs reach this point
        url, headers={"User-Agent": "orb-release-tools", **(headers or {})}
    )
    try:
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except urllib.error.URLError:
        return 0, b""


def parse_time(text: str) -> dt.datetime:
    """Parse an API timestamp to an aware datetime."""
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(dt.timezone.utc)


def _tags(api: Api) -> list[str]:
    return [r["ref"].removeprefix("refs/tags/") for r in api.get("git/matching-refs/tags/v")]


# --------------------------------------------------------------------------- workflow checks
def check_failed_runs(api: Api, now: dt.datetime, days: int = 7) -> tuple[list[Finding], list[str]]:
    """(failed-run findings, superseded run URLs). Branch runs never alert; cancelled runs are listed apart."""
    findings: list[Finding] = []
    superseded: list[str] = []
    since = now - dt.timedelta(days=days)
    for wf, label in WATCHED_WORKFLOWS.items():
        runs = (
            guard.list_runs(api, wf)
            if wf == "prod-release.yml"
            else api.paginate(f"actions/workflows/{wf}/runs", key="workflow_runs", branch="main")
        )
        for run in runs:
            if parse_time(run["created_at"]) < since:
                continue
            title = run.get("display_title", "")
            if run.get("conclusion") == "cancelled":
                superseded.append(run.get("html_url", str(run.get("id"))))
                continue
            if run.get("conclusion") not in {"failure", "timed_out"}:
                continue
            if wf == "prod-release.yml" and not (
                re.fullmatch(r"Release \d+\.\d+\.\d+(-\w+\.\d+)?", title)
                or title.startswith("Bootstrap ")
            ):
                continue
            findings.append(
                Finding(
                    "failed-run",
                    f"{wf}:{run['id']}",
                    f"{label} run failed: {run.get('html_url')} ({title})",
                )
            )
    return findings, superseded


def check_stale_pr(api: Api, now: dt.datetime, stale_days: int = 7) -> list[Finding]:
    """Findings for a release pull request open longer than ``stale_days``."""
    out = []
    for pr in api.get("pulls", state="open", head=f"{api.repo.split('/')[0]}:{RELEASE_BRANCH}"):
        age = now - parse_time(pr["created_at"])
        if age > dt.timedelta(days=stale_days):
            out.append(
                Finding(
                    "stale-pr",
                    f"#{pr['number']}",
                    f"Release PR #{pr['number']} ({pr['title']}) has been open for {age.days} days",
                    week=True,
                )
            )
    return out


def check_obsolete_pr(api: Api, assume_latest_tag: str = "") -> list[Finding]:
    """Findings for an open release pull request at or below the latest tag."""
    latest = assume_latest_tag.lstrip("v") or latest_tags(_tags(api))[1]
    out = []
    for pr in api.get("pulls", state="open", head=f"{api.repo.split('/')[0]}:{RELEASE_BRANCH}"):
        m = TITLE_RE.match(pr["title"])
        if m and latest and version_key(m.group(1)) <= version_key(latest):
            out.append(
                Finding(
                    "obsolete-pr",
                    f"#{pr['number']}",
                    f"Release PR #{pr['number']} v{m.group(1)} is at or below the latest tag v{latest}; close it",
                )
            )
    return out


def check_missing_schedule(api: Api, today: dt.date) -> list[Finding]:
    """Monday in days 8-14 with no scheduled release-pr run in days 1-7 of the month."""
    if today.weekday() != 0 or not 8 <= today.day <= 14:
        return []
    start = today.replace(day=1)
    runs = api.paginate(
        "actions/workflows/release-pr.yml/runs",
        key="workflow_runs",
        event="schedule",
        branch="main",
    )
    for run in runs:
        created = parse_time(run["created_at"]).date()
        if start <= created <= start.replace(day=7):
            return []
    return [
        Finding(
            "missing-schedule",
            today.isoformat(),
            f"No scheduled Release PR run was found for {start.strftime('%B %Y')}",
            week=True,
        )
    ]


def check_unreleased_merge(
    api: Api, now: dt.datetime, assume_no_tag: bool = False
) -> list[Finding]:
    """Findings for a merged release pull request that never produced a tag."""
    pulls = api.get(
        "pulls",
        state="closed",
        head=f"{api.repo.split('/')[0]}:{RELEASE_BRANCH}",
        sort="updated",
        direction="desc",
    )
    merged = [p for p in pulls if p.get("merged_at")]
    if not merged:
        return []
    pr = max(merged, key=lambda p: p["merged_at"])
    m = TITLE_RE.match(pr["title"])
    if not m or now - parse_time(pr["merged_at"]) < UNRELEASED_AFTER:
        return []
    tag = f"v{m.group(1)}"
    if not assume_no_tag and guard.resolve_tag(api, tag):
        return []
    sha = pr["merge_commit_sha"]
    return [
        Finding(
            "unreleased-merge",
            tag,
            f"Release PR #{pr['number']} merged but {tag} does not exist. Run Release Tag with sha={sha} (dry_run first).",
        )
    ]


def check_settings_drift(api: Api) -> list[Finding]:
    """Findings for rulesets that differ from the required ones."""
    problems: list[str] = []
    for name in ("release-branch", "release-tags", "docs-branch"):
        try:
            problems += [
                f"{name}: {p}"
                for p in decision.check_ruleset(
                    decision.fetch_ruleset(api, name), **decision.RULESETS[name]
                )
            ]
        except Red as exc:
            problems.append(str(exc))
    try:
        problems += decision.check_required_contexts(
            decision.fetch_ruleset(api, "main-merge-requirements")
        )
    except Red as exc:
        problems.append(str(exc))
    for env in decision.PUBLISH_ENVIRONMENTS:
        try:
            problems += decision.check_environment_policies(
                env, api.get(f"environments/{env}/deployment-branch-policies")
            )
        except ApiError as exc:
            problems.append(f"environment {env} cannot be read: {exc}")
    try:
        problems += decision.check_sdk_bootstrap(api.get("environments/sdk-bootstrap"))
    except ApiError as exc:
        problems.append(f"environment sdk-bootstrap cannot be read: {exc}")
    return [Finding("settings-drift", p[:80], f"Settings drift: {p}") for p in problems]


# --------------------------------------------------------------------------- published-state checks
def latest_release_version(api: Api) -> str:
    """Version of the latest published release."""
    return api.get("releases/latest")["tag_name"].lstrip("v")


def check_ghcr_drift(
    run: Callable[[list[str]], tuple[int, str]],
    version: str,
    owner_repo: str = "finos/open-resource-broker",
) -> list[Finding]:
    """The version and latest tags agree and both carry the prod-release attestation; the chart too."""
    image = f"ghcr.io/{owner_repo}"
    problems: list[str] = []
    digests = {}
    for tag in (version, "latest"):
        rc, out = run(
            [
                "docker",
                "buildx",
                "imagetools",
                "inspect",
                f"{image}:{tag}",
                "--format",
                "{{json .Manifest}}",
            ]
        )
        try:
            digests[tag] = json.loads(out)["digest"] if rc == 0 else ""
        except (json.JSONDecodeError, KeyError):
            digests[tag] = ""
        if not digests[tag]:
            problems.append(f"cannot read the digest of {image}:{tag}")
    if all(digests.values()) and digests[version] != digests["latest"]:
        problems.append(
            f"{image}:latest ({digests['latest'][:19]}) is not {version} ({digests[version][:19]})"
        )
    signer = f"{owner_repo}/.github/workflows/prod-release.yml"
    for tag, digest in digests.items():
        if not digest:
            continue
        rc, out = run(
            [
                "gh",
                "attestation",
                "verify",
                f"oci://{image}@{digest}",
                "--repo",
                owner_repo,
                "--signer-workflow",
                signer,
                "--source-ref",
                "refs/heads/main",
            ]
        )
        if rc != 0:
            problems.append(
                f"attestation of {image}:{tag} does not verify against {signer} on refs/heads/main: {out.strip()[:200]}"
            )
    chart = f"oci://ghcr.io/{owner_repo.split('/', maxsplit=1)[0]}/charts/orb"
    rc, out = run(
        [
            "gh",
            "attestation",
            "verify",
            f"{chart}:{version}",
            "--repo",
            owner_repo,
            "--signer-workflow",
            f"{owner_repo}/.github/workflows/helm-chart-publish.yml",
            "--source-ref",
            f"refs/tags/v{version}",
        ]
    )
    if rc != 0:
        problems.append(
            f"the Helm chart attestation for {version} does not verify: {out.strip()[:200]}"
        )
    return [Finding("ghcr-drift", p[:80], f"Published image drift: {p}") for p in problems]


def is_dev_version(version: str) -> bool:
    """True for a development version string."""
    return bool(DEV_VERSION_RE.search(version))


def list_feed(http: Http, family: str, package: str, token: str) -> list[str]:
    """Versions of one GitHub Packages package through the registry protocol endpoint."""
    headers = {"Authorization": f"Bearer {token}"}
    if family == "npm":
        status, body = http(f"https://npm.pkg.github.com/{package.replace('/', '%2f')}", headers)
        if status != 200:
            raise Red(f"cannot list {package} on npm.pkg.github.com (HTTP {status})")
        return sorted(json.loads(body).get("versions", {}))
    if family == "maven":
        group, artifact = package.split(":")
        url = f"https://maven.pkg.github.com/finos/open-resource-broker/{group.replace('.', '/')}/{artifact}/maven-metadata.xml"
        import base64

        headers = {
            "Authorization": "Basic "
            + base64.b64encode(f"x-access-token:{token}".encode()).decode()
        }
        status, body = http(url, headers)
        if status != 200:
            raise Red(f"cannot list {package} on maven.pkg.github.com (HTTP {status})")
        found = re.findall(r"<version>([^<]+)</version>", body.decode())
        if not found:
            raise Red(f"maven-metadata.xml of {package} has no versions")
        return found
    import base64

    headers = {
        "Authorization": "Basic " + base64.b64encode(f"x-access-token:{token}".encode()).decode()
    }
    status, body = http(
        f"https://nuget.pkg.github.com/finos/download/{package.lower()}/index.json", headers
    )
    if status != 200:
        raise Red(f"cannot list {package} on nuget.pkg.github.com (HTTP {status})")
    return list(json.loads(body)["versions"])


def check_ghpackages_drift(
    http: Http,
    packages: dict[str, list[str]],
    tags: set[str],
    *,
    token: str,
    known: list[dict[str, str]],
    must_have: str = "",
) -> list[Finding]:
    """Every release version on the feeds has a tag or is a recorded historical entry."""
    problems: list[str] = []
    for family, names in packages.items():
        for package in names:
            try:
                versions = list_feed(http, family, package, token)
            except (Red, ValueError, KeyError, json.JSONDecodeError) as exc:
                problems.append(f"{package}: {exc}")
                continue
            for v in versions:
                if is_dev_version(v) or f"v{v}" in tags:
                    continue
                if any(k["package"] == package and k["version"] == v for k in known):
                    continue
                problems.append(f"{package} {v} is on GitHub Packages without a tag v{v}")
            if must_have and must_have not in versions:
                problems.append(f"{package} does not list the release {must_have}")
    return [Finding("ghpackages-drift", p[:80], f"GitHub Packages drift: {p}") for p in problems]


def pages_mismatch(api: Api, http: Http, site_url: str) -> str:
    """Empty when the live versions.json equals the gh-pages tip's, else the difference."""
    tip = json.loads(api.raw("contents/versions.json", ref="gh-pages"))
    status, body = http(
        f"{site_url.rstrip('/')}/versions.json?nocache={int(dt.datetime.now().timestamp())}",
        {"Cache-Control": "no-cache"},
    )
    if status != 200:
        return f"live site answers HTTP {status}"
    return "" if json.loads(body) == tip else "live versions.json differs from the gh-pages tip"


def check_pages_drift(mismatch: str, previous_mismatch: bool) -> list[Finding]:
    """A mismatch alerts only when the previous daily run saw one too."""
    if mismatch and previous_mismatch:
        return [
            Finding(
                "pages-drift",
                mismatch[:60],
                f"Docs site drift persisted across two runs: {mismatch}",
            )
        ]
    return []


def check_release_object_drift(api: Api, http: Http, version: str) -> list[Finding]:
    """Findings for a published release whose object no longer matches its tag."""
    from verify_release import release_object_problems

    return [
        Finding("release-object-drift", p[:80], f"Release object drift for v{version}: {p}")
        for p in release_object_problems(api, http, version)
    ]


def check_verify_missing(api: Api, now: dt.datetime) -> list[Finding]:
    """Findings for a release that was published and never verified."""
    verify = [
        r
        for r in api.paginate(
            "actions/workflows/release-watch.yml/runs", key="workflow_runs", event="workflow_run"
        )
    ]
    out = []
    for run in guard.list_runs(api):
        if run.get("conclusion") != "success" or not re.fullmatch(
            r"Release \d+\.\d+\.\d+(-\w+\.\d+)?", run.get("display_title", "")
        ):
            continue
        done = parse_time(run["updated_at"])
        if now - done < VERIFY_AFTER or now - done > dt.timedelta(days=14):
            continue
        if not any(
            v.get("head_sha") == run["head_sha"] and parse_time(v["created_at"]) > done
            for v in verify
        ):
            out.append(
                Finding(
                    "verify-missing",
                    str(run["id"]),
                    f"No Release Verify run followed {run['display_title']} ({run.get('html_url')})",
                )
            )
    return out


# --------------------------------------------------------------------------- tracking issue
def find_issue(api: Api, create: bool) -> int | None:
    """Number of the open tracking issue, creating it when ``create`` is set."""
    for issue in api.get("issues", state="open", labels=ISSUE_LABEL):
        if issue["title"] == ISSUE_TITLE and "pull_request" not in issue:
            return int(issue["number"])
    if not create:
        return None
    return int(
        api.post(
            "issues",
            {
                "title": ISSUE_TITLE,
                "labels": [ISSUE_LABEL],
                "body": "Alerts from the release automation. One comment per alert.",
            },
        )["number"]
    )


def post_findings(api: Api, findings: list[Finding], today: dt.date, dry_run: bool) -> list[str]:
    """Write each new finding as one comment (de-duplicated by hidden marker); return the lines printed."""
    lines = [f"- [{f.kind}] {f.text}" for f in findings]
    if dry_run or not findings:
        return lines
    number = find_issue(api, create=True)
    existing = "\n".join(c["body"] for c in api.paginate(f"issues/{number}/comments"))
    for f in findings:
        marker = f"<!-- release-watch:{f.key(today)} -->"
        if marker not in existing:
            api.post(f"issues/{number}/comments", {"body": f"{marker}\n{f.text}"})
    return lines


def link_comment(api: Api, issue: int, pr_url: str, action: str, pr_number: int) -> bool:
    """One comment per PR number linking the scan issue to the release PR."""
    marker = f"<!-- release-link:{pr_number} -->"
    if any(marker in c["body"] for c in api.paginate(f"issues/{issue}/comments")):
        return False
    verb = {"open": "opened", "refresh": "refreshed"}.get(action, action)
    api.post(
        f"issues/{issue}/comments",
        {"body": f"{marker}\nA release pull request was {verb}: {pr_url}"},
    )
    return True


# --------------------------------------------------------------------------- CLI
def _shell(argv: list[str]) -> tuple[int, str]:
    p = subprocess.run(argv, capture_output=True, text=True, check=False)  # noqa: S603
    return p.returncode, p.stdout + p.stderr


def _packages() -> dict[str, list[str]]:
    from verify_release import read_coordinates_local

    c = read_coordinates_local(Path("."))
    return {
        "npm": [c["npm"]],
        "maven": [
            f"{c['java_group']}:{c['java_artifact']}",
            f"{c['kotlin_group']}:{c['kotlin_artifact']}",
        ],
        "nuget": [c["nuget"]],
    }


def main(argv: list[str] | None = None) -> int:
    """Run the watch command; returns the process exit status."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default="")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--stale-days", type=int, default=7)
    ap.add_argument("--assume-latest-tag", default="")
    ap.add_argument("--assume-today", default="")
    ap.add_argument("--assume-no-tag", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("daily")
    for name in (
        "failed-run",
        "ghcr-drift",
        "ghpackages-drift",
        "release-object-drift",
        "settings-drift",
    ):
        sub.add_parser(name)
    p = sub.add_parser("pages-drift")
    p.add_argument("--previous", default="")
    p.add_argument("--state-out", default="pages-drift.json")
    p = sub.add_parser("report-failure")
    p.add_argument("--label", required=True)
    p.add_argument("--url", required=True)
    p.add_argument("--subject", required=True)
    p = sub.add_parser("link")
    p.add_argument("--issue", type=int, required=True)
    p.add_argument("--pr", required=True)
    p.add_argument("--action", default="open")
    p = sub.add_parser("list-feeds")
    args = ap.parse_args(argv)

    api = Api(args.repo or os.environ["GITHUB_REPOSITORY"])
    now = dt.datetime.now(dt.timezone.utc)
    today = dt.date.fromisoformat(args.assume_today) if args.assume_today else now.date()
    findings: list[Finding] = []
    try:
        if args.cmd == "link":
            number = int(args.pr.rstrip("/").rsplit("/", 1)[-1])
            wrote = link_comment(api, args.issue, args.pr, args.action, number)
            emit("linked" if wrote else "already linked")
            return 0
        if args.cmd == "daily":
            failed, superseded = check_failed_runs(api, now)
            findings += failed
            findings += check_stale_pr(api, now, args.stale_days)
            findings += check_obsolete_pr(api, args.assume_latest_tag)
            findings += check_missing_schedule(api, today)
            findings += check_unreleased_merge(api, now, args.assume_no_tag)
            findings += check_settings_drift(api)
            findings += check_release_object_drift(api, http_get, latest_release_version(api))
            findings += check_verify_missing(api, now)
            if superseded:
                summary(
                    "Superseded (cancelled) runs, not alerted:\n"
                    + "\n".join(f"- {u}" for u in superseded)
                )
        elif args.cmd == "report-failure":
            findings.append(
                Finding("failed-run", args.subject, f"{args.label} run failed: {args.url}")
            )
        elif args.cmd == "failed-run":
            failed, _ = check_failed_runs(api, now)
            findings += failed
        elif args.cmd == "settings-drift":
            findings += check_settings_drift(api)
        elif args.cmd == "ghcr-drift":
            findings += check_ghcr_drift(_shell, latest_release_version(api))
        elif args.cmd in {"ghpackages-drift", "list-feeds"}:
            known = json.loads(KNOWN_UNTAGGED.read_text()) if KNOWN_UNTAGGED.exists() else []
            token = os.environ.get("GH_TOKEN", "")
            tags = set(_tags(api))
            if args.cmd == "list-feeds":
                for family, names in _packages().items():
                    for package in names:
                        for v in list_feed(http_get, family, package, token):
                            if not is_dev_version(v) and f"v{v}" not in tags:
                                emit(json.dumps({"package": package, "version": v, "reason": ""}))
                return 0
            findings += check_ghpackages_drift(
                http_get,
                _packages(),
                tags,
                token=token,
                known=known,
                must_have=latest_release_version(api),
            )
        elif args.cmd == "release-object-drift":
            findings += check_release_object_drift(api, http_get, latest_release_version(api))
        elif args.cmd == "pages-drift":
            site = re.search(r"^site_url:\s*(\S+)", Path("docs/mkdocs.yml").read_text(), re.M)
            if not site:
                raise Red("docs/mkdocs.yml has no site_url")
            mismatch = pages_mismatch(api, http_get, site.group(1))
            previous = bool(
                args.previous
                and Path(args.previous).exists()
                and json.loads(Path(args.previous).read_text()).get("mismatch")
            )
            Path(args.state_out).write_text(json.dumps({"mismatch": bool(mismatch)}))
            findings += check_pages_drift(mismatch, previous)
    except (Red, ApiError) as exc:
        error(str(exc))
        return 1
    lines = post_findings(api, findings, today, args.dry_run)
    summary("### Release watch\n\n" + ("\n".join(lines) if lines else "No findings."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
