"""Tests for the security-exception audit script's OSV ID validation.

Covers:
- VULN_ID_RE accepts the known OSV/vulnerability ID shapes and rejects
  anything else, in particular values that could otherwise be used to
  build an unexpected request URL
- query_osv() rejects an invalid ID before opening any connection
"""

import json
import sys
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

# Ensure dev-tools/ci is importable
_DEV_TOOLS_PATH = str(Path(__file__).parents[2] / "dev-tools" / "ci")
if _DEV_TOOLS_PATH not in sys.path:
    sys.path.insert(0, _DEV_TOOLS_PATH)

import check_security_exceptions  # type: ignore[import]
from check_security_exceptions import (  # type: ignore[import]
    _OSV_OPENER,
    VULN_ID_RE,
    check_exception,
    fetch_requires_python,
    find_fixes,
    load_allow_ghsas,
    load_trivyignore_entries,
    needs_newer_python,
    project_minimum_python,
    python_lower_bound,
    query_osv,
)


@pytest.mark.unit
class TestVulnIdValidation:
    @pytest.mark.parametrize(
        "vuln_id",
        [
            "CVE-2026-53615",
            "GHSA-8mgp-746c-j5xp",
            "DEBIAN-CVE-2026-53615",
            "PYSEC-2026-2078",
        ],
    )
    def test_accepts_known_id_shapes(self, vuln_id):
        assert VULN_ID_RE.match(vuln_id)

    @pytest.mark.parametrize(
        "vuln_id",
        [
            "file:///etc/passwd",
            "../../etc/passwd",
            "CVE-2026",
            "not-an-id",
            "",
        ],
    )
    def test_rejects_unknown_id_shapes(self, vuln_id):
        assert VULN_ID_RE.match(vuln_id) is None

    def test_query_osv_never_opens_connection_for_invalid_id(self):
        with patch.object(_OSV_OPENER, "open") as mock_open:
            result = query_osv("file:///etc/passwd")
        assert result is None
        mock_open.assert_not_called()

    def test_opener_refuses_non_https_schemes(self):
        for url in ("file:///etc/passwd", "ftp://example.invalid/x", "http://example.invalid/"):
            with pytest.raises(urllib.error.URLError):
                _OSV_OPENER.open(url)


def _workflow(tmp_path, body):
    path = tmp_path / "security-code.yml"
    path.write_text(body)
    return path


@pytest.mark.unit
class TestLoadAllowGhsas:
    IDS = ["GHSA-aaaa-bbbb-cccc", "GHSA-dddd-eeee-ffff", "GHSA-gggg-hhhh-jjjj"]

    @pytest.mark.parametrize("indicator", [">-", ">", "|", "|-"])
    def test_block_scalar_spanning_several_lines(self, tmp_path, indicator):
        path = _workflow(
            tmp_path,
            "jobs:\n  review:\n    with:\n"
            f"      allow-ghsas: {indicator}\n"
            "        GHSA-aaaa-bbbb-cccc, GHSA-dddd-eeee-ffff,\n"
            "        GHSA-gggg-hhhh-jjjj\n"
            "      other-input: value\n",
        )
        assert load_allow_ghsas(path) == self.IDS

    def test_inline_value(self, tmp_path):
        path = _workflow(
            tmp_path, "with:\n  allow-ghsas: 'GHSA-aaaa-bbbb-cccc, GHSA-dddd-eeee-ffff'\n"
        )
        assert load_allow_ghsas(path) == self.IDS[:2]

    def test_plain_multiline_value(self, tmp_path):
        path = _workflow(
            tmp_path,
            "with:\n  allow-ghsas:\n    GHSA-aaaa-bbbb-cccc\n    GHSA-dddd-eeee-ffff\nnext: 1\n",
        )
        assert load_allow_ghsas(path) == self.IDS[:2]

    def test_missing_key_or_file(self, tmp_path):
        assert load_allow_ghsas(_workflow(tmp_path, "with:\n  other: 1\n")) == []
        assert load_allow_ghsas(tmp_path / "absent.yml") == []


@pytest.mark.unit
def test_trivyignore_entries_carry_their_purls(tmp_path):
    path = tmp_path / ".trivyignore.yaml"
    path.write_text(
        "vulnerabilities:\n"
        "  - id: CVE-2026-1\n"
        "    purls:\n"
        "      - pkg:deb/debian/libacl1\n"
        "      - pkg:deb/debian/login\n"
        "    statement: x\n"
        "  - id: CVE-2026-2\n"
        "    purls:\n"
        "      - pkg:pypi/Some_Pkg\n"
        "  - id: CVE-2026-3\n"
        "    statement: no purls\n"
    )
    assert load_trivyignore_entries(path) == [
        ("CVE-2026-1", ["pkg:deb/debian/libacl1", "pkg:deb/debian/login"]),
        ("CVE-2026-2", ["pkg:pypi/Some_Pkg"]),
        ("CVE-2026-3", []),
    ]


def _record(ecosystem, name, fixed="1.2.3", aliases=()):
    return {
        "aliases": list(aliases),
        "affected": [
            {
                "package": {"ecosystem": ecosystem, "name": name},
                "ranges": [{"events": [{"introduced": "0"}, {"fixed": fixed}]}],
            }
        ],
    }


@pytest.mark.unit
class TestCheckExceptionEcosystems:
    @pytest.fixture(autouse=True)
    def _no_network(self):
        with patch("check_security_exceptions.fetch_requires_python", return_value=None):
            yield

    def _lookup(self, records):
        requested = []

        def fake_query(vuln_id):
            requested.append(vuln_id)
            return records.get(vuln_id)

        return requested, patch("check_security_exceptions.query_osv", side_effect=fake_query)

    def test_debian_cve_is_looked_up_as_debian_record(self):
        requested, patcher = self._lookup(
            {"DEBIAN-CVE-2026-1": _record("Debian:13", "acl", "2.3.2-3")}
        )
        with patcher:
            fixes = check_exception("CVE-2026-1", ["pkg:deb/debian/libacl1"])
        assert requested == ["DEBIAN-CVE-2026-1"]
        assert fixes == [("acl", "2.3.2-3")]

    def test_pypi_cve_is_never_looked_up_as_debian(self):
        requested, patcher = self._lookup(
            {
                "CVE-2026-2": {"aliases": ["GHSA-cccc-ffff-gggg"], "affected": []},
                "GHSA-cccc-ffff-gggg": _record("PyPI", "Some-Pkg", "4.2.1"),
            }
        )
        with patcher:
            fixes = check_exception("CVE-2026-2", ["pkg:pypi/some_pkg"])
        assert not any(vuln_id.startswith("DEBIAN-") for vuln_id in requested)
        assert requested == ["CVE-2026-2", "GHSA-cccc-ffff-gggg"]
        assert fixes == [("Some-Pkg", "4.2.1")]

    def test_pypi_fix_for_another_package_is_ignored(self):
        _, patcher = self._lookup(
            {
                "CVE-2026-2": {"aliases": ["GHSA-cccc-ffff-gggg"], "affected": []},
                "GHSA-cccc-ffff-gggg": _record("PyPI", "other-package"),
            }
        )
        with patcher:
            assert check_exception("CVE-2026-2", ["pkg:pypi/some-pkg"]) == []

    def test_cve_without_purl_is_not_assumed_to_be_debian(self):
        requested, patcher = self._lookup({})
        with patcher:
            check_exception("CVE-2026-3", [])
        assert requested == ["CVE-2026-3"]

    def test_ghsa_is_looked_up_under_its_own_id(self):
        requested, patcher = self._lookup({"GHSA-cccc-ffff-gggg": _record("PyPI", "x")})
        with patcher:
            assert check_exception("GHSA-cccc-ffff-gggg") == [("x", "1.2.3")]
        assert requested == ["GHSA-cccc-ffff-gggg"]


@pytest.mark.unit
class TestPyPiFixesNeedingNewerPython:
    @pytest.fixture(autouse=True)
    def _minimum_is_310(self):
        fetch_requires_python.cache_clear()
        with patch("check_security_exceptions.project_minimum_python", return_value=(3, 10)):
            yield
        fetch_requires_python.cache_clear()

    @pytest.mark.parametrize(
        ("specifier", "expected"),
        [
            (">=3.11", (3, 11)),
            (">=3.9,<4", (3, 9)),
            (">=3", (3, 0)),
            ("<4", None),
            (None, None),
            ("~=3.11", (3, 11)),
            ("~=3.9.2", (3, 9)),
            ("==3.12.*", (3, 12)),
            ("==3.11.4", (3, 11)),
            ("==3.*", (3, 0)),
            ("===3.11", (3, 11)),
            (">= 3.10", (3, 10)),
            (">3", (3, 0)),
            (">3.10", (3, 10)),
            (">=3.9,<4,!=3.9.1", (3, 9)),
            (">=3.10,~=3.11", (3, 11)),
            ("<=3.12,!=3.11", None),
        ],
    )
    def test_lower_bound(self, specifier, expected):
        assert python_lower_bound(specifier) == expected

    def test_project_minimum_is_read_from_pyproject(self, tmp_path):
        path = tmp_path / "pyproject.toml"
        path.write_text('[project]\nname = "x"\nrequires-python = ">=3.10"\n')
        assert project_minimum_python(path) == (3, 10)

    def test_fix_needing_newer_python_is_suppressed(self):
        with patch("check_security_exceptions.fetch_requires_python", return_value=">=3.11"):
            assert find_fixes(_record("PyPI", "filelock", "4.2.1")) == []

    def test_compatible_release_needing_newer_python_is_suppressed(self):
        with patch("check_security_exceptions.fetch_requires_python", return_value="~=3.11"):
            assert needs_newer_python("filelock", "4.2.2") is True
            assert find_fixes(_record("PyPI", "filelock", "4.2.1")) == []

    def test_fix_without_bound_is_reported(self):
        with patch("check_security_exceptions.fetch_requires_python", return_value=None):
            assert find_fixes(_record("PyPI", "filelock", "4.2.1")) == [("filelock", "4.2.1")]
        with patch("check_security_exceptions.fetch_requires_python", return_value=">=3.8"):
            assert find_fixes(_record("PyPI", "filelock", "4.2.1")) == [("filelock", "4.2.1")]

    def test_lookup_failure_is_reported(self):
        with patch.object(_OSV_OPENER, "open", side_effect=urllib.error.URLError("down")):
            assert fetch_requires_python("filelock", "4.2.1") is None
            assert find_fixes(_record("PyPI", "filelock", "4.2.9")) == [("filelock", "4.2.9")]

    def test_unparseable_response_is_reported(self):
        class _Response:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return b"not json"

        with patch.object(_OSV_OPENER, "open", return_value=_Response()):
            assert needs_newer_python("filelock", "4.2.2") is False

    def test_invalid_name_or_version_never_opens_connection(self):
        with patch.object(_OSV_OPENER, "open") as mock_open:
            assert fetch_requires_python("../x", "1.0") is None
            assert fetch_requires_python("pkg", "1/../../x") is None
        mock_open.assert_not_called()

    def test_non_pypi_fixes_are_not_checked(self):
        with patch("check_security_exceptions.fetch_requires_python") as fetch:
            assert find_fixes(_record("Debian:13", "acl", "2.3.2-3")) == [("acl", "2.3.2-3")]
        fetch.assert_not_called()


EXPIRY_WARNING_DAYS = 14


def test_trivyignore_vulnerability_exceptions_are_well_formed():
    """Each exception carries a typed expiry date and a statement saying why it is ignored.

    Trivy itself stops honouring an entry once expired_at passes, so this test
    does not fail on dates (that would turn every unrelated pull request red on
    the expiry day). It warns from EXPIRY_WARNING_DAYS before, so the entry can
    be re-checked in time.
    """
    import datetime
    import warnings

    import yaml

    root = Path(__file__).parents[2]
    data = yaml.safe_load((root / ".trivyignore.yaml").read_text())
    warn_from = datetime.date.today() + datetime.timedelta(days=EXPIRY_WARNING_DAYS)
    # Only vulnerability exceptions expire; the secrets entry is a path-scoped
    # test fixture with no CVE to re-check.
    for entry in data["vulnerabilities"]:
        expiry = entry.get("expired_at")
        label = f"vulnerabilities:{entry.get('id')}"
        # PyYAML parses an ISO date to datetime.date; a quoted string is a
        # different type that Trivy may not honour.
        assert type(expiry) is datetime.date, f"{label}: expired_at must be a date"
        statement = entry.get("statement")
        assert isinstance(statement, str) and statement.strip(), f"{label}: statement is required"
        if expiry <= warn_from:
            warnings.warn(
                f"{label}: expired_at {expiry} is within {EXPIRY_WARNING_DAYS} days", stacklevel=1
            )


# ---------------------------------------------------------------------------
# Issue filing: no duplicates
# ---------------------------------------------------------------------------

audit = check_security_exceptions

NOW = datetime(2026, 12, 11, tzinfo=timezone.utc)
TITLE = "Security exception CVE-2026-0001 now has a fix"
BOT = "app/github-actions"


def _issue(number, *, title=TITLE, state="OPEN", author=BOT, closed_at=None):
    return {
        "number": number,
        "title": title,
        "state": state,
        "closedAt": closed_at,
        "author": {"login": author},
    }


class _Gh:
    """Records gh argv and answers `issue list` with the given issues."""

    def __init__(self, issues):
        self.issues = issues
        self.calls: list[list[str]] = []

    def __call__(self, argv):
        self.calls.append(argv)
        out = json.dumps(self.issues) if argv[:3] == ["gh", "issue", "list"] else ""
        return SimpleNamespace(stdout=out)

    def verbs(self):
        return [c[2] for c in self.calls]


def _proposal():
    return SimpleNamespace(vuln_id="CVE-2026-0001", fixes=[("pkg", "1.2")], mechanical=False)


@pytest.fixture
def issue_text(monkeypatch):
    monkeypatch.setattr(audit, "issue_body", lambda proposal: "body")
    monkeypatch.setattr(audit, "issue_title", lambda vuln_id: TITLE)


@pytest.mark.unit
class TestFindExistingAuditIssues:
    def test_search_covers_all_states_and_authors(self):
        gh = _Gh([])
        audit.find_existing_audit_issues("o/r", TITLE, run=gh, now=NOW)
        argv = gh.calls[0]
        assert "--state" in argv and argv[argv.index("--state") + 1] == "all"
        assert "--author" not in argv
        assert argv[argv.index("--search") + 1] == f"{TITLE} in:title"
        assert argv[argv.index("--limit") + 1] == "100"

    def test_fuzzy_neighbour_title_is_ignored(self):
        gh = _Gh([_issue(1, title=TITLE + " too"), _issue(2)])
        open_issues, closed = audit.find_existing_audit_issues("o/r", TITLE, run=gh, now=NOW)
        assert open_issues == [(2, BOT)] and closed == []

    def test_closed_window(self):
        gh = _Gh(
            [
                _issue(3, state="CLOSED", closed_at="2026-12-08T00:00:00Z"),
                _issue(4, state="CLOSED", closed_at="2026-10-27T00:00:00Z"),
            ]
        )
        _, closed = audit.find_existing_audit_issues("o/r", TITLE, run=gh, now=NOW)
        assert closed == [3]

    def test_find_audit_issues_argv_is_unchanged(self):
        gh = _Gh([_issue(5)])
        assert audit.find_audit_issues("o/r", TITLE, run=gh) == [5]
        argv = gh.calls[0]
        assert argv[argv.index("--state") + 1] == "open"
        assert argv[argv.index("--author") + 1] == "app/github-actions"


@pytest.mark.unit
class TestEnsureIssue:
    def _run(self, issues):
        gh = _Gh(issues)
        audit.ensure_issue(_proposal(), dry_run=False, run=gh, now=NOW)
        return gh

    def test_creates_when_nothing_exists(self, issue_text):
        assert self._run([]).verbs() == ["list", "create"]

    def test_edits_an_open_bot_issue(self, issue_text):
        gh = self._run([_issue(7)])
        assert gh.verbs() == ["list", "edit"] and gh.calls[1][3] == "7"

    def test_leaves_an_open_human_issue_alone(self, issue_text, capsys):
        gh = self._run([_issue(8, author="someone")])
        assert gh.verbs() == ["list"]
        assert "already tracked by #8" in capsys.readouterr().out

    def test_skips_a_recently_closed_issue(self, issue_text, capsys):
        gh = self._run([_issue(9, state="CLOSED", closed_at="2026-12-08T00:00:00Z")])
        assert gh.verbs() == ["list"]
        assert "recently closed" in capsys.readouterr().out

    def test_refiles_after_the_window(self, issue_text):
        gh = self._run([_issue(10, state="CLOSED", closed_at="2026-10-27T00:00:00Z")])
        assert gh.verbs() == ["list", "create"]

    def test_open_issue_wins_over_closed_one(self, issue_text):
        gh = self._run([_issue(11, state="CLOSED", closed_at="2026-12-08T00:00:00Z"), _issue(12)])
        assert gh.verbs() == ["list", "edit"] and gh.calls[1][3] == "12"

    def test_workflow_serialises_runs(self):
        text = (
            Path(__file__).parents[2] / ".github" / "workflows" / "security-exception-audit.yml"
        ).read_text()
        assert "group: security-exception-audit" in text
        assert "cancel-in-progress: false" in text
