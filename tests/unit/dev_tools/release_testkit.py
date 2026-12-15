"""Shared fakes for the release script tests: a table-driven GitHub API and commit builders."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_RELEASE_TOOLS = str(Path(__file__).resolve().parents[3] / "dev-tools" / "release")
if _RELEASE_TOOLS not in sys.path:
    sys.path.insert(0, _RELEASE_TOOLS)

from release_common import Api, ApiError  # type: ignore[import]  # noqa: E402

BOT = "open-resource-broker-cicd[bot]"
REPO = "finos/open-resource-broker"


class FakeApi(Api):
    """Answers from a route table; a route holding an exception raises it. Records every call."""

    def __init__(self, routes: dict[str, Any] | None = None, repo: str = REPO) -> None:
        super().__init__(repo, token="t", retries=1, sleep=0)
        self.routes: dict[str, Any] = dict(routes or {})
        self.calls: list[tuple[str, str]] = []
        self.posts: list[tuple[str, Any]] = []

    def _lookup(self, method: str, path: str, params: dict[str, Any] | None = None) -> Any:
        self.calls.append((method, path))
        for key in ((path, tuple(sorted((params or {}).items()))), path):
            if key in self.routes:
                value = self.routes[key]
                if isinstance(value, Exception):
                    raise value
                return value(params) if callable(value) else value
        raise ApiError(404, "no route", path)

    def request(
        self,
        method: str,
        path: str,
        body: Any = None,
        params: dict[str, Any] | None = None,
        raw: bool = False,
    ) -> Any:
        if method == "POST":
            self.posts.append((path, body))
            return (
                self._lookup(method, path, params)
                if path in self.routes
                else {"sha": f"new-{len(self.posts)}"}
            )
        return self._lookup(method, path, params)

    def get(self, path: str, **params: Any) -> Any:
        return self._lookup("GET", path, params)

    def raw(self, path: str, **params: Any) -> str:
        return self._lookup(
            "GET",
            f"{path}@{params.get('ref', '')}"
            if f"{path}@{params.get('ref', '')}" in self.routes
            else path,
            params,
        )

    def paginate(self, path: str, key: str | None = None, **params: Any) -> list[Any]:
        data = self._lookup("GET", path, params)
        return data.get(key, []) if key and isinstance(data, dict) else data

    def compare(self, base: str, head: str) -> dict[str, Any]:
        return self._lookup("GET", f"compare/{base}...{head}")


def commit(
    sha: str, message: str, parents: list[str] | None = None, login: str = "dev"
) -> dict[str, Any]:
    return {
        "sha": sha,
        "commit": {"message": message},
        "parents": [{"sha": p} for p in (parents or [])],
        "author": {"login": login},
    }


def compare_payload(
    commits: list[dict[str, Any]],
    merge_base: str,
    status: str = "ahead",
    files: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "status": status,
        "commits": commits,
        "total_commits": len(commits),
        "ahead_by": len(commits),
        "merge_base_commit": {"sha": merge_base},
        "files": [{"filename": f} for f in (files or [])],
    }


def pull(
    number: int,
    ref: str = "chore/release-next",
    user: str = BOT,
    title: str = "",
    head_sha: str = "h1",
    repo: str = REPO,
    merged: bool = False,
    base_sha: str = "b0",
) -> dict[str, Any]:
    return {
        "number": number,
        "title": title,
        "merged": merged,
        "merged_at": "2027-01-04T10:00:00Z" if merged else None,
        "user": {"login": user},
        "head": {"ref": ref, "sha": head_sha, "repo": {"full_name": repo}},
        "base": {"sha": base_sha, "repo": {"full_name": REPO}},
    }
