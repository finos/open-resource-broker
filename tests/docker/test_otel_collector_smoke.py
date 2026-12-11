"""Collector smoke test: ORB's three telemetry signals reach a real collector.

Opt-in: needs a Docker daemon, the OTLP gRPC exporter (the ``monitoring`` extra) and
network access to pull the collector image, so no CI job runs it. Enable with
``ORB_RUN_OTEL_SMOKE=1``.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import yaml

pytestmark = pytest.mark.skipif(
    os.environ.get("ORB_RUN_OTEL_SMOKE") != "1" or shutil.which("docker") is None,
    reason="set ORB_RUN_OTEL_SMOKE=1 and install docker to run the collector smoke test",
)

IMAGE = "otel/opentelemetry-collector-contrib:0.116.1"
COLLECTOR = Path(__file__).resolve().parents[2] / "deploy" / "helm" / "orb" / "files"


def _config_with_file_exporter(out: str) -> dict:
    config = yaml.safe_load((COLLECTOR / "otel-collector.yaml").read_text(encoding="utf-8"))
    config["exporters"]["file"] = {"path": out}
    for pipeline in config["service"]["pipelines"].values():
        pipeline["exporters"].append("file")
    return config


def test_traces_metrics_and_logs_reach_the_collector(tmp_path):
    pytest.importorskip("opentelemetry.exporter.otlp.proto.grpc.trace_exporter")
    from opentelemetry import metrics, trace

    from orb.bootstrap import telemetry
    from orb.config.schemas.app_schema import AppConfig
    from orb.config.schemas.observability_schema import OtelConfig
    from orb.domain.base.correlation import bind_correlation
    from orb.domain.base.ports import ConfigValuePort

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    out_dir.chmod(0o777)
    conf = tmp_path / "collector.yaml"
    conf.write_text(yaml.safe_dump(_config_with_file_exporter("/out/telemetry.jsonl")))
    name = f"orb-otel-smoke-{uuid.uuid4().hex[:8]}"
    subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--name",
            name,
            "-p",
            "127.0.0.1:14317:4317",
            "-v",
            f"{conf}:/conf/c.yaml:ro",
            "-v",
            f"{out_dir}:/out",
            IMAGE,
            "--config=/conf/c.yaml",
        ],
        check=True,
        capture_output=True,
    )
    try:
        time.sleep(5)
        cfg = OtelConfig(
            enabled=True,
            service_name="orb-smoke",
            metrics_exporters=["otlp"],
            traces_exporter="otlp",
            logs_exporter="otlp",
            otlp_endpoint="http://127.0.0.1:14317",
            traces_sample_rate=1.0,
            instrument_sqlalchemy=False,
            instrument_botocore=False,
            instrument_click=False,
            instrument_system_metrics=False,
            instrument_logging=True,
        )
        app_config = MagicMock(spec=AppConfig)
        app_config.observability = cfg
        port = MagicMock()
        port.get_typed.return_value = app_config
        container = MagicMock()
        container.get.side_effect = lambda key: port if key is ConfigValuePort else MagicMock()

        telemetry.configure_telemetry(container)
        with trace.get_tracer("smoke").start_as_current_span("smoke-span"):
            with bind_correlation(request_id="req-smoke"):
                logging.getLogger("orb.smoke").warning("smoke-log")
            metrics.get_meter("smoke").create_counter("orb.smoke.total").add(1)
        telemetry.shutdown_telemetry()

        deadline = time.time() + 30
        text = ""
        while time.time() < deadline:
            path = out_dir / "telemetry.jsonl"
            text = path.read_text() if path.exists() else ""
            if all(token in text for token in ("smoke-span", "orb.smoke.total", "smoke-log")):
                break
            time.sleep(1)
        assert "smoke-span" in text
        assert "orb.smoke.total" in text
        assert "smoke-log" in text
        assert "req-smoke" in text
        assert all(json.loads(line) for line in text.splitlines() if line.strip())
    finally:
        telemetry._reset_telemetry_state()
        subprocess.run(["docker", "rm", "-f", name], check=False, capture_output=True)
