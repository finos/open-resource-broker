"""OTLP log export: opt in, allowlisted attributes only, nothing wired by default."""

from __future__ import annotations

import logging
import sys
from unittest.mock import MagicMock, patch

import pytest

from orb.bootstrap import telemetry
from orb.config.schemas.observability_schema import OtelConfig
from orb.domain.base.correlation import bind_correlation

pytestmark = pytest.mark.unit

pytest.importorskip("opentelemetry.sdk._logs")


@pytest.fixture(autouse=True)
def _clean_state():
    telemetry._reset_telemetry_state()
    yield
    telemetry._reset_telemetry_state()


def _container(**overrides):
    from orb.config.schemas.app_schema import AppConfig
    from orb.domain.base.ports import ConfigValuePort

    cfg = OtelConfig(
        **{
            "enabled": True,
            "metrics_exporters": [],
            "instrument_sqlalchemy": False,
            "instrument_botocore": False,
            "instrument_click": False,
            "instrument_system_metrics": False,
            "instrument_logging": True,
            **overrides,
        }
    )
    app_config = MagicMock(spec=AppConfig)
    app_config.observability = cfg
    port = MagicMock()
    port.get_typed.return_value = app_config
    container = MagicMock()
    container.get.side_effect = lambda key: port if key is ConfigValuePort else MagicMock()
    return container


def _in_memory_exporter():
    from opentelemetry.sdk._logs import export

    cls = getattr(export, "InMemoryLogRecordExporter", None) or export.InMemoryLogExporter
    return cls()


def _configure(exporter=None, **overrides):
    """Configure telemetry; ``exporter`` replaces the OTLP log exporter."""
    patches = [
        patch("opentelemetry.metrics.set_meter_provider"),
        patch("opentelemetry.trace.set_tracer_provider"),
        patch.dict(sys.modules, {"opentelemetry.instrumentation.logging": MagicMock()}),
    ]
    if exporter is not None:
        patches.append(patch.object(telemetry, "_build_otlp_log_exporter", lambda cfg: exporter))
    for p in patches:
        p.start()
    try:
        telemetry.configure_telemetry(_container(**overrides))
    finally:
        for p in reversed(patches):
            p.stop()


def _exported(exporter):
    from opentelemetry.sdk._logs import LoggerProvider  # noqa: F401  # confirms the SDK is present

    telemetry._state.log_provider.force_flush()
    return [item.log_record for item in exporter.get_finished_logs()]


def test_logs_exporter_defaults_to_none():
    assert OtelConfig().logs_exporter is None


def test_unconfigured_install_leaves_root_handlers_alone():
    before = list(logging.getLogger().handlers)
    _configure(enabled=False)
    _configure(logs_exporter=None)
    assert logging.getLogger().handlers == before
    assert telemetry._state.log_provider is None


def test_log_reaches_the_exporter_with_trace_ids_and_correlation_fields():
    from opentelemetry.sdk.trace import TracerProvider

    exporter = _in_memory_exporter()
    _configure(exporter, logs_exporter="otlp")
    tracer = TracerProvider().get_tracer("t")
    with tracer.start_as_current_span("op") as span, bind_correlation(request_id="req-1"):
        logging.getLogger("orb.child.logger").warning("hello")
    (record,) = [r for r in _exported(exporter) if r.body == "hello"]
    assert record.attributes["request_id"] == "req-1"
    assert record.trace_id == span.get_span_context().trace_id
    assert record.span_id == span.get_span_context().span_id


def test_extras_outside_the_allowlist_and_audit_records_are_not_exported():
    exporter = _in_memory_exporter()
    _configure(exporter, logs_exporter="otlp")
    logging.getLogger("orb.child").warning(
        "with extras", extra={"user_id": "u-1", "client_ip": "10.0.0.1", "other": "x"}
    )
    logging.getLogger("orb.audit").warning("audited", extra={"user_id": "u-1"})
    exported = _exported(exporter)
    assert [r.body for r in exported if r.body == "audited"] == []
    (record,) = [r for r in exported if r.body == "with extras"]
    assert not {"user_id", "client_ip", "other"} & set(record.attributes)
    assert not any(k.startswith("_orb") for k in record.attributes)


def test_the_original_record_is_not_modified():
    exporter = _in_memory_exporter()
    _configure(exporter, logs_exporter="otlp")
    seen: list[logging.LogRecord] = []

    class _Capture(logging.Handler):
        def emit(self, record):
            seen.append(record)

    capture = _Capture()
    logging.getLogger().addHandler(capture)
    try:
        logging.getLogger("orb.child").warning("kept", extra={"user_id": "u-1"})
    finally:
        logging.getLogger().removeHandler(capture)
    assert seen[0].user_id == "u-1"  # type: ignore[attr-defined]  # set from extra=


def test_reset_removes_the_handler_and_shuts_the_provider_down():
    before = list(logging.getLogger().handlers)
    exporter = _in_memory_exporter()
    _configure(exporter, logs_exporter="otlp")
    assert len(logging.getLogger().handlers) == len(before) + 1
    provider = telemetry._state.log_provider

    telemetry._reset_telemetry_state()

    assert logging.getLogger().handlers == before
    assert telemetry._state.log_provider is None
    assert provider is not None


def test_shutdown_removes_the_handler():
    before = list(logging.getLogger().handlers)
    _configure(_in_memory_exporter(), logs_exporter="otlp")
    telemetry.shutdown_telemetry()
    assert logging.getLogger().handlers == before


def test_missing_grpc_exporter_warns_once_and_wires_nothing():
    before = list(logging.getLogger().handlers)
    with (
        patch.dict(sys.modules, {"opentelemetry.exporter.otlp.proto.grpc._log_exporter": None}),
        patch("orb.infrastructure.logging.logger.get_logger") as get_logger,
    ):
        _configure(logs_exporter="otlp")
    assert logging.getLogger().handlers == before
    assert telemetry._state.log_provider is None
    get_logger.return_value.warning.assert_called_once()
