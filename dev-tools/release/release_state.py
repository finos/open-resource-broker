"""Checks of configured and published state shared by the verifier and the watch.

Standard library only; imported by ``verify_release.py`` and ``release_watch.py``.
"""

from __future__ import annotations

import datetime as dt
import http.client
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_decision as decision
from release_common import Api, ApiError, Red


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


_CREDENTIAL_HEADERS = {"authorization", "proxy-authorization", "cookie"}


class _DropAuthOnNewHost(urllib.request.HTTPRedirectHandler):
    """Follow redirects, but send no credentials to another host or over anything but https."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]  # noqa: PLR0917
        """Build the redirected request; on a new host or a non-https URL, strip credentials."""
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is None:
            return new
        target, origin = urllib.parse.urlparse(newurl), urllib.parse.urlparse(req.full_url)
        if target.scheme != "https" or target.netloc != origin.netloc:
            for store in (new.headers, new.unredirected_hdrs):
                for key in [k for k in store if k.lower() in _CREDENTIAL_HEADERS]:
                    del store[key]
        return new


_OPENER = urllib.request.build_opener(_DropAuthOnNewHost)


def http_get(url: str, headers: dict[str, str] | None = None) -> tuple[int, bytes]:
    """GET a URL and return (status, body); a failed connection gives status 0."""
    if not url.startswith("https://"):
        raise ValueError(f"only https URLs are fetched, got {url.split(':', 1)[0]}")
    req = urllib.request.Request(  # noqa: S310 - only https URLs reach this point
        url, headers={"User-Agent": "orb-release-tools", **(headers or {})}
    )
    try:
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with _OPENER.open(req, timeout=60) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except (OSError, http.client.HTTPException):
        # A refused connection, a timeout (also while reading the body) or a broken response.
        return 0, b""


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
