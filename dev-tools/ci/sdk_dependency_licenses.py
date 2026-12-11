#!/usr/bin/env python3
"""Check the runtime dependency licenses of the Java, Kotlin, C# and Go SDKs.

Reads the committed lockfiles, looks up each runtime package's license in its
registry metadata, and evaluates the result with the same allowlist and SPDX
expression logic as `check_runtime_licenses.py` (the single source of truth).

Inputs
- Java / Kotlin: `gradle.lockfile`. Only lines whose configuration list
  contains exactly `runtimeClasspath` are runtime dependencies; test, compile-only
  and build-tool configurations are excluded.
- C#: `packages.lock.json`. `Direct`, `Transitive` and `CentralTransitive`
  entries are runtime dependencies; `Project` references are skipped.

- Go: `go.mod`. Every `require` entry is a dependency. No licence lookup exists
  for Go modules, so any require fails the gate until a resolver is added; a
  module with no requires passes (unlike the other SDKs, where an empty lockfile
  is a failure, because those SDKs always have runtime packages).

Metadata
- Maven: the artifact's POM on Maven Central. Several `<license>` elements
  mean OR (Maven's dual-license convention), so they are joined with OR. A POM
  with no `<licenses>` inherits from its `<parent>`, which is walked up.
- NuGet: the `<license type="expression">` element of the package's nuspec.

Parsing needs defusedxml, installed in the job from
`.github/requirements/defusedxml.txt` (hash-locked).

Network egress is limited to `repo1.maven.org` and `api.nuget.org` over HTTPS,
including every redirect hop. XML with a DOCTYPE or entity declaration is refused.

Fail closed: a lockfile with no runtime packages, a package whose metadata
has no license or is definitively missing, and any license string that does not
resolve to an allowed SPDX expression are all violations (exit 1).

A fetch that still fails after bounded retries (rate limiting, 5xx, timeouts,
dropped connections) is a distinct fetch error, not a license verdict. It is
reported as such and the run exits 3 unless a real violation makes it exit 1.
Retries are limited per URL, and a run stops fetching from a host after three
consecutive exhausted URLs and stops starting new fetches after a wall-clock deadline.
A response that trickles in slowly is only stopped by the CI job timeout.

The resolved set (name, version, license, status) per SDK is printed and, when
`--summary` or `$GITHUB_STEP_SUMMARY` is set, appended there as markdown.
"""

import argparse
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from defusedxml.ElementTree import ParseError, fromstring

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_runtime_licenses import check, to_spdx

MAVEN_CENTRAL = "https://repo1.maven.org/maven2"
NUGET_FLAT = "https://api.nuget.org/v3-flatcontainer"
ALLOWED_HOSTS = frozenset({"repo1.maven.org", "api.nuget.org"})
MAX_PARENT_DEPTH = 10
MAX_BYTES = 5_000_000
RUNTIME_NUGET_TYPES = frozenset({"Direct", "Transitive", "CentralTransitive"})
UNRESOLVED = "UNKNOWN"

FETCH_ATTEMPTS = 4
MAX_BACKOFF = 30
SLEEP_BUDGET = 60
RUN_DEADLINE = 480
BREAKER_THRESHOLD = 3
RETRYABLE_HTTP = frozenset({403, 408, 425, 429})
EXIT_FETCH_ERROR = 3
STATUS_RESOLVED = "resolved"
STATUS_FETCH_ERROR = "fetch-error"

Fetcher = Callable[[str], bytes]
Package = tuple[str, str]  # (name, version)

_SPDX_TOKEN_RE = re.compile(r"^[A-Za-z0-9.+-]+$")


def _require_allowed(url: str) -> None:
    parts = urllib.parse.urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.hostname not in ALLOWED_HOSTS
        or parts.netloc.lower() not in ALLOWED_HOSTS
    ):
        raise ValueError(f"refusing to fetch {url}")


class _AllowedRedirects(urllib.request.HTTPRedirectHandler):
    """Follow redirects only to an allowlisted HTTPS host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        """Refuse a redirect to a host that is not allowlisted."""
        _require_allowed(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_AllowedRedirects)


class FetchError(RuntimeError):
    """Metadata could not be fetched after retries: not a license verdict."""


def _retry_after(exc: urllib.error.HTTPError) -> int | None:
    value = exc.headers.get("Retry-After") if exc.headers else None
    # ASCII digits only: str.isdigit() accepts '²', and int() rejects over-long strings.
    return int(value) if value and re.fullmatch(r"[0-9]{1,6}", value.strip()) else None


def fetch_url(url: str, deadline: float | None = None) -> bytes:
    """GET `url` over HTTPS from an allowlisted host, with retries and a size cap.

    Transient failures are retried with backoff and end as `FetchError`. A
    definitive HTTP answer (404, 401, ...) is raised as is, and so is a
    ValueError (size cap, disallowed redirect). `deadline` is a
    `time.monotonic()` value after which no further attempt starts.
    """
    _require_allowed(url)
    last: Exception | None = None
    slept = 0.0
    for attempt in range(FETCH_ATTEMPTS):
        if attempt:
            hint = _retry_after(last) if isinstance(last, urllib.error.HTTPError) else None
            wait = min(hint if hint is not None else 2 ** (attempt - 1), MAX_BACKOFF)
            if slept >= SLEEP_BUDGET or (deadline is not None and time.monotonic() >= deadline):
                break
            wait = min(wait, SLEEP_BUDGET - slept)
            time.sleep(wait)
            slept += wait
            if deadline is not None and time.monotonic() >= deadline:
                break
        try:
            with _OPENER.open(url, timeout=30) as resp:
                data = resp.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ValueError(f"response from {url} exceeds {MAX_BYTES} bytes")
            return data
        except urllib.error.HTTPError as exc:
            if exc.code not in RETRYABLE_HTTP and not 500 <= exc.code < 600:
                raise
            last = exc
            exc.close()
        # An SSLError is an OSError: it is retried and ends as a fetch error (still non-zero).
        except (OSError, http.client.HTTPException) as exc:
            last = exc
    raise FetchError(f"could not fetch {url}: {last}") from last


class _FetchGuard:
    """Per-run cache, per-host circuit breaker and wall-clock deadline around a fetcher.

    A definitive HTTP answer or ValueError counts as a received response and
    resets the host's consecutive-exhaustion count.
    """

    def __init__(self, fetch: Fetcher) -> None:
        """Store the fetch function used for every request."""
        self._fetch = fetch
        self._deadline = time.monotonic() + RUN_DEADLINE
        self._cache: dict[str, bytes | FetchError] = {}
        self._exhausted: dict[str, int] = {}

    def __call__(self, url: str) -> bytes:
        cached = self._cache.get(url)
        if isinstance(cached, FetchError):
            raise cached
        if cached is not None:
            return cached
        host = urllib.parse.urlsplit(url).hostname or ""
        if time.monotonic() >= self._deadline:
            raise FetchError(f"run deadline reached, not fetching {url}")
        if self._exhausted.get(host, 0) >= BREAKER_THRESHOLD:
            raise FetchError(f"too many consecutive fetch failures from {host}, skipping {url}")
        try:
            data = (
                self._fetch(url, deadline=self._deadline)  # type: ignore[call-arg]
                if self._fetch is fetch_url
                else self._fetch(url)
            )
        except FetchError as exc:
            self._exhausted[host] = self._exhausted.get(host, 0) + 1
            self._cache[url] = exc
            raise
        except (urllib.error.HTTPError, ValueError):
            self._exhausted[host] = 0
            raise
        self._exhausted[host] = 0
        self._cache[url] = data
        return data


# ---------------------------------------------------------------------------
# Lockfiles
# ---------------------------------------------------------------------------


def parse_gradle_lockfile(path: Path) -> list[Package]:
    """Return sorted (group:artifact, version) for the runtimeClasspath only."""
    found: set[Package] = set()
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        coordinate, _, configurations = line.partition("=")
        if "runtimeClasspath" not in configurations.split(","):
            continue
        group_artifact, _, version = coordinate.rpartition(":")
        found.add((group_artifact, version))
    return sorted(found)


def parse_nuget_lockfile(path: Path) -> list[Package]:
    """Return sorted (package id, resolved version) across all target frameworks."""
    found: set[Package] = set()
    for packages in json.loads(path.read_text()).get("dependencies", {}).values():
        for name, info in packages.items():
            if info.get("type") in RUNTIME_NUGET_TYPES and info.get("resolved"):
                found.add((name, info["resolved"]))
    return sorted(found)


def parse_go_mod(path: Path) -> list[Package]:
    """Return sorted (module, version) for every `require` entry of a go.mod."""
    found: set[Package] = set()
    block: str | None = None
    for raw in path.read_text().splitlines():
        line = raw.split("//", 1)[0].strip()
        if not line:
            continue
        if block is not None:
            if line == ")":
                block = None
            elif block == "require":
                fields = line.split()
                if len(fields) >= 2:
                    found.add((fields[0], fields[1]))
            continue
        directive, _, rest = line.partition(" ")
        rest = rest.strip()
        if rest == "(":
            block = directive
        elif directive == "require":
            fields = rest.split()
            if len(fields) >= 2:
                found.add((fields[0], fields[1]))
    return sorted(found)


# ---------------------------------------------------------------------------
# Registry metadata
# ---------------------------------------------------------------------------


def parse_xml(data: bytes) -> Any:
    """Parse registry XML with defusedxml, refusing DTDs, entities and external refs.

    Registry metadata never needs them, and they are the vector for entity
    expansion attacks. Every failure surfaces as ValueError so the caller
    marks just that package unresolved.
    """
    try:
        return fromstring(data, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except (ParseError, LookupError) as exc:
        raise ValueError(f"malformed XML: {exc}") from exc


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child_text(element: Any, name: str) -> str | None:
    for child in element:
        if _local(child.tag) == name and child.text and child.text.strip():
            return child.text.strip()
    return None


def _pom_url(group: str, artifact: str, version: str) -> str:
    return (
        f"{MAVEN_CENTRAL}/{group.replace('.', '/')}/{artifact}/{version}/{artifact}-{version}.pom"
    )


def pom_license_names(group: str, artifact: str, version: str, fetch: Fetcher) -> list[str]:
    """License names from a POM, walking `<parent>` until one declares licenses."""
    seen: set[tuple[str, str, str]] = set()
    for _ in range(MAX_PARENT_DEPTH):
        key = (group, artifact, version)
        if key in seen or "${" in version:
            return []
        seen.add(key)
        root = parse_xml(fetch(_pom_url(*key)))
        licenses = next((c for c in root if _local(c.tag) == "licenses"), None)
        names = [
            name
            for lic in (licenses if licenses is not None else [])
            if (name := _child_text(lic, "name"))
        ]
        if names:
            return names
        parent = next((c for c in root if _local(c.tag) == "parent"), None)
        if parent is None:
            return []
        group = _child_text(parent, "groupId") or ""
        artifact = _child_text(parent, "artifactId") or ""
        version = _child_text(parent, "version") or ""
        if not (group and artifact and version):
            return []
    return []


def to_expression(names: list[str]) -> str:
    """Join license names into one SPDX expression, with OR between them.

    Each name goes through the shared alias table. A name that is neither an
    alias nor a bare SPDX-style token is not trusted into the expression: it
    becomes an unallowed LicenseRef, so it can only fail, never inject syntax.
    """
    if not names:
        return UNRESOLVED
    parts = []
    for name in names:
        resolved = to_spdx(name)
        if resolved is name and not _SPDX_TOKEN_RE.match(name):
            resolved = "LicenseRef-unmapped"
        parts.append(resolved)
    if len(parts) == 1:
        return parts[0]
    return " OR ".join(f"({part})" for part in parts)


def maven_license(group_artifact: str, version: str, fetch: Fetcher) -> str:
    """Return the license of a Maven artifact, following parent POMs."""
    group, _, artifact = group_artifact.partition(":")
    try:
        return to_expression(pom_license_names(group, artifact, version, fetch))
    except FetchError:
        raise
    except (OSError, ValueError, RuntimeError):
        return UNRESOLVED


def nuget_license(name: str, version: str, fetch: Fetcher) -> str:
    """Return the license of a NuGet package."""
    lower = name.lower()
    url = f"{NUGET_FLAT}/{lower}/{version.lower()}/{lower}.nuspec"
    try:
        root = parse_xml(fetch(url))
    except FetchError:
        raise
    except (OSError, ValueError, RuntimeError):
        return UNRESOLVED
    for element in root.iter():
        if _local(element.tag) == "license" and element.get("type") == "expression":
            return (element.text or "").strip() or UNRESOLVED
    return UNRESOLVED


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


def resolve(
    sdk: str, packages: list[Package], lookup: Callable[[str, str], str]
) -> list[dict[str, str]]:
    """Look up the license of every package and return one report row each."""
    rows = []
    for name, version in packages:
        row = {"Name": name, "Version": version, "SDK": sdk}
        try:
            row.update(License=lookup(name, version), Status=STATUS_RESOLVED)
        except FetchError:
            row.update(License="", Status=STATUS_FETCH_ERROR)
        rows.append(row)
    return rows


def summary_markdown(sdk: str, rows: list[dict[str, str]], violations: set[str]) -> str:
    """Render one SDK's resolved packages as a Markdown table."""
    resolved = [r for r in rows if r["Status"] == STATUS_RESOLVED]
    failed = len(rows) - len(resolved)
    lines = [
        f"### {sdk} runtime dependency licenses",
        "",
        f"{len(resolved)} package(s) resolved, {len(violations)} violation(s), "
        f"{failed} fetch error(s).",
        "",
        "| Package | Version | License | Status |",
        "| --- | --- | --- | --- |",
    ]
    for row in rows:
        if row["Status"] != STATUS_RESOLVED:
            verdict, license_str = "fetch error", "-"
        else:
            verdict = "not allowed" if row["Name"] in violations else "allowed"
            license_str = row["License"]
        lines.append(f"| {row['Name']} | {row['Version']} | {license_str} | {verdict} |")
    return "\n".join(lines) + "\n"


def run(sdks: dict[str, tuple[str, Path]], fetch: Fetcher, summary: Path | None) -> int:
    """Check each SDK; `sdks` maps a label to (ecosystem, lockfile path).

    Exit 1 for a license violation or an empty lockfile, else 3 if any package
    could not be fetched, else 0.
    """
    exit_code = 0
    fetch_failed = False
    guarded = _FetchGuard(fetch)
    for sdk, (ecosystem, lockfile) in sdks.items():
        if ecosystem == "go":
            modules = parse_go_mod(lockfile)
            for name, version in modules:
                print(  # noqa: T201 CLI output
                    f"Go module {name}@{version}: licence lookup not supported, "
                    "add it to the resolver",
                    file=sys.stderr,
                )
            report = (
                f"### {sdk} runtime dependency licenses\n\n"
                f"{len(modules)} module(s) require a licence lookup; "
                + ("none is supported.\n" if modules else "no third-party modules.\n")
            )
            print(report)  # noqa: T201 CLI output
            if summary:
                with summary.open("a") as handle:
                    handle.write(report + "\n")
            if modules:
                exit_code = 1
            continue
        if ecosystem == "maven":
            packages = parse_gradle_lockfile(lockfile)
            rows = resolve(sdk, packages, lambda n, v: maven_license(n, v, guarded))
        else:
            packages = parse_nuget_lockfile(lockfile)
            rows = resolve(sdk, packages, lambda n, v: nuget_license(n, v, guarded))
        if not rows:
            print(f"{sdk}: no runtime packages found in {lockfile}", file=sys.stderr)  # noqa: T201 CLI output
            exit_code = 1
            continue
        ok_rows = [r for r in rows if r["Status"] == STATUS_RESOLVED]
        violations = check(ok_rows, ignore_packages=set())[1] if ok_rows else []
        bad = {name for name, _ in violations}
        for name, license_str in violations:
            print(  # noqa: T201 CLI output
                f"{sdk}: license {license_str!r} not in the FINOS runtime allowlist "
                f"for package {name}",
                file=sys.stderr,
            )
        for row in rows:
            if row["Status"] != STATUS_RESOLVED:
                fetch_failed = True
                print(  # noqa: T201 CLI output
                    f"{sdk}: could not fetch metadata for {row['Name']} "
                    "(fetch error, not a license verdict)",
                    file=sys.stderr,
                )
        report = summary_markdown(sdk, rows, bad)
        print(report)  # noqa: T201 CLI output
        if summary:
            with summary.open("a") as handle:
                handle.write(report + "\n")
        if bad:
            exit_code = 1
    if exit_code == 0 and fetch_failed:
        return EXIT_FETCH_ERROR
    return exit_code


def main() -> int:
    """Check every SDK lockfile and return the process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--java", type=Path, help="Java gradle.lockfile")
    parser.add_argument("--kotlin", type=Path, help="Kotlin gradle.lockfile")
    parser.add_argument("--csharp", type=Path, help="C# packages.lock.json")
    parser.add_argument("--go", type=Path, help="Go go.mod")
    parser.add_argument(
        "--summary",
        type=Path,
        default=Path(os.environ["GITHUB_STEP_SUMMARY"])
        if os.environ.get("GITHUB_STEP_SUMMARY")
        else None,
        help="Markdown file to append the resolved set to (default: $GITHUB_STEP_SUMMARY)",
    )
    args = parser.parse_args()

    sdks: dict[str, tuple[str, Path]] = {}
    if args.java:
        sdks["Java"] = ("maven", args.java)
    if args.kotlin:
        sdks["Kotlin"] = ("maven", args.kotlin)
    if args.csharp:
        sdks["C#"] = ("nuget", args.csharp)
    if args.go:
        sdks["Go"] = ("go", args.go)
    if not sdks:
        parser.error("give at least one of --java, --kotlin, --csharp, --go")
    return run(sdks, fetch_url, args.summary)


if __name__ == "__main__":
    sys.exit(main())
