"""Shared helpers for the release scripts: version handling, GitHub API client, outputs.

Standard library only, importable on Python 3.10. The scripts are run as
``python3 dev-tools/release/<name>.py`` and never through ``uv run``.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

try:  # Python 3.10 has no tomllib
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore[no-redef]

RELEASE_BRANCH = "chore/release-next"
DEFAULT_RELEASE_BOT = "open-resource-broker-cicd[bot]"
APP_ID = 3140514
STABLE_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.(\d+))?$")
STABLE_TAG_RE = re.compile(r"^v\d+\.\d+\.\d+$")
PRE_TAG_RE = re.compile(r"^v\d+\.\d+\.\d+-(alpha|beta|rc)\.\d+$")
TITLE_RE = re.compile(r"^chore\(release\): v(\d+\.\d+\.\d+(?:-(?:alpha|beta|rc)\.\d+)?)$")
TRAILER_NAME = "Release-Requested-By"
TRAILER_VALUE_RE = re.compile(r"^(schedule|scan|manual:[a-z0-9][a-z0-9-]*(\[bot\])?)$")
SIX_FILES = [
    ".project.yml",
    "CHANGELOG.md",
    "pyproject.toml",
    "sdk/go/orb/version.go",
    "sdk/spec/openapi.json",
    "uv.lock",
]
STAGE_RANK = {"alpha": 0, "beta": 1, "rc": 2}
MERGE_SUBJECT_RE = re.compile(r"^Merge pull request #(\d+) from (\S+)$")
SQUASH_SUBJECT_RE = re.compile(r"\(#(\d+)\)$")


class Red(Exception):
    """A deliberate failure: the message is shown to the operator."""


class ApiError(Exception):
    """An HTTP error from the GitHub API, with its status and body."""

    def __init__(self, status: int, body: str = "", path: str = "") -> None:
        """Record the status, body and path of the failed request."""
        super().__init__(f"HTTP {status} for {path}: {body[:200]}")
        self.status = status
        self.body = body
        self.path = path


# --------------------------------------------------------------------------- versions
def version_key(version: str) -> tuple[int, int, int, int, int]:
    """Semver precedence: stable above any pre-release of the same X.Y.Z, numeric N."""
    m = VERSION_RE.match(version)
    if not m:
        raise ValueError(f"not a release version: {version!r}")
    major, minor, patch, stage, n = m.groups()
    if stage is None:
        return int(major), int(minor), int(patch), 3, 0
    return int(major), int(minor), int(patch), STAGE_RANK[stage], int(n)


def is_version(text: str) -> bool:
    """True when ``text`` is a release version, with an optional pre-release suffix."""
    return bool(VERSION_RE.match(text))


def base_of(version: str) -> tuple[int, int, int]:
    """The (major, minor, patch) triple of a version."""
    return version_key(version)[:3]


def bump_rank(base: tuple[int, int, int], latest: tuple[int, int, int]) -> int:
    """0 none, 1 patch, 2 minor, 3 major of ``base`` against ``latest``."""
    if base[0] != latest[0]:
        return 3
    if base[1] != latest[1]:
        return 2
    if base[2] != latest[2]:
        return 1
    return 0


def pypi_version(version: str) -> str:
    """PEP 440 form of a release version (1.12.0-rc.2 becomes 1.12.0rc2)."""
    m = VERSION_RE.match(version)
    if not m:
        raise ValueError(version)
    major, minor, patch, stage, n = m.groups()
    core = f"{major}.{minor}.{patch}"
    if stage is None:
        return core
    return f"{core}{ {'alpha': 'a', 'beta': 'b', 'rc': 'rc'}[stage] }{n}"


def latest_tags(tags: list[str]) -> tuple[str | None, str | None]:
    """(L, P): highest strict stable tag and highest stable-or-prerelease tag, without the v."""
    stable = [t for t in tags if STABLE_TAG_RE.match(t)]
    both = [t for t in tags if STABLE_TAG_RE.match(t) or PRE_TAG_RE.match(t)]
    pick = lambda items: max(items, key=version_key)[1:] if items else None  # noqa: E731
    return pick(stable), pick(both)


def project_version(pyproject_text: str) -> str:
    """The ``[project] version`` of a pyproject.toml text."""
    return str(tomllib.loads(pyproject_text)["project"]["version"])


# --------------------------------------------------------------------------- outputs
def emit(text: str = "", *, err: bool = False) -> None:
    """Write one line to stdout, or to stderr when ``err`` is set."""
    (sys.stderr if err else sys.stdout).write(text + "\n")


def set_output(key: str, value: str) -> None:
    """Write a step output, or print it when not running in Actions."""
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"{key}={value}\n")
    else:
        emit(f"{key}={value}")


def summary(text: str) -> None:
    """Append text to the step summary and echo it."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text.rstrip("\n") + "\n")
    emit(text)


def error(message: str) -> None:
    """Print an Actions error annotation for the first line of ``message`` and the rest below it."""
    emit(f"::error::{message.splitlines()[0] if message else 'failed'}", err=True)
    for line in message.splitlines()[1:]:
        emit(line, err=True)


# --------------------------------------------------------------------------- API client
class Api:
    """Minimal GitHub REST client (urllib). Paths are relative to the repository unless they start with ``/``."""

    def __init__(
        self, repo: str, token: str | None = None, retries: int = 3, sleep: float = 2.0
    ) -> None:
        """Bind the client to a repository and credential."""
        self.repo = repo
        self.token = (
            token
            if token is not None
            else (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or "")
        )
        self.retries = retries
        self.sleep = sleep
        self.base = "https://api.github.com"

    def _url(self, path: str, params: dict[str, Any] | None) -> str:
        full = path if path.startswith("/") else f"/repos/{self.repo}/{path}"
        url = self.base + full
        if params:
            sep = "&" if "?" in url else "?"
            url += sep + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        return url

    def request(
        self,
        method: str,
        path: str,
        body: Any = None,
        params: dict[str, Any] | None = None,
        raw: bool = False,
    ) -> Any:
        """Send one API request and return the decoded body; retries server errors and dropped connections."""
        headers = {
            "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "orb-release-tools",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = json.dumps(body).encode() if body is not None else None
        last: ApiError | None = None
        for attempt in range(self.retries):
            req = urllib.request.Request(  # noqa: S310 - the URL is built on the fixed https API base
                self._url(path, params), data=data, method=method, headers=headers
            )
            try:
                # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
                with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
                    text = resp.read().decode("utf-8", "replace")
                    if raw:
                        return text
                    return json.loads(text) if text.strip() else None
            except urllib.error.HTTPError as exc:
                last = ApiError(exc.code, exc.read().decode("utf-8", "replace"), path)
                if exc.code < 500:
                    raise last from None
            except urllib.error.URLError as exc:
                last = ApiError(0, str(exc), path)
            time.sleep(self.sleep * (attempt + 1))
        raise last if last is not None else ApiError(0, "no attempt was made", path)

    def get(self, path: str, **params: Any) -> Any:
        """GET an API path and decode the JSON body."""
        return self.request("GET", path, params=params or None)

    def raw(self, path: str, **params: Any) -> str:
        """GET an API path and return the body as text."""
        return self.request("GET", path, params=params or None, raw=True)

    def post(self, path: str, body: Any = None) -> Any:
        """POST a JSON body to an API path and decode the reply."""
        return self.request("POST", path, body=body)

    def paginate(self, path: str, key: str | None = None, **params: Any) -> list[Any]:
        """All items of a paginated listing, following every page."""
        out: list[Any] = []
        page = 1
        while True:
            data = self.request("GET", path, params={**params, "per_page": 100, "page": page})
            items = data.get(key, []) if key else data
            out.extend(items)
            if len(items) < 100:
                return out
            page += 1

    def compare(self, base: str, head: str) -> dict[str, Any]:
        """``compare base...head`` with every commit collected across pages."""
        commits: list[dict[str, Any]] = []
        page = 1
        first: dict[str, Any] = {}
        while True:
            data = self.request(
                "GET", f"compare/{base}...{head}", params={"per_page": 100, "page": page}
            )
            if not first:
                first = data
            commits.extend(data.get("commits", []))
            total = int(first.get("total_commits", len(commits)))
            if len(commits) >= total or not data.get("commits"):
                break
            page += 1
        first = dict(first)
        first["commits"] = commits
        return first


def file_text(path: str) -> str:
    """The text of a file."""
    return Path(path).read_text(encoding="utf-8")


def lower(login: str | None) -> str:
    """A login in lower case; empty for None."""
    return (login or "").lower()


def git_trailers(message: str, name: str = TRAILER_NAME) -> list[str]:
    """The values of the named trailer lines in a commit message."""
    return [
        m.group(1).strip() for m in re.finditer(rf"^{re.escape(name)}:\s*(.*?)\s*$", message, re.M)
    ]
