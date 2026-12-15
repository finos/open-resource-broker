import pytest
import verify_release as v  # type: ignore[import]


def test_expand_expect_group_and_negative():
    assert v.expand_expect("2,3a") == {"2a", "2b", "2c", "3a"}
    assert v.expand_expect("negative") == set(v.NEGATIVE_IDS)
    assert "13" not in v.NEGATIVE_IDS and "14" not in v.NEGATIVE_IDS


def test_expand_expect_unknown_id_is_an_input_error():
    with pytest.raises(v.Red):
        v.expand_expect("99")


def test_judge_exact_match_with_expectation():
    results = [v.Result("2b", v.FAIL, "x"), v.Result("3a", v.PASS)]
    assert v.judge(results, {"2b"}) == []
    assert v.judge(results, {"2b", "3a"}) == ["3a passed but was expected to fail"]
    assert v.judge(results, set()) == ["2b FAILED: x"]


def test_judge_not_configured_counts_as_good_and_skipped_never_is():
    assert v.judge([v.Result("7", v.NOT_CONFIGURED)], set()) == []
    assert v.judge([v.Result("2c", v.NOT_APPLICABLE)], set()) == []
    assert v.judge([v.Result("7", v.SKIPPED, "why")], set()) == ["7 was SKIPPED: why"]
    assert v.judge([v.Result("7", v.SKIPPED, "why")], {"7"}) == ["7 was SKIPPED: why"]


@pytest.mark.parametrize(
    ("name", "pre", "ok"),
    [
        ("sdk-bootstrap", False, True),
        ("Bootstrap approval", False, True),
        ("Publish Documentation", False, False),
        ("Publish Documentation", True, True),
        ("prod-docs-publish", True, True),
        ("PyPI publish", True, False),
        ("PyPI publish", False, False),
    ],
)
def test_skip_allowed(name, pre, ok):
    assert v.skip_allowed(name, pre) is ok


def test_job_problems():
    jobs = [
        {"name": "build", "conclusion": "success"},
        {"name": "sdk-bootstrap", "conclusion": "skipped"},
        {"name": "PyPI publish", "conclusion": "skipped"},
        {"name": "scan", "conclusion": "failure"},
    ]
    assert v.job_problems(jobs, False) == ["PyPI publish (skipped)", "scan (failure)"]


def test_summary_table_skips():
    table = "| job | result |\n| --- | --- |\n| a | success |\n| sdk-bootstrap | skipped |\n| b | skipped |"
    assert v.check_summary_table(table, {"sdk-bootstrap"}) == ["b"]


def test_required_assets_has_sbom_trio_and_checksums():
    names = v.required_assets("1.2.3")
    for sbom in ("python-sbom.json", "python-sbom-cyclonedx.json", "python-sbom-spdx.json"):
        assert sbom in names
    assert "orb-sdk-kotlin-1.2.3.jar.sha256" in names
    assert len(names) == len(set(names))


def test_image_revision_label():
    sha = "a" * 40
    assert v.image_revision_ok("aaaaaaa", sha)
    assert not v.image_revision_ok("aaaaaa", sha)
    assert not v.image_revision_ok("bbbbbbb", sha)


CLEAN = "No pre-release dev versions found before 2026-01-01. Nothing to do."


def test_cleanup_log_nothing_to_do_passes():
    assert v.cleanup_log_problems(CLEAN, "1.2.3") == []


def test_cleanup_log_needs_both_lists():
    assert v.cleanup_log_problems("Kept (recent pre-release dev)\n x", "1.2.3")


def test_cleanup_log_protected_tag_in_kept_list_fails():
    log = (
        "Kept (recent pre-release dev)\n  latest\nWill delete (older pre-release dev)\n  1.0.0.dev1"
    )
    assert "protected" in v.cleanup_log_problems(log, "1.2.3")[0]


def test_cleanup_log_clean_lists_pass():
    log = "Kept (recent pre-release dev)\n  1.2.4.dev1\nWill delete (older pre-release dev)\n  1.0.0.dev1"
    assert v.cleanup_log_problems(log, "1.2.3") == []
