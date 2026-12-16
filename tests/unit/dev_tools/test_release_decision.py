"""The release decision tables: schedule gate, requester, bump decision, stamp helpers."""

from __future__ import annotations

import datetime as dt
import subprocess
from pathlib import Path

import pytest
import release_decision as rd  # type: ignore[import]
from release_common import ApiError, Red, latest_tags, pypi_version, version_key  # type: ignore[import]

from .release_testkit import REPO, FakeApi

D = dt.date
L = "1.11.0"


# --------------------------------------------------------------------------- gate (G1-G16)
@pytest.mark.parametrize(
    ("event", "today", "started", "proceed"),
    [
        ("schedule", D(2027, 1, 4), None, True),  # G1
        ("schedule", D(2026, 12, 7), None, True),  # G2
        ("schedule", D(2026, 12, 14), None, False),  # G3
        ("schedule", D(2026, 12, 28), None, False),  # G4
        ("schedule", D(2026, 11, 1), None, False),  # G5
        ("schedule", D(2026, 12, 6), None, False),  # G6
        ("schedule", D(2026, 11, 30), None, False),  # G7
        ("schedule", D(2027, 2, 1), None, True),  # G8
        ("schedule", D(2027, 3, 1), None, True),  # G9
        ("schedule", D(2027, 1, 1), None, False),  # G10
        ("workflow_dispatch", None, None, True),  # G11
        ("schedule", None, "2027-01-05T00:20:00Z", True),  # G13
        ("schedule", None, "2027-01-05T08:20:00Z", False),  # G14
        ("schedule", None, "2026-12-08T00:10:00Z", True),  # G15
        ("schedule", None, "2026-12-15T00:10:00Z", False),  # G16
    ],
)
def test_gate_rows(event, today, started, proceed):
    got, _ = rd.gate(event, today=today, started_at=rd.parse_iso(started) if started else None)
    assert got is proceed


@pytest.mark.parametrize("event", ["push", "pull_request"])
def test_gate_rejects_other_events(event):  # G12
    with pytest.raises(Red):
        rd.gate(event)


def test_fresh_run_must_be_the_main_tip():  # RQ8, RQ9
    rd.check_fresh("a" * 40, "a" * 40)
    with pytest.raises(Red, match="not current main"):
        rd.check_fresh("a" * 40, "b" * 40)


# --------------------------------------------------------------------------- tags (D25, D26, D40, D41)
def test_latest_tags_ignore_non_strict_and_go_tags():  # D25, D40
    tags = [
        "v1.11.0",
        "v1.12.0rc1",
        "sdk/go/v1.99.0",
        "v1.12.0-rc",
        "v1.12.0-rc.x",
        "v1.12.0-RC.1",
        "v1.10.0",
    ]
    assert latest_tags(tags) == ("1.11.0", "1.11.0")


def test_latest_tags_use_numeric_precedence():  # D41
    assert latest_tags(["v1.11.0", "v1.12.0-rc.2", "v1.12.0-rc.10"]) == ("1.11.0", "1.12.0-rc.10")


def test_stable_is_above_its_prereleases_and_rc10_above_rc2():
    assert (
        version_key("1.12.0")
        > version_key("1.12.0-rc.10")
        > version_key("1.12.0-rc.2")
        > version_key("1.12.0-beta.3")
    )


# --------------------------------------------------------------------------- decide (D1-D44)
def run(**kw):
    base = dict(
        event="schedule", origin="manual", force="auto", latest=L, pyproject=L, commits_since_l=476
    )
    base.update(kw)
    return rd.decide(**base)


ROWS = [
    ("D1", dict(psr_auto="1.12.0"), ("open", "1.12.0")),
    ("D2", dict(psr_auto="1.11.0", commits_since_l=40), ("nothing", "")),
    (
        "D3",
        dict(psr_auto="1.11.0", commits_since_l=0, open_title="chore(release): v1.12.0"),
        ("nothing", ""),
    ),
    ("D4", dict(psr_auto="2.0.0", commits_since_l=90), ("stop", "")),
    (
        "D5",
        dict(event="workflow_dispatch", psr_auto="2.0.0", commits_since_l=90),
        ("open", "2.0.0"),
    ),
    (
        "D6",
        dict(event="workflow_dispatch", force="patch", psr_auto="1.12.0", psr_forced="1.11.1"),
        ("open", "1.11.1"),
    ),
    (
        "D7",
        dict(event="workflow_dispatch", force="patch", psr_forced="1.11.1", commits_since_l=0),
        ("nothing", ""),
    ),
    (
        "D8",
        dict(event="workflow_dispatch", force="minor", psr_forced="1.12.0", commits_since_l=12),
        ("open", "1.12.0"),
    ),
    (
        "D9",
        dict(event="workflow_dispatch", force="major", psr_forced="2.0.0", commits_since_l=0),
        ("nothing", ""),
    ),
    ("D10", dict(event="workflow_dispatch", force="major", psr_forced="2.0.0"), ("open", "2.0.0")),
    (
        "D11",
        dict(event="workflow_dispatch", force="minor", psr_forced="1.11.0", commits_since_l=5),
        ("stop", ""),
    ),
    ("D12", dict(event="workflow_dispatch", origin="scan", psr_auto="1.12.0"), ("open", "1.12.0")),
    (
        "D13",
        dict(event="workflow_dispatch", origin="scan", psr_auto="1.11.0", commits_since_l=6),
        ("open", "1.11.1"),
    ),
    (
        "D14",
        dict(event="workflow_dispatch", origin="scan", psr_auto="1.11.0", commits_since_l=0),
        ("nothing", ""),
    ),
    (
        "D15",
        dict(
            event="workflow_dispatch",
            origin="scan",
            psr_auto="1.12.0",
            open_title="chore(release): v1.12.0",
        ),
        ("keep", "1.12.0"),
    ),
    (
        "D16",
        dict(
            event="workflow_dispatch",
            origin="scan",
            psr_auto="1.11.0",
            commits_since_l=6,
            open_title="chore(release): v1.12.0",
        ),
        ("keep", "1.12.0"),
    ),
    (
        "D17",
        dict(event="workflow_dispatch", origin="scan", force="major", psr_forced="2.0.0"),
        ("stop", ""),
    ),
    (
        "D18",
        dict(event="workflow_dispatch", origin="scan", psr_auto="2.0.0", commits_since_l=90),
        ("stop", ""),
    ),
    (
        "D19",
        dict(psr_auto="1.12.0", open_title="chore(release): v1.12.0", same_tree=True),
        ("keep", "1.12.0"),
    ),
    (
        "D20",
        dict(psr_auto="1.12.0", open_title="chore(release): v1.12.0", same_tree=False),
        ("refresh", "1.12.0"),
    ),
    (
        "D21",
        dict(event="workflow_dispatch", psr_auto="1.12.0", open_title="chore(release): v1.11.5"),
        ("refresh", "1.12.0"),
    ),
    ("D22", dict(psr_auto="1.12.0", open_title="chore(release): v1.11.0"), ("refresh", "1.12.0")),
    ("D23", dict(psr_auto="1.12.0", open_title="release stuff"), ("stop", "")),
    ("D24", dict(psr_auto="1.12.0", pyproject="1.12.0"), ("stop", "")),
    (
        "D29",
        dict(event="workflow_dispatch", force="prerelease", psr_pre="1.12.0-rc.1"),
        ("open", "1.12.0-rc.1"),
    ),
    (
        "D30",
        dict(
            event="workflow_dispatch",
            force="prerelease",
            latest=L,
            pre_latest="1.12.0-rc.1",
            pyproject="1.12.0-rc.1",
            psr_pre="1.12.0-rc.1",
            commits_since_p=0,
        ),
        ("nothing", ""),
    ),
    (
        "D31",
        dict(
            event="workflow_dispatch",
            force="prerelease",
            pre_latest="1.12.0-rc.1",
            pyproject="1.12.0-rc.1",
            psr_pre="1.12.0-rc.2",
            commits_since_p=7,
        ),
        ("open", "1.12.0-rc.2"),
    ),
    (
        "D32",
        dict(
            event="workflow_dispatch",
            force="prerelease",
            pre_kind="alpha",
            pre_latest="1.12.0-rc.1",
            pyproject="1.12.0-rc.1",
            psr_pre="1.12.0-alpha.1",
            commits_since_p=7,
        ),
        ("stop", ""),
    ),
    (
        "D33",
        dict(
            psr_auto="1.12.0",
            pre_latest="1.12.0-rc.2",
            pyproject="1.12.0-rc.2",
            commits_since_l=12,
            commits_since_p=0,
        ),
        ("open", "1.12.0"),
    ),
    (
        "D34",
        dict(event="workflow_dispatch", origin="scan", force="prerelease", psr_pre="1.12.0-rc.1"),
        ("stop", ""),
    ),
    ("D35", dict(force="prerelease", psr_pre="1.12.0-rc.1"), ("stop", "")),
    (
        "D36",
        dict(
            event="workflow_dispatch",
            force="prerelease",
            psr_pre="1.12.0-rc.1",
            open_title="chore(release): v1.12.0-rc.1",
            same_tree=True,
        ),
        ("keep", "1.12.0-rc.1"),
    ),
    (
        "D37",
        dict(psr_auto="1.12.0", open_title="chore(release): v1.12.0-rc.1"),
        ("refresh", "1.12.0"),
    ),
    (
        "D38",
        dict(
            event="workflow_dispatch",
            force="prerelease",
            psr_pre="1.12.0-rc.3",
            commits_since_l=7,
            commits_since_p=7,
            open_title="chore(release): v1.12.0",
        ),
        ("keep", "1.12.0"),
    ),
    (
        "D42",
        dict(
            event="workflow_dispatch",
            origin="scan",
            psr_auto="1.12.0",
            commits_since_l=477,
            open_title="chore(release): v1.11.1",
        ),
        ("refresh", "1.12.0"),
    ),
    (
        "D43",
        dict(
            event="workflow_dispatch",
            force="patch",
            psr_auto="1.12.0",
            psr_forced="1.11.1",
            open_title="chore(release): v1.12.0",
        ),
        ("keep", "1.12.0"),
    ),
    (
        "D44",
        dict(
            event="workflow_dispatch",
            origin="scan",
            psr_auto="1.11.0",
            commits_since_l=6,
            open_title="chore(release): v1.12.0-rc.1",
        ),
        ("keep", "1.12.0-rc.1"),
    ),
]


@pytest.mark.parametrize(("row", "kw", "expect"), ROWS, ids=[r[0] for r in ROWS])
def test_decide_rows(row, kw, expect):
    got = run(**kw)
    assert (got.action, got.version if got.action != "stop" else "") == expect
    assert got.red is (got.action == "stop")


def test_scan_psr_flags_and_forced_flag():
    assert run(event="workflow_dispatch", origin="scan", psr_auto="1.12.0").psr_flag == ""  # D12
    assert (
        run(event="workflow_dispatch", origin="scan", psr_auto="1.11.0", commits_since_l=6).psr_flag
        == "--patch"
    )  # D13
    assert (
        run(event="workflow_dispatch", force="patch", psr_forced="1.11.1").psr_flag == "--patch"
    )  # D6
    got = run(
        event="workflow_dispatch", force="prerelease", pre_kind="beta", psr_pre="1.12.0-beta.1"
    )
    assert got.psr_flag == "--as-prerelease --prerelease-token beta"  # D29


def test_equal_open_pr_asks_for_a_same_tree_check_when_unknown():
    got = run(psr_auto="1.12.0", open_title="chore(release): v1.12.0")
    assert got.action == "refresh" and got.check_same_tree


def test_keep_notes_explain_ignored_requests():
    forced = run(
        event="workflow_dispatch",
        force="patch",
        psr_forced="1.11.1",
        open_title="chore(release): v1.12.0",
    )
    assert "requested patch, ignored: open PR v1.12.0 is higher" in forced.note  # D43
    rc = run(
        event="workflow_dispatch",
        origin="scan",
        psr_auto="1.11.0",
        commits_since_l=6,
        open_title="chore(release): v1.12.0-rc.1",
    )
    assert "no stable v1.11.1 ships until the open pre-release PR" in rc.note  # D44


def test_dry_run_does_not_change_the_decision():  # D27, D28, D39
    # The decision never reads dry_run: the workflow only skips the token and push steps.
    assert "dry_run" not in rd.decide.__code__.co_varnames


def test_empty_psr_output_is_red():
    got = run(psr_auto="")
    assert got.red and "Unexpected version output" in got.reason


def test_psr_error_text_is_part_of_the_red_message():
    got = run(psr_auto="error: Failed to spawn: git")
    assert got.red and "Failed to spawn: git" in got.reason


# --------------------------------------------------------------------------- requester (RQ1-RQ17)
def run_obj(**kw):
    base = {
        "event": "schedule",
        "path": ".github/workflows/security-code.yml",
        "head_branch": "main",
        "head_sha": "s1",
        "status": "in_progress",
        "run_attempt": 1,
        "actor": {"login": "Cron"},
        "triggering_actor": {"login": "cron"},
        "repository": {"full_name": REPO},
    }
    base.update(kw)
    return base


def scan_api(run, on_main="behind"):
    return FakeApi({"actions/runs/77": run, "compare/main...s1": {"status": on_main}})


def req(**kw):
    base = dict(event="workflow_dispatch", actor="alice", triggering_actor="alice", run_attempt=1)
    base.update(kw)
    return rd.derive_requester(**base)


def test_requester_basic_rows():
    assert req(event="schedule", actor="x", triggering_actor="x") == "schedule"  # RQ1
    assert (
        req(event="schedule", actor="x", triggering_actor="Y", run_attempt=2) == "manual:y"
    )  # RQ2
    assert req() == "manual:alice"  # RQ3
    assert req(actor="alice", triggering_actor="Bob", run_attempt=2) == "manual:bob"  # RQ4, RQ7


def test_requester_ignores_the_origin_input_by_construction():
    assert "origin" not in rd.derive_requester.__code__.co_varnames


def test_requester_scan_bot_first_attempt_is_scan():  # RQ5, RQ10
    api = scan_api(run_obj())
    got = req(actor=rd.BOT_ACTOR, triggering_actor=rd.BOT_ACTOR, scan_run_id="77", api=api)
    assert got == "scan"


def test_requester_scan_bot_rerun_by_a_human_does_not_read_the_scan_run():  # RQ6
    api = FakeApi()
    got = req(
        actor=rd.BOT_ACTOR, triggering_actor="Human", run_attempt=2, scan_run_id="77", api=api
    )
    assert got == "manual:human" and not api.calls


@pytest.mark.parametrize(
    ("run", "expect"),
    [
        (run_obj(run_attempt=2, triggering_actor={"login": "H"}), "manual:h"),  # RQ11
        (run_obj(run_attempt=2, triggering_actor={"login": "Cron"}), "manual:cron"),  # RQ12
        (run_obj(triggering_actor={"login": "Other"}), "manual:other"),  # RQ13
        (
            run_obj(event="workflow_dispatch", triggering_actor={"login": "Hand"}),
            "manual:hand",
        ),  # hand-dispatched scan
        (
            run_obj(run_attempt=2, triggering_actor={"login": "MixedCase"}),
            "manual:mixedcase",
        ),  # RQ17
    ],
)
def test_requester_scan_run_rows(run, expect):
    api = scan_api(run)
    assert (
        req(actor=rd.BOT_ACTOR, triggering_actor=rd.BOT_ACTOR, scan_run_id="77", api=api) == expect
    )


@pytest.mark.parametrize(
    ("run", "on_main"),
    [
        (run_obj(status="completed"), "behind"),  # RQ14
        (run_obj(head_branch="topic"), "behind"),  # RQ15
        (run_obj(), "diverged"),  # RQ15
        (run_obj(event="push"), "behind"),
        (run_obj(path=".github/workflows/other.yml"), "behind"),
        (run_obj(repository={"full_name": "x/y"}), "behind"),
    ],
)
def test_requester_scan_run_red_rows(run, on_main):
    with pytest.raises(Red):
        req(
            actor=rd.BOT_ACTOR,
            triggering_actor=rd.BOT_ACTOR,
            scan_run_id="77",
            api=scan_api(run, on_main),
        )


@pytest.mark.parametrize("run_id", ["", "abc"])
def test_requester_scan_needs_a_numeric_run_id(run_id):
    with pytest.raises(Red):
        req(actor=rd.BOT_ACTOR, triggering_actor=rd.BOT_ACTOR, scan_run_id=run_id, api=FakeApi())


def test_requester_lookup_error_and_other_bots_and_events_are_red():
    with pytest.raises(Red):
        req(
            actor=rd.BOT_ACTOR,
            triggering_actor=rd.BOT_ACTOR,
            scan_run_id="77",
            api=FakeApi({"actions/runs/77": ApiError(500)}),
        )
    with pytest.raises(Red):
        req(actor="dependabot[bot]", triggering_actor="dependabot[bot]")
    with pytest.raises(Red):
        req(event="push")


def test_scan_issue_validation():  # RQ16
    api = FakeApi(
        {
            "issues/5": {"state": "open"},
            "issues/6": {"state": "closed"},
            "issues/7": {"state": "open", "pull_request": {}},
        }
    )
    rd.validate_scan_issue(api, "5")
    for bad in ("6", "7", "8", "x"):
        with pytest.raises(Red):
            rd.validate_scan_issue(api, bad)


# --------------------------------------------------------------------------- classify
@pytest.mark.parametrize(
    ("subject", "body", "level"),
    [
        ("feat: add x", "", "minor"),
        ("fix(api): y", "", "patch"),
        ("perf: z", "", "patch"),
        ("docs!: drop", "", "major"),
        ("feat(api)!: drop", "", "major"),
        ("chore: tidy", "BREAKING CHANGE: x", "major"),
        ("chore: tidy", "", "none"),
        ("build(deps): bump", "", "none"),
        ("Merge pull request #1 from a/b", "", "none"),
        ("not conventional", "", "none"),
    ],
)
def test_classify(subject, body, level):
    assert rd.classify(subject, body) == level


# --------------------------------------------------------------------------- stamp helpers
LOCK = '[[package]]\nname = "other"\nversion = "1.0.0"\n\n[[package]]\nname = "orb-py"\nversion = "1.11.0"\nsource = { editable = "." }\n'


def test_stamp_lock_changes_exactly_one_line():
    new = rd.stamp_lock(LOCK, "1.12.0")
    diff = [(a, b) for a, b in zip(LOCK.split("\n"), new.split("\n"), strict=True) if a != b]
    assert diff == [('version = "1.11.0"', 'version = "1.12.0"')]
    assert rd.stamp_lock(new, "1.12.0") == new


@pytest.mark.parametrize(
    ("v", "pep"),
    [
        ("1.12.0-rc.2", "1.12.0rc2"),
        ("1.12.0-beta.1", "1.12.0b1"),
        ("1.12.0-alpha.3", "1.12.0a3"),
        ("1.12.0", "1.12.0"),
    ],
)
def test_stamp_lock_writes_the_pep440_form(v, pep):
    assert f'version = "{pep}"' in rd.stamp_lock(LOCK, v)
    assert pypi_version(v) == pep


def test_stamp_lock_rejects_two_blocks_and_odd_second_line():
    with pytest.raises(Red):
        rd.stamp_lock(LOCK + LOCK.rsplit("\n\n", 1)[-1], "1.12.0")
    with pytest.raises(Red):
        rd.stamp_lock('[[package]]\nname = "orb-py"\nsource = "x"\nversion = "1"\n', "1.12.0")
    with pytest.raises(Red):
        rd.stamp_lock("", "1.12.0")


def test_changed_set_requires_exactly_six_files():
    six = list(rd.SIX_FILES)
    assert rd.changed_set(six) == []
    assert rd.changed_set(six[:-1])
    assert rd.changed_set([*six, "README.md"])
    assert rd.changed_set(["CHANGELOG.md"])


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture
def stamped_repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "a@b.c")
    _git(tmp_path, "config", "user.name", "t")
    for name in rd.SIX_FILES:
        f = tmp_path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("old\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "init")
    return tmp_path


def test_changed_set_cli_accepts_staged_and_unstaged_changes(stamped_repo, monkeypatch):
    for name in rd.SIX_FILES:
        (stamped_repo / name).write_text("new\n")
    _git(stamped_repo, "add", "pyproject.toml", ".project.yml")
    monkeypatch.chdir(stamped_repo)
    assert rd.main(["changed-set"]) == 0
    diff = (stamped_repo / "release.diff").read_text()
    for name in rd.SIX_FILES:
        assert name in diff


def test_changed_set_cli_rejects_missing_or_extra(stamped_repo, monkeypatch):
    monkeypatch.chdir(stamped_repo)
    (stamped_repo / "pyproject.toml").write_text("new\n")
    assert rd.main(["changed-set"]) == 1
    for name in rd.SIX_FILES:
        (stamped_repo / name).write_text("new\n")
    (stamped_repo / "extra.txt").write_text("x")
    _git(stamped_repo, "add", "extra.txt")
    assert rd.main(["changed-set"]) == 1


def test_changed_set_cli_rejects_a_changelog_only_change(stamped_repo, monkeypatch):
    monkeypatch.chdir(stamped_repo)
    (stamped_repo / "CHANGELOG.md").write_text("new\n")
    assert rd.main(["changed-set"]) == 1


LOCK_HEAD = "--- a/uv.lock\n+++ b/uv.lock\n@@ -3 +3 @@\n"


@pytest.mark.parametrize(
    ("diff", "version", "ok"),
    [
        (LOCK_HEAD + '-version = "1.11.0"\n+version = "1.12.0"\n', "1.12.0", True),
        (LOCK_HEAD + '-version = "1.11.0"\n+version = "1.12.0rc2"\n', "1.12.0-rc.2", True),
        (LOCK_HEAD + '-version = "1.11.0"\n+version = "1.12.1"\n', "1.12.0", False),
        (LOCK_HEAD + '-version = "1.11.0"\n+version = "1.12.0-rc.2"\n', "1.12.0-rc.2", False),
        (LOCK_HEAD + '-version = "1.11.0"\n+version = "1.12.0"\n-x = 1\n+x = 2\n', "1.12.0", False),
        (LOCK_HEAD + '+version = "1.12.0"\n', "1.12.0", False),
        (LOCK_HEAD + "", "1.12.0", False),
        (LOCK_HEAD + '-name = "orb-py"\n+version = "1.12.0"\n', "1.12.0", False),
        (LOCK_HEAD + '-version = "1.11.0"\n+  version = "1.12.0"\n', "1.12.0", False),
    ],
)
def test_lock_diff_is_exactly_the_orb_py_version_line(diff, version, ok):
    assert (rd.lock_diff_problems(diff, version) == []) is ok


def test_changed_set_cli_checks_the_lock_diff_when_given_a_version(stamped_repo, monkeypatch):
    monkeypatch.chdir(stamped_repo)
    (stamped_repo / "uv.lock").write_text(LOCK)
    _git(stamped_repo, "add", "-A")
    _git(stamped_repo, "commit", "-qm", "lock")
    for name in rd.SIX_FILES:
        if name != "uv.lock":
            (stamped_repo / name).write_text("new\n")
    assert rd.main(["stamp-lock", "--version", "1.12.0"]) == 0
    assert rd.main(["changed-set", "--version", "1.12.0"]) == 0
    assert rd.main(["changed-set", "--version", "1.13.0"]) == 1
    (stamped_repo / "uv.lock").write_text(LOCK.replace('"other"', '"another"'))
    assert rd.main(["changed-set", "--version", "1.12.0"]) == 1


def test_stamp_lock_leaves_exactly_the_six_names_and_one_lock_line(stamped_repo, monkeypatch):
    monkeypatch.chdir(stamped_repo)
    (stamped_repo / "uv.lock").write_text(LOCK)
    _git(stamped_repo, "add", "-A")
    _git(stamped_repo, "commit", "-qm", "lock")
    assert rd.main(["stamp-lock", "--version", "1.12.0"]) == 0
    stat = _git(stamped_repo, "diff", "--numstat").split()
    assert stat[:2] == ["1", "1"]
    assert rd.main(["stamp-lock", "--version", "1.12.0"]) == 0
    assert _git(stamped_repo, "diff", "--numstat").split()[:2] == ["1", "1"]


def test_same_tree_ignores_the_changelog_date_only():
    a = {n: "x" for n in rd.SIX_FILES}
    b = dict(a)
    a["CHANGELOG.md"] = "## v1.12.0 (2027-01-04)\n- a\n"
    b["CHANGELOG.md"] = "## v1.12.0 (2027-01-05)\n- a\n"
    assert rd.same_tree(a, b)
    b["CHANGELOG.md"] = "## v1.12.0 (2027-01-05)\n- b\n"
    assert not rd.same_tree(a, b)
    b["CHANGELOG.md"] = a["CHANGELOG.md"]
    b["uv.lock"] = "y"
    assert not rd.same_tree(a, b)
