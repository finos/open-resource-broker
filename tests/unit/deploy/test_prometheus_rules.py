"""The Prometheus rules, dashboards and runbooks shipped for ORB's service level objectives."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[3]
OBSERVABILITY = ROOT / "deploy" / "observability"
RULES = OBSERVABILITY / "prometheus-rules.yaml"
RULE_TESTS = OBSERVABILITY / "prometheus-rules.test.yaml"
CHART_RULES = ROOT / "deploy" / "helm" / "orb" / "files" / "prometheus-rules.yaml"
DASHBOARDS = OBSERVABILITY / "dashboards"
RUNBOOK_URL_PREFIX = (
    "https://github.com/finos/open-resource-broker/blob/main/docs/root/operational/runbooks/"
)


@pytest.fixture(scope="module")
def groups() -> dict[str, list[dict]]:
    doc = yaml.safe_load(RULES.read_text(encoding="utf-8"))
    return {g["name"]: g["rules"] for g in doc["groups"]}


@pytest.fixture(scope="module")
def alerts(groups) -> dict[str, dict]:
    return {r["alert"]: r for rules in groups.values() for r in rules if "alert" in r}


def test_chart_copy_matches_the_source():
    assert CHART_RULES.read_text(encoding="utf-8") == RULES.read_text(encoding="utf-8")


def test_every_alert_has_an_existing_runbook(alerts):
    assert alerts
    for name, rule in alerts.items():
        url = rule["annotations"]["runbook_url"]
        assert url == f"{RUNBOOK_URL_PREFIX}{name}.md"
        assert (ROOT / "docs/root/operational/runbooks" / f"{name}.md").is_file()


@pytest.mark.parametrize(
    ("alert", "windows", "burn"),
    [
        ("OrbRequestFailureBurnRateFast", ("5m", "1h"), "14.4"),
        ("OrbRequestFailureBurnRateSlow", ("30m", "6h"), "6"),
        ("OrbApiErrorBurnRateFast", ("5m", "1h"), "14.4"),
        ("OrbApiErrorBurnRateSlow", ("30m", "6h"), "6"),
    ],
)
def test_burn_rate_alerts_use_two_windows(alerts, alert, windows, burn):
    expr = alerts[alert]["expr"]
    for window in windows:
        assert f":rate{window} >" in expr
    assert f"({burn} * " in expr
    assert "\nand\n" in expr


def test_alerts_use_the_recording_rules_that_exist(groups, alerts):
    recorded = {r["record"] for r in groups["orb-slo-recording"]}
    for name in (
        "OrbRequestFailureBurnRateFast",
        "OrbRequestFailureBurnRateSlow",
        "OrbApiErrorBurnRateFast",
        "OrbApiErrorBurnRateSlow",
    ):
        used = {tok for tok in alerts[name]["expr"].split() if tok.startswith("orb:")}
        assert used
        assert used <= recorded


def test_latency_alert_targets_600_seconds(alerts):
    assert "> 600" in alerts["OrbProvisioningLatencyHigh"]["expr"]
    assert "0.95" in alerts["OrbProvisioningLatencyHigh"]["expr"]


@pytest.mark.parametrize("path", sorted(DASHBOARDS.glob("*.json")), ids=lambda p: p.name)
def test_dashboards_are_valid_and_have_queries(path):
    dash = json.loads(path.read_text(encoding="utf-8"))
    assert dash["uid"].startswith("orb-")
    assert dash["panels"]
    ids = [p["id"] for p in dash["panels"]]
    assert len(ids) == len(set(ids))
    for panel in dash["panels"]:
        assert panel["targets"]
        assert all(t["expr"] for t in panel["targets"])


def test_three_dashboards_ship():
    assert {p.name for p in DASHBOARDS.glob("*.json")} == {
        "requests-and-provisioning.json",
        "api.json",
        "telemetry-pipeline.json",
    }


def test_promtool_accepts_the_rules_and_their_unit_tests():
    promtool = shutil.which("promtool")
    if promtool is None:
        if os.environ.get("REQUIRE_PROMTOOL"):
            pytest.fail("promtool is required when REQUIRE_PROMTOOL is set")
        pytest.skip("promtool is not installed")
    for args in (["check", "rules", RULES.name], ["test", "rules", RULE_TESTS.name]):
        result = subprocess.run(  # noqa: S603
            [promtool, *args], cwd=OBSERVABILITY, capture_output=True, text=True, check=False
        )
        assert result.returncode == 0, result.stdout + result.stderr
