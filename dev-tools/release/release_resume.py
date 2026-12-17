"""Probes and adoption checks that let a release run be finished by running it again.

A release run makes the world match the release and skips what is already there. What
already exists is adopted only with proof that this pipeline made it:

* a PyPI file or a GHCR image is adopted only when its attestation verifies against
  ``prod-release.yml`` on ``refs/heads/main`` and the attestation's run invocation URI names a
  run attempt of ``Release <version>`` whose "Verify release provenance" step succeeded;
* an image must also carry a revision label (read from the attested digest's config blob)
  that is a prefix of the release commit.

Anything unproven is rebuilt from the release commit (images) or taken from the fresh build
(PyPI files). Registry probes for the SDK legs only answer "is this version there".
Standard library only; run as ``python3 dev-tools/release/release_resume.py``.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_guard as guard
from release_common import Api, ApiError, Red, emit, error, set_output, summary
from release_state import http_get

Http = Callable[[str, "dict[str, str] | None"], "tuple[int, bytes]"]
Shell = Callable[[list[str]], "tuple[int, str]"]

VERSION_RE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(-(alpha|beta|rc)\.[0-9]+)?")
SHA_RE = re.compile(r"[0-9a-f]{40}")
DIGEST_RE = re.compile(r"sha256:[0-9a-f]{64}")
VERIFY_STEP = "Verify release provenance"
WORKFLOW = "prod-release.yml"
INTEGRITY_ACCEPT = "application/vnd.pypi.integrity.v1+json"
PUBLISH_PREDICATE = "https://docs.pypi.org/attestations/publish/v1"
# Fulcio extension "Run Invocation URI" (the PEP 740 certificate carries it).
RUN_INVOCATION_OID = bytes.fromhex("060a2b0601040183bf300115")
REVISION_LABEL = "org.opencontainers.image.revision"
GENERIC_FAILURE = "release verification failed; see the run"
HASHED_ASSET_SUFFIXES = (".whl", ".tar.gz")

STATE_FULL, STATE_PUSH, STATE_NONE = "proven-full", "proven-push", "none"


# --------------------------------------------------------------------------- finish command
def finish_command(version: str, sha: str) -> str:
    """The dispatch that finishes a release; raises unless both inputs are strictly well formed."""
    if not VERSION_RE.fullmatch(version) or not SHA_RE.fullmatch(sha):
        raise Red(GENERIC_FAILURE)
    return f"gh workflow run {WORKFLOW} --ref main -f version={version} -f sha={sha}"


def finish_text(version: str, sha: str) -> str:
    """Text for the issue and the summary; never echoes an input that failed validation."""
    try:
        return f"To finish this release, run: {finish_command(version, sha)}"
    except Red:
        return GENERIC_FAILURE


# --------------------------------------------------------------------------- passing runs
def run_uri(repo: str, run_id: int, attempt: int) -> str:
    """The run invocation URI of one attempt, as a certificate records it."""
    return f"https://github.com/{repo}/actions/runs/{run_id}/attempts/{attempt}"


def passing_run_uris(api: Api, version: str) -> set[str]:
    """Run attempts of ``Release <version>`` (main, ``prod-release.yml``) whose provenance step succeeded.

    The step is read per attempt from the jobs API, so an attempt that failed the check is
    never counted just because a later attempt of the same run passed it.
    """
    found: set[str] = set()
    for run in guard.release_runs(guard.list_runs(api), version):
        for attempt in range(1, int(run.get("run_attempt") or 1) + 1):
            try:
                jobs = api.paginate(f"actions/runs/{run['id']}/attempts/{attempt}/jobs", key="jobs")
            except ApiError:
                continue
            if any(
                s.get("name") == VERIFY_STEP and s.get("conclusion") == "success"
                for j in jobs
                for s in j.get("steps", [])
            ):
                found.add(run_uri(api.repo, int(run["id"]), attempt))
    return found


def verify_uris(text: str) -> list[str]:
    """The run invocation URIs of a ``gh attestation verify --format json`` result."""
    try:
        entries = json.loads(text)
        return [
            e["verificationResult"]["signature"]["certificate"]["runInvocationURI"] for e in entries
        ]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise Red(f"cannot read the attestation verification result: {exc}") from exc


def uris_pass(uris: list[str], passing: set[str]) -> str:
    """Empty when every URI names a passing run attempt, else the reason."""
    if not uris:
        return "the attestation carries no run invocation URI"
    for uri in uris:
        if uri not in passing:
            return f"run invocation URI {uri} is not a passing Release run attempt"
    return ""


# --------------------------------------------------------------------------- PEP 740
def _tlv(der: bytes, pos: int) -> tuple[int, int, int]:
    """(tag, content start, content end) of the DER element at ``pos``."""
    tag, first = der[pos], der[pos + 1]
    if first < 0x80:
        return tag, pos + 2, pos + 2 + first
    n = first & 0x7F
    length = int.from_bytes(der[pos + 2 : pos + 2 + n], "big")
    return tag, pos + 2 + n, pos + 2 + n + length


def cert_run_uri(cert_b64: str) -> str:
    """The Run Invocation URI extension (1.3.6.1.4.1.57264.1.21) of a base64 DER certificate."""
    der = base64.b64decode(cert_b64)
    if der.count(RUN_INVOCATION_OID) != 1:
        raise Red("the certificate does not carry exactly one run invocation URI")
    pos = der.index(RUN_INVOCATION_OID) + len(RUN_INVOCATION_OID)
    if der[pos] == 0x01:  # an optional BOOLEAN "critical" flag
        pos += 3
    tag, start, _ = _tlv(der, pos)
    if tag != 0x04:
        raise Red("the run invocation extension is not an octet string")
    tag, start, end = _tlv(der, start)
    if tag != 0x0C:
        raise Red("the run invocation extension is not a UTF-8 string")
    return der[start:end].decode("utf-8")


def pep740_bundle(attestation: dict[str, Any]) -> dict[str, Any]:
    """A Sigstore bundle built from one PEP 740 attestation, in the form ``gh`` verifies."""
    material = attestation["verification_material"]
    envelope = attestation["envelope"]
    return {
        "mediaType": "application/vnd.dev.sigstore.bundle.v0.3+json",
        "verificationMaterial": {
            "certificate": {"rawBytes": material["certificate"]},
            "tlogEntries": material["transparency_entries"],
        },
        "dsseEnvelope": {
            "payload": envelope["statement"],
            "payloadType": "application/vnd.in-toto+json",
            "signatures": [{"sig": envelope["signature"]}],
        },
    }


def provenance_problems(prov: dict[str, Any], *, repo: str, filename: str, sha: str) -> list[str]:
    """Problems with a PyPI provenance document for one file; empty when it names this project."""
    bundles = prov.get("attestation_bundles") or []
    if len(bundles) != 1:
        return [f"expected one attestation bundle, found {len(bundles)}"]
    bundle = bundles[0]
    publisher = bundle.get("publisher") or {}
    problems = []
    if publisher.get("kind") != "GitHub" or publisher.get("repository") != repo:
        problems.append(f"publisher is {publisher.get('repository')!r}, not {repo}")
    if publisher.get("workflow") != WORKFLOW:
        problems.append(f"publisher workflow is {publisher.get('workflow')!r}, not {WORKFLOW}")
    atts = bundle.get("attestations") or []
    if len(atts) != 1:
        return problems + [f"expected one attestation, found {len(atts)}"]
    try:
        statement = json.loads(base64.b64decode(atts[0]["envelope"]["statement"]))
    except (KeyError, ValueError) as exc:
        return problems + [f"unreadable statement: {exc}"]
    subjects = statement.get("subject") or []
    if statement.get("predicateType") != PUBLISH_PREDICATE:
        problems.append("the predicate is not a PyPI publish attestation")
    if len(subjects) != 1 or subjects[0].get("name") != filename:
        problems.append("the attestation subject is not this file")
    elif subjects[0].get("digest", {}).get("sha256") != sha:
        problems.append("the attestation subject digest differs from the file")
    return problems


# --------------------------------------------------------------------------- PyPI adoption
@dataclass
class Adoption:
    """Files taken from PyPI and the names that must come from the fresh build."""

    adopted: list[str]
    missing: list[str]


def sha256_of(data: bytes) -> str:
    """Hex SHA-256 of bytes."""
    return hashlib.sha256(data).hexdigest()


def adopt_pypi(
    *,
    api: Api,
    http: Http,
    run: Shell,
    pypi_name: str,
    pypi_version: str,
    version: str,
    expected: set[str],
    out_dir: Path,
    passing: set[str] | None = None,
) -> Adoption:
    """Adopt every file PyPI already has for the release, or fail closed.

    ``expected`` are the file names the fresh build produced; PyPI may hold a subset. A file
    PyPI has that is not in ``expected`` is an error. Nothing is adopted without a verified
    PEP 740 attestation bound to a passing run attempt.
    """
    status, body = http(f"https://pypi.org/pypi/{pypi_name}/{pypi_version}/json", None)
    if status == 404:
        return Adoption([], sorted(expected))
    if status != 200:
        raise Red(f"PyPI answered HTTP {status} for {pypi_name} {pypi_version}")
    urls = json.loads(body).get("urls", [])
    names = {u["filename"] for u in urls}
    if names - expected:
        raise Red(f"PyPI holds files the build did not make: {sorted(names - expected)}")
    if not names:
        return Adoption([], sorted(expected))
    passing = passing if passing is not None else passing_run_uris(api, version)
    out_dir.mkdir(parents=True, exist_ok=True)
    for entry in urls:
        name = entry["filename"]
        if not entry["url"].startswith("https://files.pythonhosted.org/"):
            raise Red(f"{name} is not served from files.pythonhosted.org")
        code, data = http(entry["url"], None)
        if code != 200:
            raise Red(f"cannot download {name}: HTTP {code}")
        digest = sha256_of(data)
        if digest != entry["digests"]["sha256"]:
            raise Red(f"{name} does not match the digest PyPI lists")
        code, text = http(
            f"https://pypi.org/integrity/{pypi_name}/{pypi_version}/{name}/provenance",
            {"Accept": INTEGRITY_ACCEPT},
        )
        if code != 200:
            raise Red(f"{name} has no PyPI attestation (HTTP {code}); it cannot be adopted")
        prov = json.loads(text)
        problems = provenance_problems(prov, repo=api.repo, filename=name, sha=digest)
        if problems:
            raise Red(f"{name}: " + "; ".join(problems))
        att = prov["attestation_bundles"][0]["attestations"][0]
        cert_uri = cert_run_uri(att["verification_material"]["certificate"])
        reason = uris_pass([cert_uri], passing)
        if reason:
            raise Red(f"{name}: {reason}")
        with tempfile.TemporaryDirectory() as tmp:
            file_path = Path(tmp) / name
            file_path.write_bytes(data)
            bundle_path = Path(tmp) / "bundle.json"
            bundle_path.write_text(json.dumps(pep740_bundle(att)))
            rc, out = run(
                [
                    "gh",
                    "attestation",
                    "verify",
                    str(file_path),
                    "--bundle",
                    str(bundle_path),
                    "--repo",
                    api.repo,
                    "--signer-workflow",
                    f"{api.repo}/.github/workflows/{WORKFLOW}",
                    "--source-ref",
                    "refs/heads/main",
                    "--predicate-type",
                    PUBLISH_PREDICATE,
                    "--format",
                    "json",
                ]
            )
            if rc != 0:
                raise Red(f"{name}: the attestation does not verify: {out.strip()[:200]}")
            verified = uris_pass(verify_uris(out), passing)
            if verified or cert_uri not in verify_uris(out):
                raise Red(f"{name}: {verified or 'the verified run differs from the certificate'}")
            (out_dir / name).write_bytes(data)
    return Adoption(sorted(names), sorted(expected - names))


# --------------------------------------------------------------------------- wheel set
def collect_names(directory: Path) -> dict[str, Path]:
    """File name to path for every file under a directory; a repeated name is an error."""
    found: dict[str, Path] = {}
    if not directory.exists():
        return found
    for path in sorted(p for p in directory.rglob("*") if p.is_file()):
        if path.name in found:
            raise Red(f"duplicate file name {path.name} in {directory}")
        found[path.name] = path
    return found


def combine_wheels(build_dir: Path, adopted_dir: Path, out_dir: Path) -> list[str]:
    """Write the set to publish: adopted files plus the build's files that were not adopted.

    Both inputs are read explicitly (never a glob over both artifacts), a repeated name in
    either fails, and an adopted file the build did not make fails.
    """
    built = collect_names(build_dir)
    adopted = collect_names(adopted_dir)
    extra = set(adopted) - set(built)
    if extra:
        raise Red(f"adopted files the build did not make: {sorted(extra)}")
    out_dir.mkdir(parents=True, exist_ok=True)
    if any(out_dir.iterdir()):
        raise Red(f"{out_dir} is not empty")
    for name, path in {**built, **adopted}.items():
        shutil.copyfile(path, out_dir / name)
    return sorted({**built, **adopted})


# --------------------------------------------------------------------------- GHCR adoption
@dataclass
class Variant:
    """What a matrix leg does with one Python variant of the image."""

    state: str
    digest: str = ""
    reason: str = ""


def tag_digest(run: Shell, image: str, tag: str) -> str:
    """Digest of a tag; empty when the tag is absent; a registry error raises."""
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
    if rc != 0:
        if "not found" in out.lower():
            return ""
        raise Red(f"cannot read {image}:{tag}: {out.strip()[:200]}")
    try:
        digest = str(json.loads(out)["digest"])
    except (json.JSONDecodeError, KeyError) as exc:
        raise Red(f"unreadable manifest for {image}:{tag}") from exc
    if not DIGEST_RE.fullmatch(digest):
        raise Red(f"{image}:{tag} has a malformed digest")
    return digest


def image_configs(run: Shell, image: str, digest: str) -> list[dict[str, Any]]:
    """Config blob of every platform image behind the digest; empty when unreadable."""
    rc, out = run(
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
    if rc != 0:
        return []
    try:
        return [dict(c["config"]) for c in json.loads(out).values()]
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError, ValueError):
        return []


def revision_labels(run: Shell, image: str, digest: str) -> list[str]:
    """Revision labels of every platform image, read from the config blob of the digest."""
    try:
        return [str(c["Labels"][REVISION_LABEL]) for c in image_configs(run, image, digest)]
    except (KeyError, TypeError):
        return []


def python_ok(configs: list[dict[str, Any]], python: str) -> bool:
    """True when every platform image runs the variant's Python (``PYTHON_VERSION`` in its env)."""
    found = [
        e.split("=", 1)[1]
        for c in configs
        for e in c.get("Env") or []
        if e.startswith("PYTHON_VERSION=")
    ]
    return (
        bool(configs)
        and len(found) == len(configs)
        and all(v == python or v.startswith(python + ".") for v in found)
    )


def label_ok(labels: list[str], sha: str) -> bool:
    """True when every label is a prefix (7 or more characters) of the release commit."""
    return bool(labels) and all(len(x) >= 7 and sha.startswith(x) for x in labels)


def prove_digest(
    run: Shell, *, repo: str, image: str, digest: str, sha: str, passing: set[str]
) -> str:
    """Empty when the digest is fully proven; else the reason it is not."""
    rc, out = run(
        [
            "gh",
            "attestation",
            "verify",
            f"oci://{image}@{digest}",
            "--repo",
            repo,
            "--signer-workflow",
            f"{repo}/.github/workflows/{WORKFLOW}",
            "--source-ref",
            "refs/heads/main",
            "--format",
            "json",
        ]
    )
    if rc != 0:
        return f"no attestation from {WORKFLOW} on main: {out.strip()[:160]}"
    reason = uris_pass(verify_uris(out), passing)
    if reason:
        return reason
    if not label_ok(revision_labels(run, image, digest), sha):
        return "the image revision label is not a prefix of the release commit"
    return ""


def classify_variant(
    run: Shell,
    *,
    repo: str,
    image: str,
    version: str,
    sha: str,
    python: str,
    passing: set[str],
    recorded: str = "",
) -> Variant:
    """Decide whether a pushed variant tag is adopted whole, only its push, or not at all.

    ``recorded`` is the digest a trusted run uploaded right after pushing. It proves the push
    (so build and push are skipped) but not the signature, so the leg still signs and attests.
    """
    digest = tag_digest(run, image, f"{version}-python{python}")
    if not digest:
        return Variant(STATE_NONE, reason="the variant tag is absent")
    if not python_ok(image_configs(run, image, digest), python):
        return Variant(
            STATE_NONE, digest, f"the image does not run Python {python}, so it is rebuilt"
        )
    reason = prove_digest(run, repo=repo, image=image, digest=digest, sha=sha, passing=passing)
    if not reason:
        return Variant(STATE_FULL, digest)
    if recorded and recorded == digest:
        return Variant(STATE_PUSH, digest, reason)
    return Variant(STATE_NONE, digest, f"unproven, so it is rebuilt: {reason}")


def find_recorded_digest(
    api: Api,
    run: Shell,
    *,
    version: str,
    sha: str,
    python: str,
    release_run_ids: set[int],
) -> str:
    """The digest a prior ``Release <version>`` run on main recorded for this variant, or empty."""
    name = f"digest-{version}-{sha}-python{python}"
    try:
        listing = api.get("actions/artifacts", name=name, per_page=100)
    except ApiError:
        return ""
    candidates = [
        a
        for a in listing.get("artifacts", [])
        if not a.get("expired") and (a.get("workflow_run") or {}).get("id") in release_run_ids
    ]
    for art in sorted(candidates, key=lambda a: a["id"], reverse=True):
        with tempfile.TemporaryDirectory() as tmp:
            rc, _ = run(
                [
                    "gh",
                    "run",
                    "download",
                    str(art["workflow_run"]["id"]),
                    "--repo",
                    api.repo,
                    "-n",
                    name,
                    "-D",
                    tmp,
                ]
            )
            path = Path(tmp) / "digest.txt"
            if rc == 0 and path.exists():
                value = path.read_text().strip()
                if DIGEST_RE.fullmatch(value):
                    return value
    return ""


PYTHON_RE = re.compile(r"[0-9]+\.[0-9]+")


def verify_records(
    run: Shell,
    *,
    repo: str,
    image: str,
    sha: str,
    version: str,
    records: list[dict[str, str]],
    passing: set[str],
) -> tuple[list[dict[str, str]], list[str]]:
    """(records whose digest verifies now, problems for the rest); a stale record is dropped."""
    good, problems = [], []
    for rec in records:
        python = str(rec.get("python", ""))
        if not PYTHON_RE.fullmatch(python):
            problems.append("a record has a malformed python version")
            continue
        if rec.get("version") != version:
            problems.append(f"python {python}: the record is for another version")
            continue
        digest = rec.get("digest", "")
        if not DIGEST_RE.fullmatch(digest):
            problems.append(f"python {python}: malformed digest")
            continue
        reason = prove_digest(run, repo=repo, image=image, digest=digest, sha=sha, passing=passing)
        if reason:
            problems.append(f"python {python}: {reason}")
        else:
            good.append(rec)
    return good, problems


# --------------------------------------------------------------------------- release assets
def upload_plan(existing: dict[str, str], files: dict[str, str]) -> tuple[list[str], list[str]]:
    """(names to upload, hash mismatches). ``existing`` and ``files`` map asset name to sha256.

    A name already on the release is skipped. A wheel or sdist whose hash differs from the
    asset is a mismatch, never replaced.
    """
    upload, mismatch = [], []
    for name, digest in files.items():
        if name not in existing:
            upload.append(name)
        elif name.endswith(HASHED_ASSET_SUFFIXES) and existing[name] != digest:
            mismatch.append(name)
    return upload, mismatch


# --------------------------------------------------------------------------- registry probes
PRESENT, ABSENT, UNKNOWN = "present", "absent", "unknown"
PROBE_TRIES = 3
PROBE_BACKOFF = (5.0, 15.0)


def _basic(token: str) -> dict[str, str]:
    cred = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return {"Authorization": f"Basic {cred}"}


def probe_status(status: int, body: bytes, has_version: Callable[[bytes], bool]) -> str:
    """Only a 404, or a 200 that does not list the version, is ``absent``; the rest is ``unknown``."""
    if status == 404:
        return ABSENT
    if status != 200:
        return UNKNOWN
    try:
        return PRESENT if has_version(body) else ABSENT
    except (ValueError, AttributeError, TypeError):
        return UNKNOWN


def _lists(version: str, key: str) -> Callable[[bytes], bool]:
    def has(body: bytes) -> bool:
        """True when the JSON listing under ``key`` names the version."""
        listed = json.loads(body).get(key) or {}
        return version in listed

    return has


def maven_pom_url(base: str, group: str, artifact: str, version: str) -> str:
    """URL of the POM of one Maven coordinate in a repository."""
    return f"{base.rstrip('/')}/{group.replace('.', '/')}/{artifact}/{version}/{artifact}-{version}.pom"


def probe_target(
    kind: str, destination: str, *, family: str, version: str, coords: dict[str, str], token: str
) -> tuple[str, dict[str, str] | None, Callable[[bytes], bool]]:
    """(url, headers, version check) of one registry read.

    GitHub Packages are read with the same authenticated GETs the release verifier uses.
    npmjs is read with an unauthenticated HTTPS request so a scoped ``.npmrc`` can never redirect the read.
    """
    anywhere: Callable[[bytes], bool] = lambda _b: True  # noqa: E731
    if kind == "npm":
        name = coords["npm"].replace("/", "%2f")
        host = (
            "https://npm.pkg.github.com"
            if destination == "github"
            else "https://registry.npmjs.org"
        )
        headers = {"Authorization": f"Bearer {token}"} if destination == "github" else None
        return f"{host}/{name}", headers, _lists(version, "versions")
    if kind == "nuget":
        package = coords["nuget"].lower()
        if destination == "github":
            url = f"https://nuget.pkg.github.com/finos/download/{package}/index.json"
            return url, _basic(token), lambda b: version in (json.loads(b).get("versions") or [])
        return (
            f"https://api.nuget.org/v3-flatcontainer/{package}/{version}/{package}.nuspec",
            None,
            anywhere,
        )
    group, artifact = coords[f"{family}_group"], coords[f"{family}_artifact"]
    if destination == "central":
        return (
            maven_pom_url("https://repo1.maven.org/maven2", group, artifact, version),
            None,
            anywhere,
        )
    path = f"{group.replace('.', '/')}/{artifact}"
    return (
        f"https://maven.pkg.github.com/finos/open-resource-broker/{path}/maven-metadata.xml",
        _basic(token),
        lambda b: f"<version>{version}</version>" in b.decode(),
    )


def probe_retrying(read: Callable[[], str], sleep: Callable[[float], None] = time.sleep) -> str:
    """Run ``read`` up to ``PROBE_TRIES`` times while it answers ``unknown``."""
    state = read()
    for delay in PROBE_BACKOFF[: PROBE_TRIES - 1]:
        if state != UNKNOWN:
            break
        sleep(delay)
        state = read()
    return state


def poll(
    check: Callable[[], bool], wait: float, sleep: Callable[[float], None] = time.sleep
) -> bool:
    """Run ``check`` until true or ``wait`` seconds pass (checked every 30 seconds)."""
    deadline = time.monotonic() + wait
    while True:
        if check():
            return True
        if time.monotonic() >= deadline:
            return False
        sleep(30)


# --------------------------------------------------------------------------- scan report
def unignored_findings(report: dict[str, Any]) -> int:
    """Count of CRITICAL and HIGH vulnerabilities in a Trivy JSON report."""
    return sum(
        1
        for result in report.get("Results") or []
        for v in result.get("Vulnerabilities") or []
        if v.get("Severity") in {"CRITICAL", "HIGH"}
    )


# --------------------------------------------------------------------------- CLI
def _shell(argv: list[str]) -> tuple[int, str]:
    p = subprocess.run(argv, capture_output=True, text=True, check=False)  # noqa: S603
    return p.returncode, p.stdout if p.returncode == 0 else p.stdout + p.stderr


def _env(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise Red(f"{name} is not set")
    return value


def _bool(value: bool) -> str:
    return "true" if value else "false"


def _main_dir(args: argparse.Namespace) -> Path:
    return Path(args.root)


def _cmd_finish(args: argparse.Namespace) -> int:
    text = finish_text(args.version, args.sha)
    summary(f"### Finishing this release\n\n{text}")
    set_output("text", text)
    return 0


def _cmd_adopt_wheel(args: argparse.Namespace, api: Api) -> int:
    build = collect_names(Path(args.build_dir))
    if not build:
        raise Red(f"no build output in {args.build_dir}")
    from release_common import pypi_version

    result = adopt_pypi(
        api=api,
        http=http_get,
        run=_shell,
        pypi_name=args.pypi_name,
        pypi_version=pypi_version(args.version),
        version=args.version,
        expected=set(build),
        out_dir=Path(args.out_dir),
    )
    set_output("adopted", _bool(bool(result.adopted)))
    summary(
        f"### PyPI files\n\nadopted: {', '.join(result.adopted) or 'none'}\n\n"
        f"from the build: {', '.join(result.missing) or 'none'}"
    )
    return 0


def _cmd_combine(args: argparse.Namespace) -> int:
    names = combine_wheels(Path(args.build_dir), Path(args.adopted_dir), Path(args.out_dir))
    emit("\n".join(names))
    return 0


def _cmd_adopt_variant(args: argparse.Namespace, api: Api) -> int:
    passing = passing_run_uris(api, args.version)
    runs = {int(r["id"]) for r in guard.release_runs(guard.list_runs(api), args.version)}
    recorded = find_recorded_digest(
        api, _shell, version=args.version, sha=args.sha, python=args.python, release_run_ids=runs
    )
    variant = classify_variant(
        _shell,
        repo=api.repo,
        image=args.image,
        version=args.version,
        sha=args.sha,
        python=args.python,
        passing=passing,
        recorded=recorded,
    )
    set_output("state", variant.state)
    set_output("digest", variant.digest)
    summary(
        f"### Image python{args.python}\n\n{variant.state} {variant.digest} {variant.reason}".strip()
    )
    return 0


def _cmd_write_record(args: argparse.Namespace) -> int:
    if not DIGEST_RE.fullmatch(args.digest):
        raise Red("the digest is malformed")
    rec = {
        "version": args.version,
        "python": args.python,
        "image": args.image,
        "digest": args.digest,
    }
    Path(args.out).write_text(json.dumps(rec))
    return 0


def _cmd_verify_records(args: argparse.Namespace, api: Api) -> int:
    records = [json.loads(p.read_text()) for p in sorted(Path(args.dir).rglob("*.json"))]
    passing = passing_run_uris(api, args.version)
    good, problems = verify_records(
        _shell,
        repo=api.repo,
        image=args.image,
        sha=args.sha,
        version=args.version,
        records=records,
        passing=passing,
    )
    conflicts = []
    for rec in good:
        current = tag_digest(_shell, args.image, f"{args.version}-python{rec['python']}")
        if current != rec["digest"]:
            conflicts.append(
                f"python {rec['python']}: the tag {args.version}-python{rec['python']} points at "
                f"{current or 'nothing'}, not at the verified digest"
            )
    good = [r for r in good if not any(c.startswith(f"python {r['python']}:") for c in conflicts)]
    Path(args.out).write_text(json.dumps({r["python"]: r["digest"] for r in good}))
    set_output("pythons", ",".join(r["python"] for r in good))
    summary(
        "### Image variants\n\n"
        + ("\n".join(f"- {p}" for p in [*problems, *conflicts]) or "all records verify")
    )
    if conflicts:
        raise Red("a variant tag differs from its verified digest; nothing is re-pointed over it")
    return 0


def _cmd_upload_assets(args: argparse.Namespace, api: Api) -> int:
    files = {Path(f).name: Path(f) for f in args.files}
    if len(files) != len(args.files):
        raise Red("two files share a name")
    release = api.get(f"releases/tags/v{args.version}")
    existing: dict[str, str] = {}
    for asset in release.get("assets", []):
        digest = str(asset.get("digest") or "")
        if not digest and asset["name"].endswith(HASHED_ASSET_SUFFIXES):
            status, data = http_get(asset["browser_download_url"], None)
            if status != 200:
                raise Red(f"cannot read asset {asset['name']}: HTTP {status}")
            digest = sha256_of(data)
        existing[asset["name"]] = digest.removeprefix("sha256:")
    hashes = {n: sha256_of(p.read_bytes()) for n, p in files.items()}
    upload, mismatch = upload_plan(existing, hashes)
    if mismatch:
        raise Red(f"assets already on the release differ from this build: {sorted(mismatch)}")
    for name in upload:
        rc, out = _shell(["gh", "release", "upload", f"v{args.version}", str(files[name])])
        if rc != 0:
            raise Red(f"cannot upload {name}: {out.strip()[:200]}")
    summary(
        f"### Release assets\n\nuploaded: {', '.join(upload) or 'none'}\n\n"
        f"already present: {', '.join(sorted(set(files) - set(upload))) or 'none'}"
    )
    return 0


def probe_registry(
    kind: str,
    *,
    destination: str,
    family: str,
    version: str,
    root: Path,
    wait: float,
    http: Http = http_get,
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    """Probe one registry. ``unknown`` (after bounded retries) means no clear answer."""
    from verify_release import read_coordinates_local

    try:
        url, headers, has_version = probe_target(
            kind,
            destination,
            family=family,
            version=version,
            coords=read_coordinates_local(root),
            token=os.environ.get("GH_TOKEN", ""),
        )
    except (KeyError, OSError, ValueError, Red) as exc:
        emit(f"::warning::the {kind} probe could not run ({type(exc).__name__})")
        return UNKNOWN
    state = UNKNOWN

    def read() -> str:
        """Read the registry once."""
        status, body = http(url, headers)
        return probe_status(status, body, has_version)

    def check() -> bool:
        """Read with retries and remember the answer."""
        nonlocal state
        state = probe_retrying(read, sleep)
        return state == PRESENT

    poll(check, wait, sleep)
    return state


def _cmd_probe(args: argparse.Namespace) -> int:
    state = probe_registry(
        args.kind,
        destination=args.destination,
        family=args.family,
        version=args.version,
        root=_main_dir(args),
        wait=args.wait,
    )
    set_output("exists", _bool(state == PRESENT))
    set_output("state", state)
    summary(f"### Probe {args.kind} {args.destination}\n\n{args.version}: {state}")
    if state == UNKNOWN:
        raise Red(
            f"the {args.kind} registry ({args.destination}) gave no clear answer for {args.version}; "
            "nothing was published. Run the finish command again."
        )
    if args.require and state != PRESENT:
        raise Red(f"{args.version} is not served yet")
    return 0


def _cmd_probe_all(args: argparse.Namespace) -> int:
    """Probe the version in every registry; fail unless each one serves it."""
    legs = [
        ("npm", "npmjs", "java"),
        ("npm", "github", "java"),
        ("maven", "central", "java"),
        ("maven", "central", "kotlin"),
        ("maven", "github", "java"),
        ("maven", "github", "kotlin"),
        ("nuget", "nuget_org", "java"),
        ("nuget", "github", "java"),
    ]
    rows, bad = [], []
    for kind, destination, family in legs:
        state = probe_registry(
            kind,
            destination=destination,
            family=family,
            version=args.version,
            root=_main_dir(args),
            wait=0,
        )
        label = f"{kind} {destination}" + (f" {family}" if kind == "maven" else "")
        rows.append(f"| {label} | {state} |")
        if state != PRESENT:
            bad.append(f"{label}: {state}")
    summary(
        f"### Registries, {args.version}\n\n| registry | state |\n| --- | --- |\n" + "\n".join(rows)
    )
    if bad:
        raise Red("not served: " + "; ".join(bad))
    return 0


def _cmd_scan_report(args: argparse.Namespace) -> int:
    counts: dict[str, int] = {}
    for path in sorted(Path(args.dir).glob("trivy-filtered-*.json")):
        counts[path.stem.removeprefix("trivy-filtered-")] = unignored_findings(
            json.loads(path.read_text())
        )
    total = sum(counts.values())
    text = (
        f"Release {args.version}: the container scan found {total} critical or high finding(s) "
        f"that no ignore entry covers ({', '.join(f'{k}: {v}' for k, v in counts.items() if v)}). "
        f"The images are published. Reports are attached to the release; run: {args.url}"
    )
    set_output("findings", str(total))
    set_output("text", text if total else "")
    summary(
        "### Container scan\n\n" + (text if total else "No unignored critical or high findings.")
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run the command; returns the process exit status."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default="")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("finish-command")
    p.add_argument("--version", required=True)
    p.add_argument("--sha", required=True)
    p = sub.add_parser("adopt-wheel")
    p.add_argument("--version", required=True)
    p.add_argument("--pypi-name", required=True)
    p.add_argument("--build-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p = sub.add_parser("combine-wheels")
    p.add_argument("--build-dir", required=True)
    p.add_argument("--adopted-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p = sub.add_parser("adopt-variant")
    p.add_argument("--version", required=True)
    p.add_argument("--sha", required=True)
    p.add_argument("--python", required=True)
    p.add_argument("--image", required=True)
    p = sub.add_parser("write-record")
    p.add_argument("--version", required=True)
    p.add_argument("--python", required=True)
    p.add_argument("--image", required=True)
    p.add_argument("--digest", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("verify-records")
    p.add_argument("--version", required=True)
    p.add_argument("--sha", required=True)
    p.add_argument("--image", required=True)
    p.add_argument("--dir", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("upload-assets")
    p.add_argument("--version", required=True)
    p.add_argument("files", nargs="+")
    p = sub.add_parser("probe")
    p.add_argument("kind", choices=["npm", "maven", "nuget"])
    p.add_argument("--version", required=True)
    p.add_argument("--destination", required=True)
    p.add_argument("--family", default="java", choices=["java", "kotlin"])
    p.add_argument("--root", default=".")
    p.add_argument("--wait", type=float, default=0)
    p.add_argument("--require", action="store_true", help="exit 1 unless the version is present")
    p = sub.add_parser("probe-all")
    p.add_argument("--version", required=True)
    p.add_argument("--root", default=".")
    p = sub.add_parser("scan-report")
    p.add_argument("--version", required=True)
    p.add_argument("--dir", required=True)
    p.add_argument("--url", required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "finish-command":
            return _cmd_finish(args)
        if args.cmd == "combine-wheels":
            return _cmd_combine(args)
        if args.cmd == "write-record":
            return _cmd_write_record(args)
        if args.cmd == "probe":
            return _cmd_probe(args)
        if args.cmd == "probe-all":
            return _cmd_probe_all(args)
        if args.cmd == "scan-report":
            return _cmd_scan_report(args)
        api = Api(args.repo or _env("GITHUB_REPOSITORY"))
        if args.cmd == "adopt-wheel":
            return _cmd_adopt_wheel(args, api)
        if args.cmd == "adopt-variant":
            return _cmd_adopt_variant(args, api)
        if args.cmd == "verify-records":
            return _cmd_verify_records(args, api)
        return _cmd_upload_assets(args, api)
    except (Red, ApiError) as exc:
        error(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
