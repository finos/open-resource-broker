"""The collector configuration shared by the Helm chart and the compose overlay."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[3]
CHART = ROOT / "deploy" / "helm" / "orb"
COLLECTOR = CHART / "files" / "otel-collector.yaml"
OVERLAY = ROOT / "deployment" / "docker" / "docker-compose.otel.yml"


@pytest.fixture(scope="module")
def config() -> dict:
    return yaml.safe_load(COLLECTOR.read_text(encoding="utf-8"))


def test_otlp_receiver_listens_on_grpc_and_http(config):
    protocols = config["receivers"]["otlp"]["protocols"]
    assert protocols["grpc"]["endpoint"].endswith(":4317")
    assert protocols["http"]["endpoint"].endswith(":4318")


def test_traces_metrics_and_logs_have_a_complete_pipeline(config):
    pipelines = config["service"]["pipelines"]
    assert set(pipelines) == {"traces", "metrics", "logs"}
    for name, pipeline in pipelines.items():
        assert pipeline["receivers"] == ["otlp"], name
        assert pipeline["processors"][0] == "memory_limiter", name
        assert "batch" in pipeline["processors"], name
        assert pipeline["exporters"], name
        for exporter in pipeline["exporters"]:
            assert exporter in config["exporters"], (name, exporter)


def test_every_referenced_component_is_defined(config):
    for pipeline in config["service"]["pipelines"].values():
        for processor in pipeline["processors"]:
            assert processor in config["processors"]


def test_helm_packages_the_collector_file():
    ignored = {
        line.strip().rstrip("/")
        for line in (CHART / ".helmignore").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    }
    assert "files" not in ignored
    assert not any(pattern in {"*.yaml", "otel-collector.yaml"} for pattern in ignored)


def test_compose_overlay_mounts_the_same_file():
    overlay = yaml.safe_load(OVERLAY.read_text(encoding="utf-8"))
    mounts = overlay["services"]["otel-collector"]["volumes"]
    source = mounts[0].split(":")[0]
    assert (OVERLAY.parent / source).resolve() == COLLECTOR.resolve()
    env = overlay["services"]["orb-api"]["environment"]
    assert "4317" in env["OTEL_EXPORTER_OTLP_ENDPOINT"]
