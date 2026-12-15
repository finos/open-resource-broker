import release_decision as d  # type: ignore[import]
import release_watch as w  # type: ignore[import]


def _ruleset(**over):
    base = {
        "target": "branch",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": ["refs/heads/x"], "exclude": []}},
        "rules": [{"type": "creation"}, {"type": "update"}],
        "bypass_actors": [{"actor_id": 7, "actor_type": "Integration", "bypass_mode": "always"}],
    }
    base.update(over)
    return base


KW = dict(target="branch", include=["refs/heads/x"], rules={"creation", "update"})


def test_ruleset_exact_match_passes():
    assert d.check_ruleset(_ruleset(), require_bypass=7, **KW) == []


def test_ruleset_drift_is_reported():
    assert d.check_ruleset(_ruleset(enforcement="disabled"), **KW)
    assert d.check_ruleset(_ruleset(rules=[{"type": "creation"}]), **KW)
    excl = {"ref_name": {"include": ["refs/heads/x"], "exclude": ["refs/heads/y"]}}
    assert d.check_ruleset(_ruleset(conditions=excl), **KW)


def test_bypass_must_be_the_app_only():
    assert d.check_bypass(_ruleset(), 7) == []
    assert d.check_bypass(_ruleset(), 8)
    assert d.check_bypass(_ruleset(bypass_actors=[]), 7)
    assert d.check_bypass({"rules": []}, 7) == ["bypass not visible: use an admin credential"]


def test_required_contexts():
    rule = {
        "type": "required_status_checks",
        "parameters": {"required_status_checks": [{"context": c} for c in d.REQUIRED_CONTEXTS]},
    }
    assert d.check_required_contexts({"rules": [rule]}) == []
    short = {"parameters": {"required_status_checks": [{"context": "CI Passed"}]}}
    problems = d.check_required_contexts({"rules": [{"type": "required_status_checks", **short}]})
    assert any("Ruff (Code Quality)" in p for p in problems)


def test_environment_policies_main_only():
    assert d.check_environment_policies("pypi", {"branch_policies": [{"name": "main"}]}) == []
    assert d.check_environment_policies("pypi", {"branch_policies": []})
    both = {"branch_policies": [{"name": "main"}, {"name": "v*", "type": "tag"}]}
    assert d.check_environment_policies("pypi", both)


def test_sdk_bootstrap_needs_reviewers_and_no_self_review():
    ok = {
        "protection_rules": [
            {"type": "required_reviewers", "reviewers": [1], "prevent_self_review": True}
        ]
    }
    assert d.check_sdk_bootstrap(ok) == []
    assert d.check_sdk_bootstrap({"protection_rules": []})
    ok["protection_rules"][0]["prevent_self_review"] = False
    assert d.check_sdk_bootstrap(ok)


def test_app_permissions_exact():
    good = {"permissions": {"contents": "write", "metadata": "read", "pull_requests": "write"}}
    assert d.check_app_permissions(good) == []
    current = {"permissions": {"contents": "write", "metadata": "read"}}
    assert any("pull_requests" in p for p in d.check_app_permissions(current))
    extra = {"permissions": {**good["permissions"], "administration": "write"}}
    assert any("extra permission administration" in p for p in d.check_app_permissions(extra))


def test_pages_drift_alerts_only_on_a_repeat():
    assert w.check_pages_drift("differs", False) == []
    assert w.check_pages_drift("", True) == []
    assert len(w.check_pages_drift("differs", True)) == 1


def test_credentialed_environment_is_a_main_only_publish_environment():
    assert "orb-cicd" in d.PUBLISH_ENVIRONMENTS


def test_settings_drift_reports_the_credentialed_environment_on_a_branch_policy_gap():
    import release_state as s  # type: ignore[import]
    from release_common import ApiError  # type: ignore[import]

    class FakeApi:
        def get(self, path):
            if path.endswith("/deployment-branch-policies"):
                env = path.split("/")[1]
                names = ["main", "dev"] if env == "orb-cicd" else ["main"]
                return {"branch_policies": [{"name": n} for n in names]}
            if path == "rulesets":
                return []
            raise ApiError(404, "", path)

    texts = [f.text for f in s.check_settings_drift(FakeApi())]  # type: ignore[arg-type]
    assert any("environment orb-cicd policies" in t for t in texts)
    assert not any("environment pypi policies" in t for t in texts)
