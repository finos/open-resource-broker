"""Verify a published release end to end: pass or fail per item; a skipped leg is a failure.

Items follow the release checklist. ``expect_fail`` (rehearsals only) turns the run into an
exact-match check: the run is green only when precisely the named items fail.
Standard library only; run as ``python3 dev-tools/release/verify_release.py``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_changelog as changelog
import release_guard as guard
import release_resume as resume
from release_common import Api, ApiError, Red, error, pypi_version, summary
from release_state import check_ghcr_drift, check_settings_drift, http_get

PASS, FAIL, SKIPPED = "PASS", "FAIL", "SKIPPED"
NOT_CONFIGURED, NOT_APPLICABLE, WITH_NOTE = "NOT CONFIGURED", "NOT APPLICABLE", "PASS-WITH-NOTE"
GOOD = {PASS, NOT_CONFIGURED, NOT_APPLICABLE, WITH_NOTE}
SUB_IDS = [
    "1",
    "2a",
    "2b",
    "2c",
    "3a",
    "3b",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "10a",
    "10b",
    "11",
    "12",
    "13",
    "14",
]
GROUPS = {"2": ["2a", "2b", "2c"], "3": ["3a", "3b"], "10": ["10a", "10b"]}
NEGATIVE_IDS = [i for i in SUB_IDS if i not in {"13", "14"}]
ALLOWED_SKIPS = {"sdk-bootstrap", "bootstrap-approval"}
PRERELEASE_SKIPS = {"prod-docs", "prod-docs-publish"}
LEGACY_EXTRAS = {"openapi.json", "version.go"}
SIGNER = "finos/open-resource-broker/.github/workflows/prod-release.yml"
HELM_SIGNER = "finos/open-resource-broker/.github/workflows/helm-chart-publish.yml"
PROTECTED_RE = re.compile(r"\b(latest|python3\.1\d|\d+\.\d+\.\d+(?:-python3\.1\d)?)\b")
RELEASE_TITLE_RE = re.compile(r"^Release (\d+\.\d+\.\d+(?:-(?:alpha|beta|rc)\.\d+)?)$")

Http = Callable[[str, "dict[str, str] | None"], "tuple[int, bytes]"]
Shell = Callable[[list[str]], "tuple[int, str]"]


@dataclass
class Result:
    """Outcome of one verification item."""

    id: str
    status: str
    detail: str = ""


def required_assets(version: str) -> list[str]:
    """Names of the assets a release must carry."""
    base = [
        f"orb_py-{version}-py3-none-any.whl",
        f"orb_py-{version}.tar.gz",
        f"openapi-v{version}.json",
        "python-sbom.json",
        "python-sbom-cyclonedx.json",
        "python-sbom-spdx.json",
        f"attestation-v{version}.intoto.jsonl",
    ]
    sdk = [
        f"finos-open-resource-broker-{version}.tgz",
        f"FINOS.OpenResourceBroker.{version}.nupkg",
        f"open-resource-broker-java-{version}.jar",
        f"open-resource-broker-java-{version}-javadoc.jar",
        f"open-resource-broker-java-{version}-sources.jar",
        f"orb-sdk-kotlin-{version}.jar",
        f"orb-sdk-kotlin-{version}-javadoc.jar",
        f"orb-sdk-kotlin-{version}-sources.jar",
    ]
    return base + sdk + [f"{n}.sha256" for n in sdk]


# --------------------------------------------------------------------------- expect_fail
def expand_expect(spec: str) -> set[str]:
    """Ids named by ``expect_fail``; a bare group number expands to its sub-items. Unknown ids are an input error."""
    if spec.strip().lower() == "negative":
        return set(NEGATIVE_IDS)
    out: set[str] = set()
    for raw in filter(None, (p.strip().lower() for p in spec.split(","))):
        if raw in GROUPS:
            out |= set(GROUPS[raw])
        elif raw in SUB_IDS:
            out.add(raw)
        else:
            raise Red(f"unknown expect_fail id '{raw}'")
    return out


def judge(results: list[Result], expect: set[str]) -> list[str]:
    """Problems with the run: with no expectation any non-good result; with one, an exact match."""
    problems = []
    for r in results:
        failed = r.status not in GOOD
        if r.status == SKIPPED:
            problems.append(f"{r.id} was SKIPPED: {r.detail}")
        elif failed and r.id not in expect:
            problems.append(f"{r.id} FAILED: {r.detail}")
        elif not failed and r.id in expect:
            problems.append(f"{r.id} passed but was expected to fail")
    return problems


# --------------------------------------------------------------------------- coordinates
def parse_coordinates(texts: dict[str, str]) -> dict[str, str]:
    """Package coordinates from the SDK files; a missing file or field is an error, never a skip."""

    def need(name: str, pattern: str, flags: int = 0) -> str:
        """The first group of ``pattern`` in the named file, or a failure when it is absent."""
        if name not in texts:
            raise Red(f"cannot read coordinate: {name} is missing")
        m = re.search(pattern, texts[name], flags)
        if not m:
            raise Red(f"cannot read coordinate: no match for {pattern!r} in {name}")
        return m.group(1)

    out = {
        "npm": json.loads(texts["sdk/typescript/package.json"])["name"]
        if "sdk/typescript/package.json" in texts
        else need("sdk/typescript/package.json", r"x"),
        "java_group": need("sdk/java/build.gradle", r"groupId\s*=\s*['\"]([^'\"]+)['\"]"),
        "java_artifact": need("sdk/java/build.gradle", r"artifactId\s*=\s*['\"]([^'\"]+)['\"]"),
        "kotlin_group": need("sdk/kotlin/build.gradle.kts", r"groupId\s*=\s*\"([^\"]+)\""),
        "kotlin_artifact": need("sdk/kotlin/build.gradle.kts", r"artifactId\s*=\s*\"([^\"]+)\""),
        "nuget": need(
            "sdk/csharp/src/FINOS.OpenResourceBroker/FINOS.OpenResourceBroker.csproj",
            r"<PackageId>([^<]+)</PackageId>",
        ),
        "go_module": need("sdk/go/go.mod", r"^module\s+(\S+)", re.M),
        "chart": need("deploy/helm/orb/Chart.yaml", r"^name:\s*(\S+)", re.M),
        "pypi": need("pyproject.toml", r'^name\s*=\s*"([^"]+)"', re.M),
        "registry": need(".project.yml", r"^\s*registry:\s*(\S+)", re.M),
        "org": need(".project.yml", r"^\s*org:\s*(\S+)", re.M),
        "image_name": need(".project.yml", r"^repository:\s*\n(?:.*\n)*?\s+name:\s*(\S+)", re.M),
        "python_versions": need(".project.yml", r"^\s*versions:\s*\[([^\]]+)\]", re.M),
    }
    return out


def python_versions(coords: dict[str, str]) -> list[str]:
    """The Python versions the images are built for, as listed in the project config."""
    versions = re.findall(r"\d+\.\d+", coords["python_versions"])
    if not versions:
        raise Red("cannot read the python versions from .project.yml")
    return versions


COORDINATE_FILES = [
    "sdk/typescript/package.json",
    "sdk/java/build.gradle",
    "sdk/kotlin/build.gradle.kts",
    "sdk/csharp/src/FINOS.OpenResourceBroker/FINOS.OpenResourceBroker.csproj",
    "sdk/go/go.mod",
    "deploy/helm/orb/Chart.yaml",
    "pyproject.toml",
    ".project.yml",
]


def read_coordinates(api: Api, ref: str) -> dict[str, str]:
    """Package coordinates of every distribution, read from a ref through the API."""
    texts = {}
    for name in COORDINATE_FILES:
        try:
            texts[name] = api.raw(f"contents/{name}", ref=ref)
        except ApiError as exc:
            raise Red(f"cannot read coordinate: {name} at {ref}: {exc}") from exc
    return parse_coordinates(texts)


def read_coordinates_local(root: Path) -> dict[str, str]:
    """Package coordinates of every distribution, read from a checkout."""
    texts = {
        n: (root / n).read_text(encoding="utf-8") for n in COORDINATE_FILES if (root / n).exists()
    }
    return parse_coordinates(texts)


# --------------------------------------------------------------------------- helpers
def sha256(data: bytes) -> str:
    """Hex SHA-256 digest of ``data``."""
    return hashlib.sha256(data).hexdigest()


def get_json(http: Http, url: str, headers: dict[str, str] | None = None) -> Any:
    """GET a URL and decode the JSON body; a failure raises."""
    status, body = http(url, headers)
    if status != 200:
        raise Red(f"{url} answered HTTP {status}")
    return json.loads(body)


def check_summary_table(table: str, allowed: set[str]) -> list[str]:
    """Skipped rows of the release-complete table other than the allowed jobs."""
    bad = []
    for line in table.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 2 and cells[1] == "skipped" and cells[0] not in allowed:
            bad.append(cells[0])
    return bad


def skip_allowed(name: str, prerelease: bool) -> bool:
    """A skipped job is acceptable only for the dispatch-only bootstrap jobs (and the docs jobs of a pre-release)."""
    low = name.lower()
    if "bootstrap" in low:
        return True
    return prerelease and ("docs" in low or "documentation" in low)


def job_problems(jobs: list[dict[str, Any]], prerelease: bool) -> list[str]:
    """Problems with the jobs of the publish run."""
    bad = []
    for j in jobs:
        result = j.get("conclusion")
        if result == "success" or (result == "skipped" and skip_allowed(j["name"], prerelease)):
            continue
        bad.append(f"{j['name']} ({result})")
    return bad


# --------------------------------------------------------------------------- items
class Ctx:
    """Everything a verification item needs: clients, version and cached lookups."""

    def __init__(
        self,
        api: Api,
        http: Http,
        run: Shell,
        version: str,
        *,
        era: str,
        token: str,
        coords_ref: str,
        wait: float = 0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Bind the context to a release and its clients."""
        self.api, self.http, self.run, self.version, self.era, self.token = (
            api,
            http,
            run,
            version,
            era,
            token,
        )
        self.coords_ref, self.wait, self.sleep = coords_ref, wait, sleep
        self.prerelease = "-" in version
        self._coords: dict[str, str] | None = None
        self._release: dict[str, Any] | None = None

    @property
    def coords(self) -> dict[str, str]:
        """Package coordinates, read once."""
        if self._coords is None:
            self._coords = read_coordinates(self.api, self.coords_ref)
        return self._coords

    @property
    def release(self) -> dict[str, Any]:
        """The release object, read once."""
        if self._release is None:
            self._release = self.api.get(f"releases/tags/v{self.version}")
        return self._release

    def auth(self) -> dict[str, str]:
        """Authorization headers for registry calls."""
        return {"Authorization": f"Bearer {self.token}"}

    def retry(self, fn: Callable[[], str]) -> str:
        """Run ``fn`` (returns an error text or empty) until it passes or the wait is spent."""
        deadline = time.monotonic() + self.wait
        while True:
            problem = fn()
            if not problem or time.monotonic() >= deadline:
                return problem
            self.sleep(30)


def item_1(ctx: Ctx) -> list[Result]:
    """Item 1: the publish run succeeded and no job was skipped unexpectedly."""
    v = ctx.version
    if ctx.era == "legacy":
        runs = ctx.api.get(
            "actions/workflows/prod-release.yml/runs", event="release", branch=f"v{v}"
        )["workflow_runs"]
        runs = [r for r in runs if r.get("head_branch") == f"v{v}"]
    else:
        runs = [
            r
            for r in guard.release_runs(guard.list_runs(ctx.api), v)
            if r.get("conclusion") == "success"
        ]
    if not runs:
        return [Result("1", FAIL, f"no successful prod-release run for {v}")]
    run = max(runs, key=lambda r: r["id"])
    jobs = ctx.api.get(f"actions/runs/{run['id']}/jobs", per_page=100)["jobs"]
    bad = job_problems(jobs, ctx.prerelease)
    if bad:
        return [Result("1", FAIL, f"jobs not successful or skipped without being allowed: {bad}")]
    return [Result("1", PASS, f"run {run['id']}")]


def item_2(ctx: Ctx) -> list[Result]:
    """Item 2: the release notes and changelog section match the version."""
    v = ctx.version
    out: list[Result] = []
    try:
        rel = ctx.release
    except ApiError as exc:
        return [
            Result("2a", FAIL, str(exc)),
            Result("2b", FAIL, "no release"),
            Result("2c", FAIL, "no release"),
        ]
    problems = guard.check_release_object(rel, v)
    tag_sha = guard.resolve_tag(ctx.api, f"v{v}")
    if not tag_sha:
        problems.append(f"tag v{v} does not exist")
    if not ctx.prerelease:
        latest = ctx.api.get("releases/latest")
        if latest.get("tag_name") != f"v{v}":
            problems.append(f"releases/latest names {latest.get('tag_name')}, not v{v}")
    out.append(Result("2a", FAIL if problems else PASS, "; ".join(problems)))
    sha = tag_sha or ""
    try:
        text = ctx.api.raw("contents/CHANGELOG.md", ref=f"v{v}")
    except ApiError as exc:
        out.append(Result("2b", FAIL, f"cannot read CHANGELOG.md at v{v}: {exc}"))
    else:
        section = changelog.extract_section(text, v)
        body = rel.get("body") or ""
        if section is None:
            out.append(Result("2b", FAIL, f"CHANGELOG.md at v{v} has no section for v{v}"))
        else:
            sec = section.encode()
            rest = body.encode()[len(sec) :]
            ok = body.encode().startswith(sec) and (
                rest.strip() == b"" or rest.lstrip().startswith(guard.APPENDIX_HEADING.encode())
            )
            out.append(
                Result(
                    "2b",
                    PASS if ok else FAIL,
                    "" if ok else "the release body differs from the stamped section",
                )
            )
    out.append(item_2c(ctx, rel, sha))
    return out


def item_2c(ctx: Ctx, rel: dict[str, Any], sha: str) -> Result:
    """Item 2c: the release-notes appendix lists the late commits exactly."""
    try:
        merge = ctx.api.get(f"commits/{sha}")
    except ApiError as exc:
        return Result("2c", FAIL, f"cannot read the release commit: {exc}")
    ps = guard.parents_of(merge)
    r = ctx.api.get(f"commits/{ps[1]}") if len(ps) == 2 else merge
    if not guard.git_trailers(r["commit"]["message"]):
        return Result(
            "2c", NOT_APPLICABLE if ctx.era == "legacy" else FAIL, "no Release-Requested-By trailer"
        )
    late = guard.late_commits(ctx.api, ps[1] if len(ps) == 2 else sha, ps[0])
    expected = guard.render_appendix(late)
    body = rel.get("body") or ""
    has = guard.APPENDIX_HEADING in body
    if bool(expected) != has:
        return Result(
            "2c",
            FAIL,
            "appendix present but late commits are empty"
            if has
            else "late commits exist but the body has no appendix",
        )
    if expected and expected.strip() not in body:
        return Result("2c", FAIL, "the appendix does not list the late commits exactly")
    return Result("2c", PASS)


def item_3(ctx: Ctx) -> list[Result]:
    """Item 3: release assets and SBOMs are complete."""
    v = ctx.version
    try:
        assets = {a["name"]: a for a in ctx.release["assets"]}
    except ApiError as exc:
        return [Result("3a", FAIL, str(exc)), Result("3b", FAIL, "no release")]
    required = required_assets(v)
    missing = [n for n in required if n not in assets]
    extras = [n for n in assets if n not in required]
    notes = []
    for n in extras:
        notes.append(n + (" (legacy)" if n in LEGACY_EXTRAS else ""))
    res_a = Result(
        "3a",
        FAIL if missing else PASS,
        f"missing: {sorted(missing)}"
        if missing
        else ("notes: " + ", ".join(notes) if notes else ""),
    )
    problems = []
    for n, a in assets.items():
        if not n.endswith(".sha256"):
            continue
        sibling = n[: -len(".sha256")]
        if sibling not in assets:
            problems.append(f"{n} has no sibling")
            continue
        s1, b1 = ctx.http(a["browser_download_url"], None)
        s2, b2 = ctx.http(assets[sibling]["browser_download_url"], None)
        if s1 != 200 or s2 != 200:
            problems.append(f"cannot download {n} or {sibling}")
        elif b1.decode().split()[0] != sha256(b2):
            problems.append(f"{n} does not match {sibling}")
    for n in (f"openapi-v{v}.json", f"attestation-v{v}.intoto.jsonl"):
        if n not in assets:
            problems.append(f"{n} is missing")
            continue
        status, body = ctx.http(assets[n]["browser_download_url"], None)
        try:
            if n.endswith(".json"):
                json.loads(body)
            else:
                [json.loads(line) for line in body.decode().splitlines() if line.strip()]
        except json.JSONDecodeError:
            problems.append(f"{n} does not parse")
    return [res_a, Result("3b", FAIL if problems else PASS, "; ".join(problems))]


def item_4(ctx: Ctx) -> list[Result]:
    """Item 4: PyPI lists the sdist and the wheel."""
    v = pypi_version(ctx.version)
    name = ctx.coords["pypi"]
    try:
        data = get_json(ctx.http, f"https://pypi.org/pypi/{name}/{v}/json")
    except (Red, json.JSONDecodeError) as exc:
        return [Result("4", FAIL, str(exc))]
    files = {u["filename"]: u for u in data.get("urls", [])}
    kinds = {u["packagetype"] for u in files.values()}
    if not {"sdist", "bdist_wheel"} <= kinds:
        return [Result("4", FAIL, f"PyPI lists {sorted(kinds)}, expected sdist and wheel")]
    assets = {a["name"]: a for a in ctx.release["assets"]}
    problems = []
    for fname, info in files.items():
        asset = assets.get(fname)
        if asset is None:
            problems.append(f"{fname} is not a release asset")
            continue
        status, body = ctx.http(asset["browser_download_url"], None)
        if status != 200 or sha256(body) != info["digests"]["sha256"]:
            problems.append(f"{fname}: PyPI digest differs from the release asset")
        prov, _ = ctx.http(f"https://pypi.org/integrity/{name}/{v}/{fname}/provenance", None)
        if prov != 200:
            problems.append(f"{fname}: no PEP 740 provenance (HTTP {prov})")
    if not problems:
        with tempfile.TemporaryDirectory() as d:
            wheel = next(f for f in files if f.endswith(".whl"))
            status, body = ctx.http(files[wheel]["url"], None)
            (Path(d) / wheel).write_bytes(body)
            rc, out = ctx.run(
                [
                    "gh",
                    "attestation",
                    "verify",
                    str(Path(d) / wheel),
                    "--repo",
                    "finos/open-resource-broker",
                ]
            )
            if rc != 0:
                problems.append(f"gh attestation verify failed: {out.strip()[:200]}")
            venv = Path(d) / "venv"
            rc, out = ctx.run([sys.executable, "-m", "venv", str(venv)])
            if rc == 0:
                rc, out = ctx.run([str(venv / "bin" / "pip"), "install", "--quiet", f"{name}=={v}"])
            if rc == 0:
                rc, out = ctx.run([str(venv / "bin" / "orb"), "--version"])
                if rc != 0 or ctx.version.split("-")[0] not in out:
                    problems.append(f"orb --version printed {out.strip()[:80]!r}")
            else:
                problems.append(f"clean install failed: {out.strip()[:200]}")
    return [Result("4", FAIL if problems else PASS, "; ".join(problems))]


def image_revision_ok(label: str, release_sha: str) -> bool:
    """True when the image revision label names the release commit."""
    return len(label) >= 7 and release_sha.startswith(label)


def item_5(ctx: Ctx) -> list[Result]:
    """Item 5: the container image tags, labels and attestations."""
    c = ctx.coords
    image = f"{c['registry']}/{c['org']}/{c['image_name']}"
    v = ctx.version
    pythons = python_versions(c)
    tags = [v] + [f"{v}-python{p}" for p in pythons]
    if not ctx.prerelease:
        tags += ["latest"] + [f"python{p}" for p in pythons]
    problems = []
    digests: dict[str, str] = {}
    for tag in tags:
        rc, out = ctx.run(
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
            problems.append(f"tag {tag} is missing")
    if not ctx.prerelease and digests.get(v) and digests.get(v) != digests.get("latest"):
        problems.append("latest does not equal the version tag")
    source_ref = f"refs/tags/v{v}" if ctx.era == "legacy" else "refs/heads/main"
    digest = digests.get(v, "")
    if digest:
        rc, out = ctx.run(
            [
                "gh",
                "attestation",
                "verify",
                f"oci://{image}@{digest}",
                "--repo",
                "finos/open-resource-broker",
                "--signer-workflow",
                SIGNER,
                "--source-ref",
                source_ref,
            ]
        )
        if rc != 0:
            problems.append(f"attestation does not verify ({source_ref}): {out.strip()[:160]}")
        rc, out = ctx.run(
            [
                "cosign",
                "verify",
                f"{image}@{digest}",
                "--certificate-identity-regexp",
                f"https://github.com/{SIGNER}@.*",
                "--certificate-oidc-issuer",
                "https://token.actions.githubusercontent.com",
            ]
        )
        if rc != 0:
            problems.append(f"cosign verify failed: {out.strip()[:160]}")
        rc, out = ctx.run(
            [
                "docker",
                "buildx",
                "imagetools",
                "inspect",
                f"{image}@{digest}",
                "--format",
                "{{json .Image}}",
            ]
        )
        label = ""
        try:
            label = (
                next(iter(json.loads(out).values()))["config"]["Labels"][
                    "org.opencontainers.image.revision"
                ]
                if rc == 0
                else ""
            )
        except (json.JSONDecodeError, KeyError, StopIteration, TypeError):
            label = ""
        sha = guard.resolve_tag(ctx.api, f"v{v}") or ""
        if not image_revision_ok(label, sha):
            problems.append(
                f"image revision label {label!r} is not a prefix of the release commit {sha[:12]}"
            )
    return [Result("5", FAIL if problems else PASS, "; ".join(problems))]


def item_6(ctx: Ctx) -> list[Result]:
    """Item 6: the npm package is published."""
    pkg, v = ctx.coords["npm"], ctx.version
    problems = []
    dest = _destinations(ctx, "npm")
    if "npmjs" in dest:
        try:
            ok = v in get_json(
                ctx.http, f"https://registry.npmjs.org/{pkg.replace('/', '%2f')}"
            ).get("versions", {})
        except (Red, json.JSONDecodeError) as exc:
            ok = False
            problems.append(str(exc))
        if not ok:
            problems.append(f"{pkg}@{v} is not on npmjs.org")
    if "github" in dest:
        status, body = ctx.http(f"https://npm.pkg.github.com/{pkg.replace('/', '%2f')}", ctx.auth())
        if status != 200 or v not in json.loads(body or b"{}").get("versions", {}):
            problems.append(f"{pkg}@{v} is not on npm.pkg.github.com (HTTP {status})")
    return [_dest_result("6", dest, problems)]


def _destinations(ctx: Ctx, family: str) -> set[str]:
    text = ctx.api.raw("contents/.project.yml", ref=ctx.coords_ref)
    m = re.search(rf"{family}:\s*\{{([^}}]*)\}}", text)
    if not m:
        return set()
    return {
        k.strip()
        for k, val in (p.split(":") for p in m.group(1).split(",") if ":" in p)
        if val.strip() == "true"
    }


def _dest_result(id_: str, dest: set[str], problems: list[str]) -> Result:
    if not dest:
        return Result(id_, NOT_CONFIGURED)
    return Result(id_, FAIL if problems else PASS, "; ".join(problems))


def item_7(ctx: Ctx) -> list[Result]:
    """Item 7: the Maven artifact is published."""
    c, v = ctx.coords, ctx.version
    dest = _destinations(ctx, "maven")
    problems = []
    for group, artifact in (
        (c["java_group"], c["java_artifact"]),
        (c["kotlin_group"], c["kotlin_artifact"]),
    ):
        path = f"{group.replace('.', '/')}/{artifact}"
        if "central" in dest:

            def probe(path: str = path, artifact: str = artifact) -> str:
                """Fetch one artifact path and return a problem text, or empty when it is fine."""
                status, _ = ctx.http(
                    f"https://repo1.maven.org/maven2/{path}/{v}/{artifact}-{v}.pom", None
                )
                return (
                    ""
                    if status == 200
                    else f"{artifact} {v} is not on Maven Central (HTTP {status})"
                )

            msg = ctx.retry(probe)
            if msg:
                problems.append(msg)
        if "github" in dest:
            import base64

            headers = {
                "Authorization": "Basic "
                + base64.b64encode(f"x-access-token:{ctx.token}".encode()).decode()
            }
            status, body = ctx.http(
                f"https://maven.pkg.github.com/finos/open-resource-broker/{path}/maven-metadata.xml",
                headers,
            )
            if status != 200 or f"<version>{v}</version>" not in body.decode():
                problems.append(f"{artifact} {v} is not on maven.pkg.github.com (HTTP {status})")
    return [_dest_result("7", dest, problems)]


def item_8(ctx: Ctx) -> list[Result]:
    """Item 8: the NuGet package is published."""
    nid, v = ctx.coords["nuget"].lower(), ctx.version
    dest = _destinations(ctx, "nuget")
    problems = []
    if "nuget_org" in dest:
        try:
            if v not in get_json(
                ctx.http, f"https://api.nuget.org/v3-flatcontainer/{nid}/index.json"
            ).get("versions", []):
                problems.append(f"{nid} {v} is not on nuget.org")
        except (Red, json.JSONDecodeError) as exc:
            problems.append(str(exc))
    if "github" in dest:
        import base64

        headers = {
            "Authorization": "Basic "
            + base64.b64encode(f"x-access-token:{ctx.token}".encode()).decode()
        }
        status, body = ctx.http(
            f"https://nuget.pkg.github.com/finos/download/{nid}/index.json", headers
        )
        if status != 200 or v not in json.loads(body or b"{}").get("versions", []):
            problems.append(f"{nid} {v} is not on nuget.pkg.github.com (HTTP {status})")
    return [_dest_result("8", dest, problems)]


def item_9(ctx: Ctx) -> list[Result]:
    """Item 9: the Go module tag exists and resolves."""
    v = ctx.version
    a, b = guard.resolve_tag(ctx.api, f"v{v}"), guard.resolve_tag(ctx.api, f"sdk/go/v{v}")
    problems = []
    if not a or a != b:
        problems.append(f"sdk/go/v{v} is {b}, v{v} is {a}")
    try:
        text = ctx.api.raw("contents/sdk/go/orb/version.go", ref=f"sdk/go/v{v}")
        if f'MinCompatibleVersion = "{v}"' not in text:
            problems.append("version.go at the Go tag does not carry the release version")
    except ApiError as exc:
        problems.append(f"cannot read version.go at sdk/go/v{v}: {exc}")
    rc, out = ctx.run(
        [
            "env",
            "GOFLAGS=-mod=mod",
            "GOPROXY=https://proxy.golang.org",
            "go",
            "list",
            "-m",
            f"{ctx.coords['go_module']}@v{v}",
        ]
    )
    if rc != 0:
        problems.append(f"go list failed: {out.strip()[:160]}")
    return [Result("9", FAIL if problems else PASS, "; ".join(problems))]


def item_10(ctx: Ctx) -> list[Result]:
    """Item 10: the Helm chart is pulled and attested."""
    v, c = ctx.version, ctx.coords
    chart = f"oci://ghcr.io/{c['org']}/charts/{c['chart']}"

    def pull() -> str:
        """Pull the chart and return a problem text, or empty when it is fine."""
        with tempfile.TemporaryDirectory() as d:
            rc, out = ctx.run(["helm", "pull", chart, "--version", v, "--destination", d])
            if rc != 0:
                return f"helm pull failed: {out.strip()[:160]}"
            rc, out = ctx.run(["helm", "show", "chart", str(next(Path(d).glob("*.tgz")))])
            if (
                rc != 0
                or f"version: {v}" not in out
                or f"appVersion: {v}" not in out.replace('"', "")
            ):
                return "chart version or appVersion is not the release version"
        return ""

    def attest() -> str:
        """Verify the chart attestation and return a problem text, or empty when it is fine."""
        rc, out = ctx.run(
            [
                "gh",
                "attestation",
                "verify",
                f"{chart}:{v}",
                "--repo",
                "finos/open-resource-broker",
                "--signer-workflow",
                HELM_SIGNER,
                "--source-ref",
                f"refs/tags/v{v}",
            ]
        )
        return "" if rc == 0 else f"chart attestation does not verify: {out.strip()[:160]}"

    a, b = ctx.retry(pull), ctx.retry(attest)
    return [Result("10a", FAIL if a else PASS, a), Result("10b", FAIL if b else PASS, b)]


def docs_problems(
    api: Api,
    http: Http,
    site_url: str,
    version: str,
    *,
    release_sha: str | None = None,
    run: Shell | None = None,
) -> list[str]:
    """Checks (a)-(e) of the docs item: the live site equals the gh-pages tip and the tip holds this release."""
    minor = ".".join(version.split(".")[:2])
    problems = []
    try:
        tip_versions = json.loads(api.raw("contents/versions.json", ref="gh-pages"))
        tip_index = api.raw(f"contents/{minor}/index.html", ref="gh-pages")
    except (ApiError, json.JSONDecodeError) as exc:
        return [f"cannot read the gh-pages tip: {exc}"]
    stamp = int(time.time())
    status, body = http(
        f"{site_url.rstrip('/')}/versions.json?nocache={stamp}", {"Cache-Control": "no-cache"}
    )
    if status != 200:
        problems.append(f"live versions.json answers HTTP {status}")
    elif json.loads(body) != tip_versions:
        problems.append("live versions.json differs from the gh-pages tip")
    status, body = http(
        f"{site_url.rstrip('/')}/{minor}/index.html?nocache={stamp}", {"Cache-Control": "no-cache"}
    )
    if status != 200:
        problems.append(f"live {minor}/index.html answers HTTP {status}")
    elif sha256(body) != sha256(tip_index.encode()):
        problems.append(f"live {minor}/index.html differs from the gh-pages tip")
    if "-" not in version:
        entry = next((e for e in tip_versions if e.get("version") == minor), None)
        if not entry or "latest" not in entry.get("aliases", []):
            problems.append(f"the tip does not list {minor} with alias latest")
    if release_sha:
        commits = api.get("commits", sha="gh-pages", per_page=100)
        prefix = re.compile(rf"^Deployed [0-9a-f]{{7,12}} to {re.escape(minor)}( |$)")
        ok = any(
            prefix.match(c["commit"]["message"])
            and release_sha.startswith(c["commit"]["message"].split()[1])
            for c in commits
        )
        if not ok:
            problems.append(
                f"the tip history has no 'Deployed {release_sha[:9]} to {minor}' commit"
            )
    return problems


def item_11(ctx: Ctx) -> list[Result]:
    """Item 11: the documentation site serves the version."""
    if ctx.prerelease:
        return [Result("11", PASS, "pre-release: docs site unchanged")]
    site = re.search(
        r"^site_url:\s*(\S+)", ctx.api.raw("contents/docs/mkdocs.yml", ref=ctx.coords_ref), re.M
    )
    if not site:
        return [Result("11", FAIL, "docs/mkdocs.yml has no site_url")]
    sha = guard.resolve_tag(ctx.api, f"v{ctx.version}")
    last = [""]

    def check() -> str:
        """Check the docs site once and return a problem text, or empty when it is fine."""
        problems = docs_problems(ctx.api, ctx.http, site.group(1), ctx.version, release_sha=sha)
        last[0] = "; ".join(problems)
        return last[0]

    problem = ctx.retry(check)
    return [Result("11", FAIL if problem else PASS, problem)]


def cleanup_log_problems(log: str, version: str) -> list[str]:
    """Problems found in the cleanup run's log."""
    if re.search(r"No pre-release dev versions found before .*Nothing to do\.", log):
        return []
    kept, delete = (
        "Kept (recent pre-release dev)" in log,
        "Will delete (older pre-release dev)" in log,
    )
    if not (kept and delete):
        return ["the cleanup log has neither the two lists nor the 'Nothing to do' line"]
    protected = {
        "latest",
        version,
        *(f"python3.{m}" for m in range(10, 15)),
        *(f"{version}-python3.{m}" for m in range(10, 15)),
    }
    listed = set(re.findall(r"[\w.\-]+", log.split("Kept (recent pre-release dev)", 1)[1]))
    hit = sorted(protected & {w for w in listed if w in protected})
    return [f"the cleanup lists name protected tags: {hit}"] if hit else []


def item_12(ctx: Ctx) -> list[Result]:
    """Item 12: the dev container cleanup ran after the release."""
    v = ctx.version
    if ctx.prerelease:
        return [Result("12", PASS, "pre-release: cleanup does not run")]

    def find() -> tuple[dict[str, Any] | None, str]:
        """The cleanup run for the release and a problem text."""
        runs = ctx.api.get(
            "actions/workflows/container-cleanup-on-release.yml/runs", event="release"
        )["workflow_runs"]
        run = next((r for r in runs if r.get("head_branch") == f"v{v}"), None)
        if run is None:
            return None, "no container-cleanup-on-release run for this release"
        if run.get("status") != "completed":
            return run, "the cleanup run is still in progress"
        return run, "" if run.get(
            "conclusion"
        ) == "success" else f"the cleanup run concluded {run.get('conclusion')}"

    holder: list[Any] = [None]

    def check() -> str:
        """Check the cleanup run once and return a problem text, or empty when it is fine."""
        run, msg = find()
        holder[0] = run
        return msg

    msg = ctx.retry(check)
    if msg:
        return [Result("12", FAIL, msg)]
    rc, log = ctx.run(["gh", "run", "view", str(holder[0]["id"]), "--repo", ctx.api.repo, "--log"])
    problems = cleanup_log_problems(log, v) if rc == 0 else ["cannot read the cleanup log"]
    return [Result("12", FAIL if problems else PASS, "; ".join(problems))]


def item_13(ctx: Ctx) -> list[Result]:
    """Item 13: informational; the next scan reports what remains."""
    return [Result("13", WITH_NOTE, "informational: the next scan reports what remains")]


def item_14(ctx: Ctx) -> list[Result]:
    """Item 14: no repository setting or published image tag has drifted from the required state."""
    problems = [f.text for f in check_settings_drift(ctx.api)]
    problems += [f.text for f in check_ghcr_drift(ctx.run, ctx.version)]
    return [Result("14", FAIL if problems else PASS, "; ".join(problems)[:600])]


ITEMS: list[Callable[[Ctx], list[Result]]] = [
    item_1,
    item_2,
    item_3,
    item_4,
    item_5,
    item_6,
    item_7,
    item_8,
    item_9,
    item_10,
    item_11,
    item_12,
    item_13,
    item_14,
]
ITEM_IDS: dict[Callable[..., list[Result]], list[str]] = {
    item_1: ["1"],
    item_2: ["2a", "2b", "2c"],
    item_3: ["3a", "3b"],
    item_10: ["10a", "10b"],
}


def run_items(ctx: Ctx, skip: frozenset[str] = frozenset()) -> list[Result]:
    """Run every item (except the skipped ids) and collect the results."""
    results: list[Result] = []
    for fn in ITEMS:
        if set(ITEM_IDS.get(fn, [fn.__name__.removeprefix("item_")])) <= skip:
            continue
        try:
            results += fn(ctx)
        except (Red, ApiError, KeyError, ValueError) as exc:
            ids = ITEM_IDS.get(fn, [fn.__name__.removeprefix("item_")])
            results += [Result(i, FAIL, f"{type(exc).__name__}: {str(exc)[:200]}") for i in ids]
    return results


def render(results: list[Result]) -> str:
    """Render the results as a Markdown table."""
    rows = ["| Item | Result | Detail |", "| --- | --- | --- |"] + [
        f"| {r.id} | {r.status} | {r.detail.replace('|', '/')[:300]} |" for r in results
    ]
    return "\n".join(rows)


# --------------------------------------------------------------------------- release object drift
def release_object_problems(api: Api, http: Http, version: str) -> list[str]:
    """Problems with the release object."""
    ctx = Ctx(
        api, http, lambda a: (1, ""), version, era="current", token="", coords_ref=f"v{version}"
    )
    problems = guard.check_release_object(ctx.release, version)
    sha = guard.resolve_tag(api, f"v{version}")
    pull = guard.latest_release_merge(api)
    if pull and sha and pull.get("merge_commit_sha") != sha:
        problems.append(
            f"tag v{version} is at {sha[:9]}, the release PR merged {str(pull.get('merge_commit_sha'))[:9]}"
        )
    assets = {a["name"]: a for a in ctx.release["assets"]}
    for n, a in assets.items():
        if n.endswith(".sha256") and n[:-7] in assets:
            _, want = http(a["browser_download_url"], None)
            _, data = http(assets[n[:-7]]["browser_download_url"], None)
            if want.decode().split()[:1] != [sha256(data)]:
                problems.append(f"{n} does not match its sibling")
    try:
        pypi = get_json(http, f"https://pypi.org/pypi/orb-py/{pypi_version(version)}/json")
        for u in pypi.get("urls", []):
            if u["filename"] in assets:
                _, data = http(assets[u["filename"]]["browser_download_url"], None)
                if sha256(data) != u["digests"]["sha256"]:
                    problems.append(f"{u['filename']} on the release differs from PyPI")
    except (Red, json.JSONDecodeError) as exc:
        problems.append(f"cannot read PyPI: {exc}")
    try:
        section = changelog.extract_section(
            api.raw("contents/CHANGELOG.md", ref=f"v{version}"), version
        )
        body = (ctx.release.get("body") or "").encode()
        if section and not body.startswith(section.encode()):
            problems.append("the release body differs from the stamped section")
    except ApiError as exc:
        problems.append(f"cannot read CHANGELOG.md at v{version}: {exc}")
    return problems


# --------------------------------------------------------------------------- derive from run title (11.1)
def version_from_title(title: str) -> tuple[str, str]:
    """('verify', version), ('noop', reason) or raise Red for an underivable title."""
    m = RELEASE_TITLE_RE.match(title)
    if m:
        return "verify", m.group(1)
    if title == "Release rehearsal" or title.startswith("Bootstrap "):
        return "noop", "not a release run"
    raise Red(f"cannot derive the release from the run title {title!r}")


# --------------------------------------------------------------------------- CLI
def _shell(argv: list[str]) -> tuple[int, str]:
    p = subprocess.run(argv, capture_output=True, text=True, check=False)  # noqa: S603
    return p.returncode, p.stdout + p.stderr


def main(argv: list[str] | None = None) -> int:
    """Run the verification; returns the process exit status."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default="")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("verify")
    p.add_argument("--version", default="")
    p.add_argument("--title", default="")
    p.add_argument("--era", default="current", choices=["current", "legacy"])
    p.add_argument("--expect-fail", default="")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--wait", type=float, default=1800)
    p.add_argument(
        "--skip-item",
        action="append",
        default=[],
        help="item id to leave out (item 1 cannot hold inside the run it checks)",
    )
    p = sub.add_parser("docs")
    p.add_argument("--version", required=True)
    p.add_argument("--wait", default="0")
    args = ap.parse_args(argv)
    api = Api(args.repo or os.environ["GITHUB_REPOSITORY"])
    try:
        if args.cmd == "docs":
            wait = (
                float(args.wait.rstrip("m")) * 60 if args.wait.endswith("m") else float(args.wait)
            )
            site = re.search(r"^site_url:\s*(\S+)", Path("docs/mkdocs.yml").read_text(), re.M)
            if not site:
                raise Red("docs/mkdocs.yml has no site_url")
            sha = guard.resolve_tag(api, f"v{args.version}")
            ctx = Ctx(
                api,
                http_get,
                _shell,
                args.version,
                era="current",
                token="",
                coords_ref="main",
                wait=wait,
            )
            problem = ctx.retry(
                lambda: "; ".join(
                    docs_problems(api, http_get, site.group(1), args.version, release_sha=sha)
                )
            )
            summary(f"### Docs site\n\n{problem or 'the live site serves the release docs'}")
            return 1 if problem else 0
        version = args.version
        if args.title:
            kind, value = version_from_title(args.title)
            if kind == "noop":
                summary(f"### Release Verify\n\n{value}: nothing to check")
                return 0
            version = value
        if not version:
            raise Red("a version or a run title is required")
        expect = expand_expect(args.expect_fail) if args.dry_run and args.expect_fail else set()
        negative = args.expect_fail.strip().lower() == "negative" and args.dry_run
        token = os.environ.get("GH_TOKEN", "")
        coords_ref = f"v{version}" if guard.resolve_tag(api, f"v{version}") else "main"
        if not negative and coords_ref == "main":
            raise Red(f"tag v{version} does not exist")
        ctx = Ctx(
            api,
            http_get,
            _shell,
            version,
            era=args.era,
            token=token,
            coords_ref=coords_ref,
            wait=args.wait,
        )
        skip = frozenset(args.skip_item)
        unknown = skip - set(SUB_IDS)
        if unknown:
            raise Red(f"unknown --skip-item id {sorted(unknown)}")
        results = run_items(ctx, skip)
        problems = judge(results, expect)
        finish = ""
        if problems and not args.dry_run:
            finish = "\n\n" + resume.finish_text(
                version, guard.resolve_tag(api, f"v{version}") or ""
            )
        summary(
            "### Release Verify "
            + version
            + "\n\n"
            + render(results)
            + ("\n\n" + "\n".join(f"- {p}" for p in problems) if problems else "")
            + finish
        )
        return 1 if problems else 0
    except Red as exc:
        error(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
