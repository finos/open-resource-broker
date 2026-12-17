"""Adoption proofs and probes that let a release run be finished by running it again.

Fixtures under fixtures/release_resume are recorded from the published 1.12.0 release
(PyPI JSON and PEP 740 provenance, the GHCR attestation verification and image labels, the
jobs of the run that published them).
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest
import release_resume as rr  # type: ignore[import]
from release_common import ApiError, Red  # type: ignore[import]

from .release_testkit import REPO, FakeApi  # type: ignore[import]

FIX = Path(__file__).parent / "fixtures" / "release_resume"
SHA = "429020ecce6ebdfe562f476089d513200811cbc7"
RUN_URI = f"https://github.com/{REPO}/actions/runs/50120625848/attempts/1"
OTHER_URI = f"https://github.com/{REPO}/actions/runs/1/attempts/1"
IMAGE = "ghcr.io/finos/open-resource-broker"
DIGEST = "sha256:9655e29089ef9d4b6182addcf13557f6b7318f07378eb70e57a1b2022fdf38e5"
SDIST = "orb_py-1.12.0.tar.gz"
WHEEL = "orb_py-1.12.0-py3-none-any.whl"


def load(name: str):
    return json.loads((FIX / name).read_text())


def prov(kind: str = "sdist"):
    return load(f"pypi_provenance_{kind}_1.12.0.json")


# ------------------------------------------------------------------ finish command
@pytest.mark.parametrize("version", ["1.12.0", "1.12.0-rc.2", "0.0.1-alpha.10"])
def test_finish_command_accepts_release_versions(version):
    assert rr.finish_command(version, SHA) == (
        f"gh workflow run prod-release.yml --ref main -f version={version} -f sha={SHA}"
    )


@pytest.mark.parametrize(
    "version",
    ["1.12", "v1.12.0", "1.12.0\n", "1.12.0 -f sha=x", "1.12.0-dev.1", "$(id)", "", "1.12.0;ls"],
)
def test_finish_command_rejects_other_versions_without_echo(version):
    with pytest.raises(Red) as exc:
        rr.finish_command(version, SHA)
    assert version.strip() not in str(exc.value) or not version.strip()
    assert rr.finish_text(version, SHA) == rr.GENERIC_FAILURE


@pytest.mark.parametrize("sha", ["429020e", SHA.upper(), SHA + "0", SHA[:-1] + "g", SHA + "\n", ""])
def test_finish_command_rejects_malformed_sha(sha):
    with pytest.raises(Red):
        rr.finish_command("1.12.0", sha)
    assert sha.strip() not in rr.finish_text("1.12.0", sha) or not sha.strip()


# ------------------------------------------------------------------ certificate and provenance
def test_run_uri_is_read_from_the_certificate():
    att = prov()["attestation_bundles"][0]["attestations"][0]
    assert rr.cert_run_uri(att["verification_material"]["certificate"]) == RUN_URI


def test_certificate_without_the_extension_is_rejected():
    with pytest.raises(Red):
        rr.cert_run_uri(base64.b64encode(b"\x30\x00").decode())


@pytest.mark.parametrize("kind,name", [("sdist", SDIST), ("wheel", WHEEL)])
def test_recorded_provenance_is_accepted(kind, name):
    sha = {d["filename"]: d["digests"]["sha256"] for d in load("pypi_json_1.12.0.json")["urls"]}[
        name
    ]
    assert rr.provenance_problems(prov(kind), repo=REPO, filename=name, sha=sha) == []


def test_provenance_from_another_repository_or_workflow_is_rejected():
    p = prov()
    sha = {d["filename"]: d["digests"]["sha256"] for d in load("pypi_json_1.12.0.json")["urls"]}[
        SDIST
    ]
    p["attestation_bundles"][0]["publisher"]["repository"] = "someone/else"
    p["attestation_bundles"][0]["publisher"]["workflow"] = "other.yml"
    problems = rr.provenance_problems(p, repo=REPO, filename=SDIST, sha=sha)
    assert any("someone/else" in x for x in problems)
    assert any("other.yml" in x for x in problems)


def test_provenance_for_another_digest_or_file_is_rejected():
    good = load("pypi_json_1.12.0.json")["urls"]
    sha = {d["filename"]: d["digests"]["sha256"] for d in good}[SDIST]
    assert rr.provenance_problems(prov(), repo=REPO, filename=SDIST, sha="0" * 64)
    assert rr.provenance_problems(prov(), repo=REPO, filename=WHEEL, sha=sha)


def test_pep740_bundle_has_the_sigstore_shape():
    att = prov()["attestation_bundles"][0]["attestations"][0]
    bundle = rr.pep740_bundle(att)
    assert bundle["verificationMaterial"]["certificate"]["rawBytes"]
    assert bundle["dsseEnvelope"]["payloadType"] == "application/vnd.in-toto+json"


# ------------------------------------------------------------------ passing runs
def runs_api(jobs_by_attempt: dict[int, list[dict]], attempts: int = 2) -> FakeApi:
    run = {
        "id": 50120625848,
        "display_title": "Release 1.12.0",
        "head_branch": "main",
        "event": "workflow_dispatch",
        "path": ".github/workflows/prod-release.yml@refs/heads/main",
        "head_sha": SHA,
        "run_attempt": attempts,
        "conclusion": "failure",
    }
    routes = {
        "actions/workflows/prod-release.yml/runs": {"workflow_runs": [run]},
        f"compare/main...{SHA}": {"status": "identical"},
    }
    for n, jobs in jobs_by_attempt.items():
        routes[f"actions/runs/50120625848/attempts/{n}/jobs"] = {"jobs": jobs}
    return FakeApi(routes)


def jobs(conclusion: str) -> list[dict]:
    return [
        {"name": "Get Configuration", "steps": [{"name": rr.VERIFY_STEP, "conclusion": conclusion}]}
    ]


def test_passing_runs_are_read_per_attempt():
    recorded = load("jobs_run_50120625848_attempt_1.json")["jobs"]
    api = runs_api({1: recorded, 2: jobs("failure")})
    assert rr.passing_run_uris(api, "1.12.0") == {RUN_URI}


def test_a_later_passing_attempt_does_not_vouch_for_an_earlier_failing_one():
    api = runs_api({1: jobs("failure"), 2: jobs("success")})
    assert rr.passing_run_uris(api, "1.12.0") == {RUN_URI.replace("attempts/1", "attempts/2")}


def test_runs_for_another_version_or_off_main_are_not_counted():
    api = runs_api({1: jobs("success")})
    assert rr.passing_run_uris(api, "1.13.0") == set()


def test_uris_pass_requires_every_uri_in_the_set():
    assert rr.uris_pass([RUN_URI], {RUN_URI}) == ""
    assert "not a passing" in rr.uris_pass([OTHER_URI], {RUN_URI})
    assert rr.uris_pass([RUN_URI, OTHER_URI], {RUN_URI})
    assert rr.uris_pass([], {RUN_URI})


# ------------------------------------------------------------------ PyPI adoption
class Pypi:
    """Serves the recorded PyPI responses; the file bytes are made to match the recorded digests."""

    def __init__(self, tamper: dict[str, bytes] | None = None):
        self.pages = load("pypi_json_1.12.0.json")
        self.data = {
            u["filename"]: f"bytes of {u['filename']}".encode() for u in self.pages["urls"]
        }
        self.data.update(tamper or {})
        for u in self.pages["urls"]:
            u["digests"]["sha256"] = rr.sha256_of(
                f"bytes of {u['filename']}".encode()
                if u["filename"] not in (tamper or {})
                else b"x"
            )
        self.headers: list[dict | None] = []

    def __call__(self, url, headers=None):
        self.headers.append(headers)
        if url.endswith("/json"):
            return 200, json.dumps(self.pages).encode()
        if "/integrity/" in url:
            name = url.split("/")[-2]
            kind = "sdist" if name.endswith(".tar.gz") else "wheel"
            p = prov(kind)
            att = p["attestation_bundles"][0]["attestations"][0]
            st = json.loads(base64.b64decode(att["envelope"]["statement"]))
            st["subject"][0]["digest"]["sha256"] = rr.sha256_of(self.data[name])
            att["envelope"]["statement"] = base64.b64encode(json.dumps(st).encode()).decode()
            return 200, json.dumps(p).encode()
        for u in self.pages["urls"]:
            if u["url"] == url:
                return 200, self.data[u["filename"]]
        return 404, b""


def verifier(uri: str, rc: int = 0):
    out = json.dumps(
        [{"verificationResult": {"signature": {"certificate": {"runInvocationURI": uri}}}}]
    )

    def run(argv):
        assert argv[:3] == ["gh", "attestation", "verify"]
        return rc, out if rc == 0 else "not verified"

    return run


def adopt(tmp_path, http, run, passing=None, expected=(SDIST, WHEEL)):
    return rr.adopt_pypi(
        api=FakeApi(),
        http=http,
        run=run,
        pypi_name="orb-py",
        pypi_version="1.12.0",
        version="1.12.0",
        expected=set(expected),
        out_dir=tmp_path / "adopted",
        passing={RUN_URI} if passing is None else passing,
    )


def test_pypi_files_with_a_verified_attestation_from_a_passing_run_are_adopted(tmp_path):
    http = Pypi()
    result = adopt(tmp_path, http, verifier(RUN_URI))
    assert result.adopted == sorted([SDIST, WHEEL]) and result.missing == []
    assert (tmp_path / "adopted" / SDIST).read_bytes() == http.data[SDIST]
    assert {"Accept": rr.INTEGRITY_ACCEPT} in http.headers


def test_a_version_pypi_does_not_have_comes_from_the_build(tmp_path):
    def http(url, headers=None):
        return 404, b""

    result = adopt(tmp_path, http, verifier(RUN_URI))
    assert result.adopted == [] and result.missing == sorted([SDIST, WHEEL])


def test_a_partial_pypi_release_adopts_what_exists_and_takes_the_rest_from_the_build(tmp_path):
    http = Pypi()
    http.pages["urls"] = [u for u in http.pages["urls"] if u["filename"] == WHEEL]
    result = adopt(tmp_path, http, verifier(RUN_URI))
    assert result.adopted == [WHEEL] and result.missing == [SDIST]


def test_attestation_from_a_run_that_did_not_pass_provenance_is_rejected(tmp_path):
    with pytest.raises(Red, match="not a passing"):
        adopt(tmp_path, Pypi(), verifier(RUN_URI), passing={OTHER_URI})


def test_verified_run_that_differs_from_the_certificate_is_rejected(tmp_path):
    with pytest.raises(Red):
        adopt(tmp_path, Pypi(), verifier(OTHER_URI), passing={RUN_URI, OTHER_URI})


def test_attestation_that_does_not_verify_is_rejected(tmp_path):
    with pytest.raises(Red, match="does not verify"):
        adopt(tmp_path, Pypi(), verifier(RUN_URI, rc=1))
    assert not (tmp_path / "adopted").exists() or not list((tmp_path / "adopted").iterdir())


def test_a_file_that_differs_from_the_digest_pypi_lists_is_rejected(tmp_path):
    http = Pypi()
    http.data[SDIST] = b"replaced"
    with pytest.raises(Red, match="does not match"):
        adopt(tmp_path, http, verifier(RUN_URI))


def test_an_attestation_for_other_bytes_is_rejected(tmp_path):
    http = Pypi()
    original = http.__call__

    def lying(url, headers=None):
        code, body = original(url, headers)
        if "/integrity/" in url:
            p = json.loads(body)
            att = p["attestation_bundles"][0]["attestations"][0]
            st = json.loads(base64.b64decode(att["envelope"]["statement"]))
            st["subject"][0]["digest"]["sha256"] = "0" * 64
            att["envelope"]["statement"] = base64.b64encode(json.dumps(st).encode()).decode()
            body = json.dumps(p).encode()
        return code, body

    with pytest.raises(Red, match="digest differs"):
        adopt(tmp_path, lying, verifier(RUN_URI))


def test_a_missing_attestation_is_rejected(tmp_path):
    http = Pypi()
    original = http.__call__

    def none(url, headers=None):
        return (404, b"") if "/integrity/" in url else original(url, headers)

    with pytest.raises(Red, match="no PyPI attestation"):
        adopt(tmp_path, none, verifier(RUN_URI))


def test_an_extra_file_on_pypi_is_rejected(tmp_path):
    with pytest.raises(Red, match="did not make"):
        adopt(tmp_path, Pypi(), verifier(RUN_URI), expected=(WHEEL,))


def test_a_file_served_from_another_host_is_rejected(tmp_path):
    http = Pypi()
    http.pages["urls"][0]["url"] = "https://example.com/x.whl"
    with pytest.raises(Red, match="files.pythonhosted.org"):
        adopt(tmp_path, http, verifier(RUN_URI))


# ------------------------------------------------------------------ wheel set
def put(directory: Path, *names: str, text: str = "x") -> None:
    for n in names:
        path = directory / n
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def test_combined_set_prefers_adopted_files_and_fills_from_the_build(tmp_path):
    put(tmp_path / "b", WHEEL, SDIST, text="built")
    put(tmp_path / "a", WHEEL, text="adopted")
    assert rr.combine_wheels(tmp_path / "b", tmp_path / "a", tmp_path / "out") == sorted(
        [SDIST, WHEEL]
    )
    assert (tmp_path / "out" / WHEEL).read_text() == "adopted"
    assert (tmp_path / "out" / SDIST).read_text() == "built"


def test_combined_set_without_adoption_is_the_build(tmp_path):
    put(tmp_path / "b", WHEEL, SDIST)
    assert len(rr.combine_wheels(tmp_path / "b", tmp_path / "missing", tmp_path / "out")) == 2


def test_duplicate_file_names_fail(tmp_path):
    put(tmp_path / "b", WHEEL)
    put(tmp_path / "b" / "nested", WHEEL)
    with pytest.raises(Red, match="duplicate file name"):
        rr.combine_wheels(tmp_path / "b", tmp_path / "a", tmp_path / "out")


def test_duplicate_adopted_names_fail(tmp_path):
    put(tmp_path / "b", WHEEL)
    put(tmp_path / "a", WHEEL)
    put(tmp_path / "a" / "again", WHEEL)
    with pytest.raises(Red, match="duplicate file name"):
        rr.combine_wheels(tmp_path / "b", tmp_path / "a", tmp_path / "out")


def test_an_adopted_file_the_build_did_not_make_fails(tmp_path):
    put(tmp_path / "b", WHEEL)
    put(tmp_path / "a", "orb_py-9.9.9-py3-none-any.whl")
    with pytest.raises(Red, match="did not make"):
        rr.combine_wheels(tmp_path / "b", tmp_path / "a", tmp_path / "out")


# ------------------------------------------------------------------ GHCR adoption
class Registry:
    """A fake docker and gh: tag digests, attestations by digest, and image labels."""

    def __init__(
        self,
        *,
        tags: dict[str, str] | None = None,
        attested: dict[str, str] | None = None,
        labels: dict[str, str] | None = None,
        python: str = "3.10.22",
    ):
        self.python = python
        self.tags = tags if tags is not None else {"1.12.0-python3.10": DIGEST}
        self.attested = attested if attested is not None else {DIGEST: RUN_URI}
        self.labels = labels if labels is not None else {DIGEST: "429020e"}
        self.calls: list[list[str]] = []

    def __call__(self, argv):
        self.calls.append(argv)
        if argv[:4] == ["docker", "buildx", "imagetools", "inspect"]:
            ref = argv[4]
            if "@" in ref:
                digest = ref.split("@")[1]
                label = self.labels.get(digest)
                if label is None:
                    return 1, "not found"
                cfg = {
                    "config": {
                        "Labels": {rr.REVISION_LABEL: label},
                        "Env": [f"PYTHON_VERSION={self.python}"],
                    }
                }
                return 0, json.dumps({"linux/amd64": cfg, "linux/arm64": cfg})
            tag = ref.split(":")[-1]
            if tag not in self.tags:
                return 1, f"ERROR: {ref}: not found"
            return 0, json.dumps({"digest": self.tags[tag]})
        if argv[:3] == ["gh", "attestation", "verify"]:
            digest = argv[3].split("@")[1]
            if digest not in self.attested:
                return 1, "no attestations found"
            return 0, json.dumps(
                [
                    {
                        "verificationResult": {
                            "signature": {
                                "certificate": {"runInvocationURI": self.attested[digest]}
                            }
                        }
                    }
                ]
            )
        raise AssertionError(argv)


def classify(reg, recorded="", passing=None):
    return rr.classify_variant(
        reg,
        repo=REPO,
        image=IMAGE,
        version="1.12.0",
        sha=SHA,
        python="3.10",
        passing={RUN_URI} if passing is None else passing,
        recorded=recorded,
    )


def test_recorded_image_attestation_is_adopted_whole():
    v = classify(Registry())
    assert (v.state, v.digest) == (rr.STATE_FULL, DIGEST)


def test_an_absent_variant_is_built():
    assert classify(Registry(tags={})).state == rr.STATE_NONE


def test_attestation_from_a_run_that_is_not_a_passing_release_run_is_not_adopted():
    v = classify(Registry(attested={DIGEST: OTHER_URI}))
    assert v.state == rr.STATE_NONE and "not a passing" in v.reason


def test_a_valid_attestation_on_an_image_labelled_for_another_commit_is_not_adopted():
    v = classify(Registry(labels={DIGEST: "deadbee"}))
    assert v.state == rr.STATE_NONE and "label" in v.reason


def test_an_image_built_for_another_python_is_rebuilt():
    v = classify(Registry(python="3.12.4"))
    assert v.state == rr.STATE_NONE and "Python 3.10" in v.reason
    assert classify(Registry(python="3.10.22")).state == rr.STATE_FULL
    assert classify(Registry(python="3.100.1")).state == rr.STATE_NONE


def test_a_recorded_image_for_another_python_is_not_adopted_for_its_push_either():
    assert classify(Registry(python="3.11.1", attested={}), recorded=DIGEST).state == rr.STATE_NONE


def test_the_label_is_read_from_the_digest_never_from_a_tag():
    reg = Registry()
    classify(reg)
    label_reads = [c for c in reg.calls if c[5:] == ["--format", "{{json .Image}}"]]
    assert label_reads and all("@" in c[4] for c in label_reads)


def test_an_unattested_image_with_a_recorded_digest_keeps_its_push_only():
    v = classify(Registry(attested={}), recorded=DIGEST)
    assert (v.state, v.digest) == (rr.STATE_PUSH, DIGEST)


def test_an_unattested_image_whose_digest_is_not_the_recorded_one_is_rebuilt():
    other = "sha256:" + "1" * 64
    assert classify(Registry(attested={}), recorded=other).state == rr.STATE_NONE


def test_a_registry_error_is_not_treated_as_absent():
    def broken(argv):
        return 1, "denied: requested access to the resource is denied"

    with pytest.raises(Red):
        classify(broken)


def test_one_wrong_platform_label_blocks_adoption():
    assert rr.label_ok(["429020e", "deadbee"], SHA) is False
    assert rr.label_ok(["429020e", "429020e"], SHA) is True
    assert rr.label_ok([], SHA) is False
    assert rr.label_ok(["429"], SHA) is False


def test_the_recorded_attestation_fixture_names_the_run():
    assert rr.verify_uris(json.dumps(load("ghcr_attestation_verify_3.10.json"))) == [RUN_URI]
    labels = load("ghcr_image_config_3.10.json")
    assert {v["config"]["Labels"][rr.REVISION_LABEL] for v in labels.values()} == {"429020e"}


def test_a_record_is_dropped_when_its_digest_no_longer_verifies():
    stale = "sha256:" + "2" * 64
    good, problems = rr.verify_records(
        Registry(),
        repo=REPO,
        image=IMAGE,
        sha=SHA,
        version="1.12.0",
        records=[
            {"python": "3.10", "version": "1.12.0", "digest": DIGEST},
            {"python": "3.11", "version": "1.12.0", "digest": stale},
            {"python": "3.12", "version": "1.12.0", "digest": "not-a-digest"},
        ],
        passing={RUN_URI},
    )
    assert [r["python"] for r in good] == ["3.10"]
    assert len(problems) == 2


@pytest.mark.parametrize(
    "rec",
    [
        {"python": "3.10", "version": "1.11.0", "digest": DIGEST},
        {"python": "3.10", "digest": DIGEST},
        {"python": "../3.10", "version": "1.12.0", "digest": DIGEST},
        {"python": "3.10;rm", "version": "1.12.0", "digest": DIGEST},
        {"version": "1.12.0", "digest": DIGEST},
    ],
)
def test_a_record_for_another_version_or_with_a_bad_python_is_rejected(rec):
    good, problems = rr.verify_records(
        Registry(),
        repo=REPO,
        image=IMAGE,
        sha=SHA,
        version="1.12.0",
        records=[rec],
        passing={RUN_URI},
    )
    assert good == [] and len(problems) == 1


def test_recorded_digest_is_read_only_from_main_release_runs(tmp_path):
    name = f"digest-1.12.0-{SHA}-python3.10"
    api = FakeApi(
        {
            "actions/artifacts": {
                "artifacts": [
                    {"id": 2, "expired": False, "workflow_run": {"id": 999}},
                    {"id": 1, "expired": False, "workflow_run": {"id": 50120625848}},
                    {"id": 3, "expired": True, "workflow_run": {"id": 50120625848}},
                ]
            }
        }
    )
    downloads = []

    def run(argv):
        downloads.append(argv)
        Path(argv[argv.index("-D") + 1], "digest.txt").write_text(DIGEST + "\n")
        return 0, ""

    got = rr.find_recorded_digest(
        api, run, version="1.12.0", sha=SHA, python="3.10", release_run_ids={50120625848}
    )
    assert got == DIGEST
    assert len(downloads) == 1 and downloads[0][3] == "50120625848" and name in downloads[0]


def test_a_malformed_recorded_digest_is_ignored():
    api = FakeApi(
        {
            "actions/artifacts": {
                "artifacts": [{"id": 1, "expired": False, "workflow_run": {"id": 5}}]
            }
        }
    )

    def run(argv):
        Path(argv[argv.index("-D") + 1], "digest.txt").write_text("sha256:short")
        return 0, ""

    assert (
        rr.find_recorded_digest(
            api, run, version="1.12.0", sha=SHA, python="3.10", release_run_ids={5}
        )
        == ""
    )

    failing = FakeApi({"actions/artifacts": ApiError(500, "x")})
    assert (
        rr.find_recorded_digest(
            failing, run, version="1.12.0", sha=SHA, python="3.10", release_run_ids={5}
        )
        == ""
    )


# ------------------------------------------------------------------ assets
def test_upload_plan_skips_present_assets_and_never_replaces_a_different_wheel():
    existing = {"a.whl": "h1", "b.json": "x", "c.tar.gz": "h3"}
    files = {"a.whl": "h1", "b.json": "different", "c.tar.gz": "other", "d.json": "z"}
    assert rr.upload_plan(existing, files) == (["d.json"], ["c.tar.gz"])


# ------------------------------------------------------------------ probes
def test_maven_pom_url():
    assert (
        rr.maven_pom_url(
            "https://repo1.maven.org/maven2/", "org.finos.open-resource-broker", "a", "1.0.0"
        )
        == "https://repo1.maven.org/maven2/org/finos/open-resource-broker/a/1.0.0/a-1.0.0.pom"
    )


COORDS = {
    "npm": "@finos/open-resource-broker",
    "nuget": "FINOS.OpenResourceBroker",
    "java_group": "org.finos.open-resource-broker",
    "java_artifact": "open-resource-broker-java",
    "kotlin_group": "org.finos.open-resource-broker",
    "kotlin_artifact": "orb-sdk-kotlin",
}
LEGS = [
    ("npm", "npmjs", "java"),
    ("npm", "github", "java"),
    ("maven", "central", "java"),
    ("maven", "github", "java"),
    ("maven", "github", "kotlin"),
    ("nuget", "nuget_org", "java"),
    ("nuget", "github", "java"),
]


def read_state(kind, destination, family, status, body=b"", tries=None):
    url, headers, has = rr.probe_target(
        kind, destination, family=family, version="1.12.0", coords=COORDS, token="tok"
    )
    calls = []

    def http(u, h=None):
        calls.append((u, h))
        return status, body

    state = rr.probe_retrying(lambda: rr.probe_status(*http(url, headers), has), lambda _d: None)
    return state, calls


def listing(kind, destination, version="1.12.0"):
    if kind == "npm":
        return json.dumps({"versions": {version: {}}}).encode()
    if kind == "nuget":
        return json.dumps({"versions": [version]}).encode()
    return f"<metadata><versions><version>{version}</version></versions></metadata>".encode()


@pytest.mark.parametrize(("kind", "destination", "family"), LEGS)
def test_a_404_is_absent_and_a_200_listing_the_version_is_present(kind, destination, family):
    assert read_state(kind, destination, family, 404)[0] == rr.ABSENT
    assert read_state(kind, destination, family, 200, listing(kind, destination))[0] == rr.PRESENT


@pytest.mark.parametrize(("kind", "destination", "family"), LEGS)
@pytest.mark.parametrize("status", [401, 403, 429, 500, 502, 503, 0])
def test_an_unclear_answer_is_retried_then_unknown(kind, destination, family, status):
    state, calls = read_state(kind, destination, family, status)
    assert state == rr.UNKNOWN
    assert len(calls) == rr.PROBE_TRIES


def test_a_listing_without_the_version_is_absent_and_garbage_is_unknown():
    assert (
        read_state("npm", "github", "java", 200, listing("npm", "github", "1.11.0"))[0] == rr.ABSENT
    )
    assert read_state("npm", "github", "java", 200, b"<html>")[0] == rr.UNKNOWN
    assert read_state("maven", "github", "java", 200, listing("maven", "github", "1.11.0"))[0] == (
        rr.ABSENT
    )


def test_a_clear_answer_is_not_retried():
    assert len(read_state("npm", "npmjs", "java", 404)[1]) == 1


def test_an_answer_that_clears_up_ends_the_retries():
    answers = iter([(503, b""), (200, listing("npm", "github"))])
    url, headers, has = rr.probe_target(
        "npm", "github", family="java", version="1.12.0", coords=COORDS, token="tok"
    )
    slept = []
    state = rr.probe_retrying(lambda: rr.probe_status(*next(answers), has), slept.append)
    assert state == rr.PRESENT and slept == [5.0]


def test_the_registry_reads_use_the_verifier_auth_and_npmjs_is_unauthenticated():
    def target(kind, destination, family="java"):
        return rr.probe_target(
            kind, destination, family=family, version="1.12.0", coords=COORDS, token="tok"
        )

    url, headers, _ = target("npm", "npmjs")
    assert url == "https://registry.npmjs.org/@finos%2fopen-resource-broker" and headers is None
    url, headers, _ = target("npm", "github")
    assert url.startswith("https://npm.pkg.github.com/") and headers == {
        "Authorization": "Bearer tok"
    }
    basic = "Basic " + base64.b64encode(b"x-access-token:tok").decode()
    url, headers, _ = target("maven", "github", "kotlin")
    assert url.startswith("https://maven.pkg.github.com/finos/open-resource-broker/")
    assert url.endswith("/orb-sdk-kotlin/maven-metadata.xml") and headers == {
        "Authorization": basic
    }
    url, headers, _ = target("nuget", "github")
    assert url.endswith("/finos.openresourcebroker/index.json") and headers == {
        "Authorization": basic
    }
    assert target("maven", "central")[1] is None and target("nuget", "nuget_org")[1] is None


def test_an_unknown_probe_fails_the_leg_before_it_publishes(monkeypatch, tmp_path):
    outputs = []
    monkeypatch.setattr(rr, "probe_registry", lambda *a, **k: rr.UNKNOWN)
    monkeypatch.setattr(rr, "set_output", lambda k, v: outputs.append((k, v)))
    monkeypatch.setattr(rr, "summary", lambda t: None)
    args = rr.argparse.Namespace(
        kind="maven",
        destination="github",
        family="java",
        version="1.12.0",
        root=str(tmp_path),
        wait=0,
        require=False,
    )
    with pytest.raises(Red, match="no clear answer"):
        rr._cmd_probe(args)
    assert ("exists", "false") in outputs


def test_no_log_matching_heuristic_remains():
    for gone in ("publish_confirmed", "DUPLICATE_RE", "probe_url"):
        assert not hasattr(rr, gone)
    assert "--after-failed-publish" not in Path(rr.__file__).read_text()


def test_credentials_are_dropped_on_a_redirect_to_another_host():
    import urllib.request

    import release_state  # type: ignore[import]

    handler = release_state._DropAuthOnNewHost()
    req = urllib.request.Request(
        "https://maven.pkg.github.com/a", headers={"Authorization": "Basic x"}
    )
    other = handler.redirect_request(
        req, None, 302, "Found", {}, "https://blob.example.net/b?sig=1"
    )
    assert other is not None and not other.has_header("Authorization")
    same = handler.redirect_request(req, None, 302, "Found", {}, "https://maven.pkg.github.com/c")
    assert same is not None and same.get_header("Authorization") == "Basic x"


def test_poll_waits_until_the_check_passes_or_time_runs_out():
    answers = iter([False, False, True])
    slept = []
    assert rr.poll(lambda: next(answers), 3600, slept.append)
    assert slept == [30, 30]
    assert not rr.poll(lambda: False, 0, slept.append)


def test_scan_report_counts_only_critical_and_high():
    report = {
        "Results": [
            {
                "Vulnerabilities": [
                    {"Severity": "HIGH"},
                    {"Severity": "LOW"},
                    {"Severity": "CRITICAL"},
                ]
            },
            {"Vulnerabilities": None},
            {},
        ]
    }
    assert rr.unignored_findings(report) == 2
    assert rr.unignored_findings({}) == 0


def test_the_recorded_image_config_names_its_python():
    configs = [v["config"] for v in load("ghcr_image_config_3.10.json").values()]
    assert rr.python_ok(configs, "3.10")
    assert not rr.python_ok(configs, "3.1")
    assert not rr.python_ok(configs, "3.11")
    assert not rr.python_ok([], "3.10")


def _redirect(newurl, origin="https://maven.pkg.github.com/a"):
    import urllib.request

    import release_state  # type: ignore[import]

    req = urllib.request.Request(
        origin,
        headers={"Authorization": "Basic x", "Proxy-Authorization": "Basic y", "Cookie": "s=1"},
    )
    return release_state._DropAuthOnNewHost().redirect_request(req, None, 302, "Found", {}, newurl)


def test_a_redirect_to_plain_http_on_the_same_host_drops_credentials():
    new = _redirect("http://maven.pkg.github.com/c")
    assert new is not None
    assert not any(new.has_header(h) for h in ("Authorization", "Proxy-authorization", "Cookie"))


def test_a_redirect_to_another_host_drops_every_credential():
    new = _redirect("https://blob.example.net/b?sig=1")
    assert new is not None
    assert not any(new.has_header(h) for h in ("Authorization", "Proxy-authorization", "Cookie"))


def test_a_same_host_https_redirect_keeps_credentials():
    new = _redirect("https://maven.pkg.github.com/c")
    assert new is not None and new.get_header("Authorization") == "Basic x"


@pytest.mark.parametrize(
    "error",
    [
        TimeoutError("timed out"),
        OSError("reset"),
        __import__("http.client").client.IncompleteRead(b""),
    ],
)
def test_a_socket_level_failure_reads_as_no_answer(monkeypatch, error):
    import release_state  # type: ignore[import]

    def boom(*_a, **_k):
        raise error

    monkeypatch.setattr(release_state._OPENER, "open", boom)
    assert release_state.http_get("https://example.net/x") == (0, b"")
    assert rr.probe_status(0, b"", lambda _b: True) == rr.UNKNOWN
