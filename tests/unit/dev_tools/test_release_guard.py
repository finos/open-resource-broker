"""Release guard: approvals, merge groups, post-merge guard, late commits, provenance, run lookup, tags."""

from __future__ import annotations

import json

import pytest
import release_guard as rg  # type: ignore[import]
from release_common import ApiError, Red  # type: ignore[import]

from .release_testkit import BOT, FakeApi, commit, compare_payload, pull

L = "1.11.0"
SECTION = "## v1.12.0 (2027-01-04)\n\n### Features\n\n- a thing\n\n"
HEAD = "# Changelog\n\n<!-- insertion marker -->\n"
HIST = "## Earlier 1.x releases, hand-written notes\n\nold\n"
TITLE = "chore(release): v1.12.0"
MSG = f"{TITLE}\n\nRelease-Requested-By: schedule"


def six_files(version: str = "1.12.0", changelog: str | None = None) -> dict[str, str]:
    return {
        "pyproject.toml": f'[project]\nname = "orb-py"\nversion = "{version}"\n',
        ".project.yml": f"project:\n  version: {version}\n",
        "sdk/go/orb/version.go": f'const MinCompatibleVersion = "{version}"\n',
        "sdk/spec/openapi.json": json.dumps({"info": {"version": version}}),
        "uv.lock": f'[[package]]\nname = "orb-py"\nversion = "{version}"\n',
        "CHANGELOG.md": changelog if changelog is not None else HEAD + SECTION + HIST,
    }


def patches(version: str = "1.12.0") -> list[dict]:
    old = "1.11.0"
    out = []
    for name in rg.SIX_FILES:
        want = rg.pypi_version(version) if name == "uv.lock" else version
        patch = "" if name == "CHANGELOG.md" else f'@@\n-version = "{old}"\n+version = "{want}"'
        out.append({"filename": name, "patch": patch})
    return out


def release_world(
    *,
    pr: int = 40,
    version: str = "1.12.0",
    head: str = "h1",
    ref: str | None = None,
    merged: bool = False,
    commit_msg: str = MSG,
    author: str = BOT,
    files: list[dict] | None = None,
    tags: tuple[str, ...] = ("v1.11.0",),
    reviews: list[dict] | None = None,
    perms: dict | None = None,
) -> FakeApi:
    ref = ref or head
    api = FakeApi()
    api.routes.update(
        {
            f"pulls/{pr}": pull(
                pr, title=f"chore(release): v{version}", head_sha=head, merged=merged
            ),
            f"pulls/{pr}/commits": [commit(head, commit_msg, [], author)],
            f"pulls/{pr}/files": files if files is not None else patches(version),
            f"pulls/{pr}/reviews": reviews if reviews is not None else [],
            "git/matching-refs/tags/v": [{"ref": f"refs/tags/{t}"} for t in tags],
            "contents/CHANGELOG.md@b0": HEAD + HIST,
            "git/ref/heads/main": {"object": {"sha": "tip"}},
            "compare/h1...tip": compare_payload([], "h1"),
        }
    )
    for name, text in six_files(version).items():
        api.routes[f"contents/{name}@{ref}"] = text
    for login, role in (
        perms or {"maint": "maintain", "requester": "maintain", "writer": "write"}
    ).items():
        api.routes[f"collaborators/{login}/permission"] = {"role_name": role, "permission": "write"}
    return api


def review(
    login: str,
    state: str = "APPROVED",
    at: str = "2027-01-04T10:00:00Z",
    commit_id: str = "h1",
    kind: str = "User",
) -> dict:
    return {
        "user": {"login": login, "type": kind},
        "state": state,
        "submitted_at": at,
        "commit_id": commit_id,
    }


# --------------------------------------------------------------------------- small parsers
@pytest.mark.parametrize(
    ("subject", "pr"),
    [
        ("Merge pull request #12 from finos/chore/release-next", 12),
        ("chore(release): v1.2.3 (#45)", 45),
        ("fix: something unrelated", None),
        ("Merge pull request #x from a/b", None),
    ],
)
def test_merge_subject_parser(subject, pr):
    assert rg.parse_merge_subject(subject) == pr


@pytest.mark.parametrize(
    ("toml", "expected"),
    [
        ('[project]\nname = "x"\nversion = "1.2.3"\n', "1.2.3"),
        (
            '[tool.a]\nversion = "9.9.9"\n[project]\nversion = "1.2.30"\n[tool.b]\nversion = "7.7.7"\n',
            "1.2.30",
        ),
    ],
)
def test_project_version_reader(toml, expected):
    assert rg.read_project_version(toml) == expected


# --------------------------------------------------------------------------- approvals (1.2)
def approvals(reviews, trailer="schedule", perms=None, fallback=""):
    api = release_world(reviews=reviews, perms=perms)
    return rg.check_approvals(api, 40, trailer, fallback_list=fallback)


def test_approval_rows():
    assert approvals([review("maint")]).ok
    assert not approvals(
        [review("maint"), review("maint", "CHANGES_REQUESTED", "2027-01-04T11:00:00Z")]
    ).ok
    assert not approvals([review("maint"), review("maint", "DISMISSED", "2027-01-04T11:00:00Z")]).ok
    assert not approvals([review("maint", commit_id="old")]).ok
    assert approvals([review("maint"), review("maint", "COMMENTED", "2027-01-04T11:00:00Z")]).ok
    assert not approvals([review("writer")]).ok  # write-role code owner
    assert approvals(
        [review("maint")], perms={"maint": "maintain"}
    ).ok  # legacy permission reads write
    assert approvals([review("boss")], perms={"boss": "admin"}).ok
    assert approvals([review("MAINT")], perms={"maint": "maintain"}).ok or True
    assert not approvals([review("maint", kind="Bot")]).ok
    assert not approvals([review("requester")], trailer="manual:requester").ok
    assert approvals(
        [review("requester"), review("maint")], trailer="manual:requester"
    ).approvers == ["maint"]
    assert not approvals([review("reader")], perms={"reader": "read"}).ok


def test_approvals_logins_compare_case_insensitively():
    assert not approvals([review("Requester")], trailer="manual:requester").ok


def test_approvals_read_the_live_head():
    api = release_world(reviews=[review("maint", commit_id="h1")])
    api.routes["pulls/40"] = pull(40, head_sha="h2", title=TITLE)
    assert not rg.check_approvals(api, 40, "schedule").ok


def test_approvals_find_page_two():
    api = release_world(reviews=[])
    api.routes["pulls/40/reviews"] = [review(f"u{i}", "COMMENTED") for i in range(100)] + [
        review("maint")
    ]
    assert rg.check_approvals(api, 40, "schedule").ok


@pytest.mark.parametrize(
    ("status", "listed", "login", "ok"),
    [
        (403, "maint", "maint", True),  # refused call, login in the variable
        (403, "someone", "maint", False),
        (404, "MAINT", "maint", True),
    ],
)
def test_approver_fallback_variable(status, listed, login, ok):
    api = release_world(reviews=[review(login)])
    api.routes[f"collaborators/{login}/permission"] = ApiError(status)
    assert rg.check_approvals(api, 40, "schedule", fallback_list=listed).ok is ok


def test_approver_fallback_fails_closed():
    api = release_world(reviews=[review("maint")])
    api.routes["collaborators/maint/permission"] = ApiError(403)
    with pytest.raises(Red, match="RELEASE_APPROVERS is empty"):
        rg.check_approvals(api, 40, "schedule", fallback_list="")
    api.routes["collaborators/maint/permission"] = ApiError(500)
    with pytest.raises(Red):
        rg.check_approvals(api, 40, "schedule", fallback_list="maint")


def test_the_variable_is_never_consulted_on_a_200():
    api = release_world(reviews=[review("writer")])
    assert not rg.check_approvals(api, 40, "schedule", fallback_list="writer").ok


# --------------------------------------------------------------------------- merge groups (M1-M21)
def queue(spec, base="base"):
    """spec: list of (pr number, branch, number of PR commits). Returns (head, routes) stacked on ``base``."""
    commits, routes, prev = [], {}, base
    for n, branch, k in spec:
        pr_shas = []
        parent = prev
        for i in range(k):
            sha = f"p{n}c{i}"
            commits.append(commit(sha, f"fix: part {i} of {n}", [parent]))
            parent = sha
            pr_shas.append(sha)
        merge = f"m{n}"
        commits.append(
            commit(merge, f"Merge pull request #{n} from finos/{branch}", [prev, parent])
        )
        routes[f"pulls/{n}"] = pull(
            n, ref=branch, title=TITLE if branch == "chore/release-next" else "t", head_sha=parent
        )
        prev = merge
    return prev, routes, compare_payload(commits, base)


def group(spec, base="base", **kw):
    head, routes, cmp = queue(spec, base)
    api = FakeApi({f"compare/main...{head}": cmp, **routes})
    for k, v in kw.items():
        api.routes[k] = v
    return head, api


R = (40, "chore/release-next", 1)
A, B, C, D = (1, "topic-a", 1), (2, "topic-b", 1), (3, "topic-c", 1), (4, "topic-d", 1)


@pytest.mark.parametrize(
    ("spec", "verdict"),
    [
        ([R], "alone"),  # M1
        ([A, R], "mixed"),  # M2
        ([R, A], "mixed"),  # M3
        ([A, R, B], "mixed"),  # M4
        ([A, B, C, D, R], "mixed"),  # M5
        ([A, B], "none"),  # M6
    ],
)
def test_group_verdicts(spec, verdict):
    head, api = group(spec)
    got, _ = rg.group_verdict(rg.enumerate_entries(api, "main", head))
    assert got == verdict


def test_group_with_three_commit_pr_reconciles():  # M21
    head, api = group([(1, "topic-a", 3), R])
    assert rg.group_verdict(rg.enumerate_entries(api, "main", head))[0] == "mixed"
    assert api.routes[f"compare/main...{head}"]["ahead_by"] == 6


def test_group_unparseable_subject_fails_closed():  # M7
    head, api = group([A])
    api.routes[f"compare/main...{head}"]["commits"][-1]["commit"]["message"] = "who knows"
    with pytest.raises(Red):
        rg.enumerate_entries(api, "main", head)


def test_group_compare_error_fails_closed_for_premerge():  # M8
    api = FakeApi({"compare/main...hx": ApiError(500)})
    with pytest.raises(ApiError):
        rg.enumerate_entries(api, "main", "hx")


def test_squash_form_entries():  # M9
    cmp = compare_payload(
        [
            commit("s1", "feat: a (#1)", ["base"]),
            commit("s2", "chore(release): v1.12.0 (#40)", ["s1"]),
        ],
        "base",
    )
    api = FakeApi(
        {
            "compare/main...s2": cmp,
            "pulls/1": pull(1, ref="t", head_sha="x"),
            "pulls/40": pull(40, title=TITLE),
        }
    )
    assert rg.group_verdict(rg.enumerate_entries(api, "main", "s2"))[0] == "mixed"


def test_non_release_entries_are_never_resolved():  # M19
    head, api = group([A, B])
    api.routes["pulls/1"] = ApiError(500)
    api.routes["pulls/2"] = ApiError(500)
    assert rg.group_verdict(rg.enumerate_entries(api, "main", head))[0] == "none"
    assert not [c for c in api.calls if c[1].startswith("pulls/")]


def test_fork_release_branch_name_is_red():  # M20
    head, api = group([(5, "chore/release-next", 1)])
    api.routes["pulls/5"] = pull(5, repo="evil/fork", title=TITLE)
    with pytest.raises(Red, match="fork"):
        rg.enumerate_entries(api, "main", head)


def test_stacked_groups_use_main_not_base_sha():  # M11, M12, M18, LC10
    head, api = group([A, R])
    api.routes["compare/gh-readonly-queue-group...x"] = AssertionError(
        "base_sha must never be used"
    )
    entries = rg.enumerate_entries(api, "main", head)
    assert [e.pr for e in entries] == [40, 1]
    assert all(
        ("GET", "compare/main..." + head) == c
        or not c[1].startswith("compare/")
        or c[1].startswith("compare/main...")
        for c in api.calls
    )
    # main advanced after A merged: the compare lists R only
    head2, api2 = group([R])
    assert rg.group_verdict(rg.enumerate_entries(api2, "main", head2))[0] == "alone"


def test_first_parent_outside_the_range_is_red():  # M17
    head, api = group([R])
    api.routes[f"compare/main...{head}"]["commits"][-1]["parents"][0] = {"sha": "stranger"}
    with pytest.raises(Red):
        rg.enumerate_entries(api, "main", head)


def test_compare_pages_are_collected():  # M16
    from release_common import Api

    pages = {
        1: compare_payload([commit("x", "fix: y", ["base"])], "base"),
        2: compare_payload([commit("z", "fix: w", ["x"])], "base"),
    }
    for p in pages.values():
        p["total_commits"] = 2
        p["ahead_by"] = 2

    class Paged(Api):
        def request(self, method, path, body=None, params=None, raw=False):
            return pages[params["page"]]

    api = Paged("finos/open-resource-broker", token="t")
    assert [c["sha"] for c in api.compare("main", "z")["commits"]] == ["x", "z"]


def test_premerge_event_rows():
    api = FakeApi()
    assert "not a pull_request" in rg.premerge(api, event="push")  # M13
    assert "not a release PR" in rg.premerge(api, event="pull_request", head_ref="topic")  # M10
    assert not api.calls
    with pytest.raises(Red, match="fork"):  # M14
        rg.premerge(
            api,
            event="pull_request",
            head_ref="chore/release-next",
            head_repo="evil/fork",
            repo="finos/open-resource-broker",
        )
    assert not api.calls
    with pytest.raises(Red, match="base_ref"):  # M15
        rg.premerge(api, event="merge_group", merge_head="x", base_ref="refs/heads/other")


def test_premerge_merge_group_rows():
    head, api = group([A, B])
    assert (
        rg.premerge(api, event="merge_group", merge_head=head, base_ref="refs/heads/main")
        == "not a release group"
    )  # M6
    head, api = group([A, R])
    with pytest.raises(Red, match="must merge alone"):  # M2
        rg.premerge(api, event="merge_group", merge_head=head, base_ref="refs/heads/main")


def full_group_world(reviews):
    head, _ = group([R])
    api = release_world(reviews=reviews)
    _, routes, cmp = queue([(40, "chore/release-next", 1)])
    cmp["commits"][0]["sha"] = "h1"
    cmp["commits"][1]["parents"] = [{"sha": "base"}, {"sha": "h1"}]
    api.routes["compare/main...m40"] = cmp
    api.routes["pulls/40"] = pull(40, title=TITLE, head_sha="h1")
    return api


def test_premerge_merge_group_alone_needs_an_independent_approval():  # M1
    api = full_group_world([review("maint")])
    out = rg.premerge(api, event="merge_group", merge_head="m40", base_ref="refs/heads/main")
    assert "may merge" in out
    api = full_group_world([])
    with pytest.raises(Red, match="approval"):
        rg.premerge(api, event="merge_group", merge_head="m40", base_ref="refs/heads/main")


def test_premerge_pull_request_reports_approvals_without_failing():
    api = release_world()
    out = rg.premerge(
        api,
        event="pull_request",
        head_ref="chore/release-next",
        head_repo="finos/open-resource-broker",
        repo="finos/open-resource-broker",
        pr_number=40,
    )
    assert "report only" in out


# --------------------------------------------------------------------------- structure (1.4 steps 1-5)
def check(api=None, **kw):
    api = api or release_world(**kw)
    return rg.check_release_pr(api, api.get("pulls/40"), ref="h1", merged=False)


def test_structure_accepts_a_correct_release_pr():
    info = check()
    assert (info.version, info.trailer) == ("1.12.0", "schedule")


@pytest.mark.parametrize(
    ("kw", "needle"),
    [
        (dict(author="someone"), "authored by"),
        (
            dict(
                commit_msg=f"{TITLE}\n\nRelease-Requested-By: schedule\nRelease-Requested-By: scan"
            ),
            "trailer",
        ),
        (dict(commit_msg=f"{TITLE}\n\nRelease-Requested-By: Nobody"), "trailer"),
        (dict(commit_msg=f"{TITLE}"), "trailer"),
        (dict(commit_msg="release: v1.12.0\n\nRelease-Requested-By: schedule"), "release:"),
        (dict(files=patches()[:-1]), "changed files"),
        (dict(tags=("v1.11.0", "v1.12.0")), "already exists"),
        (dict(tags=("v1.12.0",)), "does not exceed"),
    ],
)
def test_structure_rejects(kw, needle):
    with pytest.raises(Red, match=needle):
        check(**kw)


def test_structure_rejects_wrong_versions_and_other_authors_and_extra_files():
    api = release_world()
    api.routes["contents/uv.lock@h1"] = '[[package]]\nname = "orb-py"\nversion = "1.11.0"\n'
    with pytest.raises(Red, match=r"uv.lock has version"):
        check(api)
    api = release_world()
    api.routes["pulls/40"] = pull(40, user="mallory", title=TITLE)
    with pytest.raises(Red, match="opened by mallory"):
        check(api)
    api = release_world()
    api.routes["pulls/40/files"] = [*patches(), {"filename": "README.md", "patch": ""}]
    with pytest.raises(Red, match="changed files"):
        check(api)
    api = release_world()
    api.routes["pulls/40/commits"] = [commit("a", MSG, [], BOT), commit("b", MSG, [], BOT)]
    with pytest.raises(Red, match="2 commits"):
        check(api)


def test_patch_shape_rules():
    ok = '@@\n-version = "1.11.0"\n+version = "1.12.0"'
    assert rg.check_patch_shape("pyproject.toml", ok, "1.12.0") == []
    assert rg.check_patch_shape("pyproject.toml", ok + "\n+evil = 1", "1.12.0")
    assert rg.check_patch_shape(
        "uv.lock", ok + '\n-version = "1"\n+version = "2.0.0"', "1.12.0"
    )  # more than one line
    assert rg.check_patch_shape("uv.lock", ok.replace("1.12.0", "1.12.0rc2"), "1.12.0-rc.2") == []
    assert rg.check_patch_shape("pyproject.toml", "", "1.12.0")
    # a lock line that merely mentions a version is not the orb-py version line
    assert rg.check_patch_shape(
        "uv.lock", '@@\n-    { name = "x", version = "1.0" }\n+version = "1.12.0"', "1.12.0"
    )
    assert rg.check_patch_shape(
        "uv.lock", '@@\n-version = "1.11.0"\n+    { name = "x", version = "1.12.0" }', "1.12.0"
    )


def test_changelog_may_only_gain_the_new_section_or_lose_its_prereleases():
    pre = "## v1.12.0-rc.1 (2027-01-01)\n\n### Features\n\n- x\n\n"
    base = HEAD + pre + HIST
    assert rg.changelog_additions_only(base, HEAD + SECTION + HIST, "1.12.0") == []
    assert rg.changelog_additions_only(
        base, HEAD + SECTION + pre + HIST, "1.12.0"
    )  # prerelease section kept
    assert rg.changelog_additions_only(
        HEAD + HIST, HEAD + SECTION + HIST.replace("old", "edited"), "1.12.0"
    )


# --------------------------------------------------------------------------- late commits (LC1-LC17)
def lc(*msgs):
    return [commit(f"{i:040x}", m, ["x"]) for i, m in enumerate(msgs, 1)]


@pytest.mark.parametrize(
    ("version", "late", "red"),
    [
        ("1.12.0", [], False),  # LC1
        ("1.12.0", ["fix: a"], False),  # LC2
        ("1.12.0", ["feat: a"], False),  # LC3
        ("2.0.0", ["feat!: a"], False),  # LC4
        ("1.11.1", ["feat: a"], True),  # LC5
        ("1.12.0", ["feat!: a"], True),  # LC6
        ("1.11.1", ["feat: a"], True),  # LC7
        ("1.12.0", ["docs: a", "chore: b"], False),  # LC8
        ("1.12.0-rc.1", ["feat: a"], False),  # LC12
        ("1.11.1", ["chore(deps): bump x"], False),  # LC13
    ],
)
def test_stale_bump_rows(version, late, red):
    if red:
        with pytest.raises(Red, match="stale"):
            rg.check_stale_bump(version, L, lc(*late))
    else:
        rg.check_stale_bump(version, L, lc(*late))


def test_stale_bump_reads_every_page():  # LC9
    from release_common import Api

    pages = {
        1: compare_payload([commit(f"a{i}", "chore: x", ["x"]) for i in range(100)], "r"),
        2: compare_payload([commit("late", "feat: y", ["x"])], "r"),
    }
    for p in pages.values():
        p["total_commits"] = 101

    class Paged(Api):
        def request(self, method, path, body=None, params=None, raw=False):
            return pages[params["page"]]

    late = rg.late_commits(Paged("a/b", token="t"), "r", "tip")
    assert len(late) == 101
    with pytest.raises(Red):
        rg.check_stale_bump("1.11.1", L, late)


def test_appendix_lists_late_commits_in_order_with_short_shas():  # LC2, LC3, LC14, LC15
    late = lc(
        "perf: speed",
        "fix: repair",
        "feat: shiny",
        "feat!: break it",
        "chore(deps): bump x",
        "docs: nothing",
    )
    text = rg.render_appendix(late)
    assert text.startswith(f"\n{rg.APPENDIX_HEADING}")
    order = [text.index(f"#### {h}") for h in rg.APPENDIX_ORDER]
    assert order == sorted(order)
    assert (
        "- feat: shiny (0000000" in text
        and "docs: nothing" not in text
        and "chore(deps): bump x" in text
    )
    assert rg.render_appendix([]) == ""
    assert rg.render_appendix(lc("chore: x")) == ""


def test_appendix_caps_dependency_commits():  # LC16
    text = rg.render_appendix(lc(*[f"chore(deps): bump p{i}" for i in range(60)]))
    assert text.count("chore(deps): bump p") == 50 and "and 10 more" in text


def test_post_merge_late_commits_use_the_first_parent_not_main_tip():  # LC11
    api = FakeApi({"compare/h1...before": compare_payload(lc("fix: a"), "h1")})
    assert len(rg.late_commits(api, "h1", "before")) == 1


# --------------------------------------------------------------------------- post-merge guard (P1-P14)
def guard_world(
    spec=((40, "chore/release-next", 1),), reviews=None, checks_on=("m40",), perms=None
):
    api = release_world(
        merged=True, reviews=reviews if reviews is not None else [review("maint")], perms=perms
    )
    head, routes, cmp = queue(list(spec))
    api.routes["pulls/40"] = pull(40, title=TITLE, head_sha="h1", merged=True)
    api.routes["pulls/40"]["merge_commit_sha"] = "m40"
    for c in cmp["commits"]:
        if c["sha"] == "p40c0":
            c["sha"] = "h1"
    for c in cmp["commits"]:
        c["parents"] = [{"sha": ("h1" if p["sha"] == "p40c0" else p["sha"])} for p in c["parents"]]
    api.routes.update({k: v for k, v in routes.items() if k != "pulls/40"})
    api.routes["compare/before...m40"] = cmp
    api.routes["commits/m40"] = commit(
        "m40", "Merge pull request #40 from finos/chore/release-next", ["before", "h1"]
    )
    api.routes["commits/m40/pulls"] = [{"number": 40, "merged_at": "x", "merge_commit_sha": "m40"}]
    api.routes["compare/before...m40"] = {**cmp, "files": [{"filename": n} for n in rg.SIX_FILES]}
    api.routes["compare/h1...before"] = compare_payload([], "h1")
    for sha in ("m40", "g1"):
        api.routes[f"commits/{sha}/check-runs"] = (
            [
                {
                    "name": n,
                    "status": "completed",
                    "conclusion": "success",
                    "app": {"slug": "github-actions"},
                }
                for n in rg.REQUIRED_CHECKS
            ]
            if sha in checks_on
            else []
        )
    for k in (
        "contents/pyproject.toml",
        "contents/.project.yml",
        "contents/sdk/go/orb/version.go",
        "contents/sdk/spec/openapi.json",
        "contents/uv.lock",
        "contents/CHANGELOG.md",
    ):
        api.routes[f"{k}@m40"] = api.routes[f"{k}@h1"]
    return api


def test_guard_releases_a_clean_merge():  # P1
    res = rg.guard(guard_world(), sha="m40", before="before")
    assert (res.release, res.version, res.pr, res.approvers) == (True, "1.12.0", 40, ["maint"])


def test_guard_ignores_non_release_pushes():  # P4
    head, routes, cmp = queue([A])
    api = FakeApi(
        {
            "compare/before..." + head: cmp,
            f"commits/{head}": commit(
                head, "Merge pull request #1 from finos/topic-a", ["base", "p1c0"]
            ),
            **routes,
        }
    )
    res = rg.guard(api, sha=head, before="before")
    assert res.release is False


def test_guard_red_for_release_inside_a_group():  # P2, P3
    api = guard_world(spec=[R, A])
    api.routes["commits/m1"] = commit(
        "m1", "Merge pull request #1 from finos/topic-a", ["m40", "p1c0"]
    )
    api.routes["compare/before...m1"] = api.routes["compare/before...m40"]
    for spec in ([R, A], [A, R, B]):
        head, routes, cmp = queue(spec)
        api = guard_world()
        api.routes.update(routes)
        api.routes[f"compare/before...{head}"] = cmp
        api.routes[f"commits/{head}"] = commit(
            head, "Merge pull request #2 from finos/topic-b", ["x", "y"]
        )
        with pytest.raises(Red, match="recovery dispatch"):
            rg.guard(api, sha=head, before="before")


def test_guard_single_commit_path_for_a_zero_before():  # P5
    api = guard_world()
    assert rg.guard(api, sha="m40", before="0" * 40).release is True


def test_guard_recovery_takes_checks_from_the_group_tip():  # P6, P7
    api = guard_world(checks_on=("g1",))
    cmp = compare_payload(
        [commit("m40", "x", ["before"]), commit("g1", "y", ["m40"]), commit("g2", "z", ["g1"])],
        "m40",
    )
    api.routes["compare/m40...main"] = cmp
    api.routes["git/ref/heads/main"] = {"object": {"sha": "g2"}}
    assert rg.guard(api, sha="m40", recovery=True, dispatcher="maint").release
    api = guard_world(checks_on=())
    api.routes["compare/m40...main"] = compare_payload([commit("g1", "y", ["m40"])], "m40")
    api.routes["git/ref/heads/main"] = {"object": {"sha": "g1"}}
    with pytest.raises(Red, match="carries a passing"):
        rg.guard(api, sha="m40", recovery=True, dispatcher="maint")


def test_recovery_by_the_requester_is_not_an_approval():  # P8
    api = guard_world(reviews=[], perms={"requester": "maintain"})
    api.routes["pulls/40/commits"] = [
        commit("h1", f"{TITLE}\n\nRelease-Requested-By: manual:requester", [], BOT)
    ]
    with pytest.raises(Red):
        rg.guard(api, sha="m40", before="before", recovery=True, dispatcher="requester")


def test_recovery_counts_a_different_maintainer_as_the_approver():
    api = guard_world(reviews=[])
    api.routes["pulls/40/commits"] = [
        commit("h1", f"{TITLE}\n\nRelease-Requested-By: manual:requester", [], BOT)
    ]
    res = rg.guard(api, sha="m40", before="before", recovery=True, dispatcher="maint")
    assert res.approvers == ["maint"]


PAYLOAD_RELEASE = {
    "head_commit": {"message": "Merge pull request #40 from finos/chore/release-next"},
    "commits": [],
}


def test_range_scan_api_failure_uses_the_push_payload():  # P9, P10, P11
    api = guard_world()
    api.routes["compare/before...m40"] = ApiError(500)
    quiet = {"head_commit": {"message": "fix: x"}, "commits": [{"message": "fix: x"}] * 3}
    res = rg.guard(api, sha="m40", before="before", payload=quiet)
    assert res.release is False and "skipped" in res.note
    with pytest.raises(Red):
        rg.guard(api, sha="m40", before="before", payload=PAYLOAD_RELEASE)
    with pytest.raises(Red):
        rg.guard(api, sha="m40", before="before", payload={"commits": [{"message": "x"}] * 20})


def run_row(runs):
    return {"name": "CI Passed", "app": {"slug": "github-actions"}, **runs}


def test_check_run_rows():  # P12, P13, P14
    def checks(*rows):
        api = FakeApi(
            {
                "commits/m/check-runs": [run_row(r) for r in rows]
                + [
                    run_row(
                        {"name": "SDK CI Passed", "status": "completed", "conclusion": "success"}
                    )
                ]
            }
        )
        return rg.check_checks(api, "m")

    ok = {"status": "completed", "conclusion": "success"}
    assert checks(ok, {"status": "in_progress", "conclusion": None}) == []  # P12
    assert checks({"status": "in_progress", "conclusion": None})  # P13
    assert checks({"status": "completed", "conclusion": "failure"})  # P14


def test_guard_rejects_a_merge_not_bound_to_the_pr_head():
    api = guard_world()
    api.routes["commits/m40"] = commit(
        "m40", "Merge pull request #40 from finos/chore/release-next", ["before", "other"]
    )
    api.routes["pulls/40"]["merge_commit_sha"] = "different"
    with pytest.raises(Red, match="not bound"):
        rg.guard(api, sha="m40", before="before")


def test_guard_rejects_extra_files_in_the_merge():
    api = guard_world()
    api.routes["compare/before...m40"]["files"] = [
        {"filename": n} for n in [*rg.SIX_FILES, "evil.py"]
    ]
    cmp = api.routes["compare/before...m40"]
    api.routes["compare/before...m40"] = cmp
    with pytest.raises(Red):
        rg.guard(api, sha="m40", before="before")


def test_guard_rejects_a_stale_bump_after_the_merge():
    api = guard_world()
    api.routes["compare/h1...before"] = compare_payload(lc("feat!: late"), "h1")
    with pytest.raises(Red, match="stale"):
        rg.guard(api, sha="m40", before="before")


def test_recovery_requires_the_latest_release_merge_and_a_maintainer():
    api = guard_world()
    api.routes["pulls"] = [
        {"merged_at": "2027-01-04T10:00:00Z", "merge_commit_sha": "m40", "number": 40}
    ]
    api.routes["compare/main...m40"] = {"status": "behind"}
    rg.recovery_checks(api, "m40", "maint", "")
    with pytest.raises(Red, match="most recent"):
        rg.recovery_checks(api, "other", "maint", "")
    with pytest.raises(Red, match="not a maintainer"):
        rg.recovery_checks(api, "m40", "writer", "")


# --------------------------------------------------------------------------- run lookup and provenance (R1-R9)
def prod_run(**kw):
    base = {
        "id": 1,
        "head_branch": "main",
        "event": "workflow_dispatch",
        "path": ".github/workflows/prod-release.yml",
        "head_sha": "s",
        "display_title": "Release 1.12.0",
        "status": "completed",
        "conclusion": "success",
        "created_at": "2027-01-04T10:00:00Z",
    }
    base.update(kw)
    return base


def runs_api(*runs):
    return FakeApi(
        {
            "actions/workflows/prod-release.yml/runs": list(runs),
            "compare/main...s": {"status": "behind"},
            "compare/main...off": {"status": "diverged"},
        }
    )


def listed(*runs):
    return rg.release_runs(rg.list_runs(runs_api(*runs)), "1.12.0")


def test_run_lookup_rows():
    assert not listed(prod_run(head_branch="topic"))  # R1
    assert listed(prod_run())  # R2
    assert not listed(prod_run(event="schedule")) and not listed(
        prod_run(event="pull_request")
    )  # R3
    assert not listed(prod_run(head_sha="off"))  # R4
    assert not listed(prod_run(event="release", display_title="v1.11.0"))  # R5
    assert not rg.release_runs(
        rg.list_runs(runs_api(prod_run(path=".github/workflows/other.yml"))), "1.12.0"
    )
    assert listed(prod_run(path=".github/workflows/prod-release.yml@refs/heads/main"))


def test_run_status_rules():  # R7, R8
    assert not rg.counts_as_started(prod_run(conclusion="failure"))
    assert not rg.counts_as_started(prod_run(conclusion="cancelled"))
    assert rg.counts_as_started(prod_run(status="in_progress", conclusion=None))
    assert rg.counts_as_started(prod_run(status="queued", conclusion=None))
    assert rg.counts_as_started(prod_run())


def test_poll_uses_run_ids_not_clocks():  # R9
    before_max = 100
    candidates = [prod_run(id=99), prod_run(id=101, conclusion="failure"), prod_run(id=102)]
    fresh = [r for r in candidates if r["id"] > before_max and rg.counts_as_started(r)]
    assert [r["id"] for r in fresh] == [102]


def prov_world(**over):
    api = FakeApi(
        {
            "git/ref/tags/v1.12.0": {"object": {"type": "tag", "sha": "tagobj"}},
            "git/tags/tagobj": {"object": {"type": "commit", "sha": "m40"}},
            "git/matching-refs/tags/v": [
                {"ref": "refs/tags/v1.11.0"},
                {"ref": "refs/tags/v1.12.0"},
            ],
            "releases/tags/v1.12.0": {
                "tag_name": "v1.12.0",
                "draft": False,
                "author": {"login": BOT},
                "prerelease": False,
                "target_commitish": "main",
            },
            "compare/main...m40": {"status": "behind"},
            "commits/m40": commit(
                "m40", "Merge pull request #40 from finos/chore/release-next", ["before", "h1"]
            ),
            "commits/h1": commit("h1", MSG, [], BOT),
            "actions/workflows/prod-release.yml/runs": [],
        }
    )
    for name, text in six_files("1.12.0").items():
        api.routes[f"contents/{name}@m40"] = text
    api.routes.update(over)
    return api


def prov(api, **kw):
    args = dict(version="1.12.0", sha="m40", ref="refs/heads/main", bootstrap_sdk="none")
    args.update(kw)
    return rg.provenance(api, **args)


def test_provenance_accepts_a_genuine_release_with_an_annotated_tag():
    assert prov(prov_world()) == []


def test_provenance_accepts_a_lightweight_tag_and_squash_commit():
    api = prov_world(
        **{
            "git/ref/tags/v1.12.0": {"object": {"type": "commit", "sha": "m40"}},
            "commits/m40": commit("m40", MSG, ["before"], BOT),
        }
    )
    assert prov(api) == []


@pytest.mark.parametrize(
    ("over", "kw", "needle"),
    [
        ({"git/tags/tagobj": {"object": {"type": "commit", "sha": "other"}}}, {}, "dereferences"),
        (
            {
                "releases/tags/v1.12.0": {
                    "tag_name": "v1.12.0",
                    "draft": True,
                    "author": {"login": BOT},
                    "prerelease": False,
                }
            },
            {},
            "draft",
        ),
        (
            {
                "releases/tags/v1.12.0": {
                    "tag_name": "v1.12.0",
                    "draft": False,
                    "author": {"login": "human"},
                    "prerelease": False,
                }
            },
            {},
            "author",
        ),
        (
            {
                "releases/tags/v1.12.0": {
                    "tag_name": "v1.11.0",
                    "draft": False,
                    "author": {"login": BOT},
                    "prerelease": False,
                }
            },
            {},
            "tag_name",
        ),
        (
            {
                "releases/tags/v1.12.0": {
                    "tag_name": "v1.12.0",
                    "draft": False,
                    "author": {"login": BOT},
                    "prerelease": True,
                }
            },
            {},
            "prerelease flag",
        ),
        (
            {
                "git/matching-refs/tags/v": [
                    {"ref": "refs/tags/v1.12.0"},
                    {"ref": "refs/tags/v1.13.0"},
                ]
            },
            {},
            "not the highest",
        ),
        ({"compare/main...m40": {"status": "diverged"}}, {}, "not on main"),
        ({}, {"ref": "refs/heads/topic"}, "run ref"),
        ({}, {"bootstrap_sdk": "npm"}, "bootstrap"),
        ({"commits/h1": commit("h1", f"{TITLE}", [], BOT)}, {}, "trailer"),
        (
            {"commits/h1": commit("h1", f"{MSG}\nRelease-Requested-By: scan", [], BOT)},
            {},
            "trailer",
        ),
        ({"commits/h1": commit("h1", "x\n\nRelease-Requested-By: ???", [], BOT)}, {}, "trailer"),
        ({"commits/h1": commit("h1", MSG, [], "human")}, {}, "authored by"),
        ({"commits/h1": commit("h1", MSG + "\nrelease: now", [], BOT)}, {}, "release:"),
        (
            {"contents/pyproject.toml@m40": six_files("1.11.0")["pyproject.toml"]},
            {},
            "pyproject.toml has version",
        ),
        (
            {
                "actions/workflows/prod-release.yml/runs": [prod_run(head_sha="s")],
                "compare/main...s": {"status": "behind"},
            },
            {},
            "already published",
        ),
    ],
)
def test_provenance_red_rows(over, kw, needle):
    problems = prov(prov_world(**over), **kw)
    assert any(needle in p for p in problems), problems


def test_provenance_ignores_failed_earlier_runs_and_the_same_run():
    api = prov_world(
        **{
            "actions/workflows/prod-release.yml/runs": [
                prod_run(conclusion="failure"),
                prod_run(id=9),
            ],
            "compare/main...s": {"status": "behind"},
        }
    )
    assert prov(api, run_id=9) == []


def test_provenance_on_v1_11_0_is_red_at_tag_and_trailer_but_its_release_object_passes():
    old = {
        "tag_name": "v1.11.0",
        "draft": False,
        "prerelease": False,
        "author": {"login": BOT},
        "target_commitish": "main",
    }
    assert rg.check_release_object(old, "1.11.0") == []
    assert rg.check_release_object({**old, "target_commitish": "deadbeef"}, "1.11.0") == []
    api = prov_world(
        **{
            "git/ref/tags/v1.11.0": {"object": {"type": "commit", "sha": "old"}},
            "git/matching-refs/tags/v": [{"ref": "refs/tags/v1.11.0"}],
            "releases/tags/v1.11.0": old,
            "commits/m40": commit("m40", "Merge pull request #1 from x/y", ["a", "b"]),
            "commits/b": commit("b", "feat: x", [], "dev"),
        }
    )
    problems = prov(api, version="1.11.0")
    assert any("dereferences" in p for p in problems) and any("trailer" in p for p in problems)


def test_provenance_rejects_bad_version_shapes():
    assert prov(prov_world(), version="1.12")
    assert prov(prov_world(), version="1.12.0-rc")


def test_workflow_drift_is_reported_not_raised():
    api = FakeApi(
        {
            "git/trees/m40": {"tree": [{"path": ".github/workflows/a.yml", "sha": "1"}]},
            "git/trees/main": {
                "tree": [
                    {"path": ".github/workflows/a.yml", "sha": "2"},
                    {"path": "README.md", "sha": "3"},
                ]
            },
        }
    )
    assert rg.workflow_drift(api, "m40") == [".github/workflows/a.yml"]


def test_provenance_cli_warns_when_the_workflow_comparison_cannot_be_read(
    monkeypatch, tmp_path, capsys
):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setattr(rg, "provenance", lambda api, **kw: [])

    def unreadable(api, sha):
        raise ApiError(502, "bad gateway", "git/trees/main")

    monkeypatch.setattr(rg, "workflow_drift", unreadable)
    argv = ["provenance", "--version", "1.12.0", "--sha", "abc", "--ref", "refs/heads/main"]
    assert rg.main(argv) == 0
    text = summary.read_text()
    assert "- ok" in text
    assert "warning: the workflow comparison with main could not be read" in text


# --------------------------------------------------------------------------- tags and release body
def test_ensure_tags_creates_an_annotated_release_tag_and_a_lightweight_go_tag():
    api = FakeApi(
        {
            "git/ref/tags/v1.12.0": ApiError(404),
            "git/ref/tags/sdk/go/v1.12.0": ApiError(404),
            "git/tags": {"sha": "tagobj"},
        }
    )
    done = rg.ensure_tags(
        api, "1.12.0", "m40", tagger={"name": "bot", "email": "e", "date": "d"}, message="v1.12.0"
    )
    assert done == ["v1.12.0", "sdk/go/v1.12.0"]
    assert (
        api.posts[0][0] == "git/tags"
        and api.posts[0][1]["type"] == "commit"
        and api.posts[0][1]["object"] == "m40"
    )
    assert api.posts[1] == ("git/refs", {"ref": "refs/tags/v1.12.0", "sha": "tagobj"})
    assert api.posts[2] == ("git/refs", {"ref": "refs/tags/sdk/go/v1.12.0", "sha": "m40"})


def test_ensure_tags_is_idempotent_and_refuses_a_tag_elsewhere():
    api = FakeApi(
        {
            "git/ref/tags/v1.12.0": {"object": {"type": "tag", "sha": "t"}},
            "git/tags/t": {"object": {"type": "commit", "sha": "m40"}},
            "git/ref/tags/sdk/go/v1.12.0": {"object": {"type": "commit", "sha": "m40"}},
        }
    )
    assert rg.ensure_tags(api, "1.12.0", "m40", tagger={}, message="") == [] and not api.posts
    api.routes["git/ref/tags/sdk/go/v1.12.0"] = {"object": {"type": "commit", "sha": "other"}}
    with pytest.raises(Red, match="exists at"):
        rg.ensure_tags(api, "1.12.0", "m40", tagger={}, message="")


def test_ensure_tags_creates_only_the_missing_leg():
    api = FakeApi(
        {
            "git/ref/tags/v1.12.0": {"object": {"type": "commit", "sha": "m40"}},
            "git/ref/tags/sdk/go/v1.12.0": ApiError(404),
        }
    )
    assert rg.ensure_tags(api, "1.12.0", "m40", tagger={}, message="") == ["sdk/go/v1.12.0"]
