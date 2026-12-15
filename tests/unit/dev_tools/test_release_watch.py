import datetime as dt

import release_watch as w  # type: ignore[import]

from .release_testkit import FakeApi


def test_dev_versions():
    assert w.is_dev_version("1.2.4-dev.3")
    assert not w.is_dev_version("1.2.3")
    assert not w.is_dev_version("1.2.3-rc.1")


def test_finding_key_is_weekly_or_per_subject():
    day = dt.date(2027, 1, 6)
    assert w.Finding("k", "s", "t").key(day) == "k:s"
    assert w.Finding("k", "s", "t", week=True).key(day) == "k:2027-W01"


def _issues(comments):
    return {
        "issues": [{"number": 5, "title": w.ISSUE_TITLE}],
        "issues/5/comments": comments,
    }


def test_post_findings_comments_once_per_marker():
    day = dt.date(2027, 1, 6)
    finding = w.Finding("failed-run", "wf:1", "a run failed")
    api = FakeApi(_issues([]))
    w.post_findings(api, [finding], day, dry_run=False)
    assert len(api.posts) == 1
    marker = f"<!-- release-watch:{finding.key(day)} -->"
    assert marker in api.posts[0][1]["body"]

    again = FakeApi(_issues([{"body": marker}]))
    w.post_findings(again, [finding], day, dry_run=False)
    assert again.posts == []


def test_post_findings_dry_run_writes_nothing():
    api = FakeApi({})
    lines = w.post_findings(api, [w.Finding("k", "s", "text")], dt.date(2027, 1, 6), dry_run=True)
    assert lines == ["- [k] text"]
    assert api.posts == [] and api.calls == []


def test_link_comment_once_per_pr():
    api = FakeApi({"issues/7/comments": []})
    assert w.link_comment(api, 7, "https://x/pull/3", "open", 3) is True
    assert "opened" in api.posts[0][1]["body"]
    again = FakeApi({"issues/7/comments": [{"body": "<!-- release-link:3 -->"}]})
    assert w.link_comment(again, 7, "https://x/pull/3", "refresh", 3) is False
    assert again.posts == []
