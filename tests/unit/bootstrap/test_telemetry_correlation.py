"""Telemetry tags spans, logs and metrics with request ids; a base install is untouched."""

from __future__ import annotations

import logging
from unittest.mock import MagicMock

import pytest

from orb.bootstrap import telemetry
from orb.domain.base import correlation
from orb.domain.base.events.domain_events import RequestCompletedEvent, RequestCreatedEvent

pytestmark = pytest.mark.unit

otel_sdk = pytest.importorskip("opentelemetry.sdk.trace")


@pytest.fixture(autouse=True)
def _clean_state():
    telemetry._reset_telemetry_state()
    yield
    telemetry._reset_telemetry_state()


def _container(**overrides):
    from orb.config.schemas.app_schema import AppConfig
    from orb.config.schemas.observability_schema import OtelConfig
    from orb.domain.base.ports import ConfigValuePort

    cfg = OtelConfig(
        **{
            "enabled": True,
            "metrics_exporters": [],
            "instrument_sqlalchemy": False,
            "instrument_botocore": False,
            "instrument_click": False,
            "instrument_system_metrics": False,
            "instrument_logging": False,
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


def _configure(**overrides):
    from unittest.mock import patch

    # The real LoggingInstrumentor would install its own record factory.
    with (
        patch("opentelemetry.metrics.set_meter_provider"),
        patch("opentelemetry.trace.set_tracer_provider"),
        patch("opentelemetry.instrumentation.logging.LoggingInstrumentor"),
    ):
        telemetry.configure_telemetry(_container(**overrides))


def test_unconfigured_install_adds_no_listener_or_record_factory():
    factory = logging.getLogRecordFactory()
    listeners = list(correlation._listeners)
    _configure(enabled=False)
    assert logging.getLogRecordFactory() is factory
    assert correlation._listeners == listeners


def test_enabled_without_log_instrumentation_tags_spans_only():
    factory = logging.getLogRecordFactory()
    _configure(instrument_logging=False)
    assert correlation._listeners == [telemetry._tag_current_span]
    assert logging.getLogRecordFactory() is factory


def test_reset_restores_the_record_factory_and_listeners():
    factory = logging.getLogRecordFactory()
    listeners = list(correlation._listeners)
    _configure(instrument_logging=True)
    assert logging.getLogRecordFactory() is not factory

    telemetry._reset_telemetry_state()

    assert logging.getLogRecordFactory() is factory
    assert correlation._listeners == listeners
    with correlation.bind_correlation(request_id="req-1"):
        record = logging.getLogger("orb.after").makeRecord("orb.after", 20, "f", 1, "m", (), None)
    assert not hasattr(record, "_orb_correlation")


def test_reset_leaves_a_factory_wrapped_by_someone_else():
    _configure(instrument_logging=True)
    ours = logging.getLogRecordFactory()

    def theirs(*a, **kw):
        return ours(*a, **kw)

    logging.setLogRecordFactory(theirs)
    try:
        telemetry._reset_telemetry_state()
        assert logging.getLogRecordFactory() is theirs
    finally:
        logging.setLogRecordFactory(logging.LogRecord)


def test_extra_with_a_correlation_name_does_not_fail_inside_a_bound_context():
    _configure(instrument_logging=True)
    logger = logging.getLogger("orb.extra.check")
    with correlation.bind_correlation(request_id="req-1"):
        logger.warning("with extra", extra={"request_id": "other"})


@pytest.mark.asyncio
async def test_one_event_tags_span_log_and_metric_consistently(monkeypatch):
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import InMemoryMetricReader
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    from orb.application.events.handlers import metrics_event_handler
    from orb.application.events.handlers.metrics_event_handler import MetricsEventHandler
    from orb.infrastructure.logging.logger import JsonFormatter

    _configure(instrument_logging=True)

    spans = InMemorySpanExporter()
    tracer_provider = TracerProvider()
    tracer_provider.add_span_processor(SimpleSpanProcessor(spans))
    reader = InMemoryMetricReader()
    meter = MeterProvider(metric_readers=[reader]).get_meter("test")
    monkeypatch.setattr(metrics_event_handler, "_get_meter", lambda: meter)

    lines: list[str] = []

    class _Capture(logging.Handler):
        def emit(self, record):
            lines.append(JsonFormatter().format(record))

    capture = _Capture()
    logging.getLogger().addHandler(capture)

    class _Logging(MetricsEventHandler):
        async def process_event(self, event):
            logging.getLogger("orb.child.logger").warning("working")
            await super().process_event(event)

    handler = _Logging()
    common = dict(
        aggregate_id="req-1",
        aggregate_type="Request",
        request_id="req-1",
        request_type="acquire",
        provider_type="aws",
    )
    try:
        with tracer_provider.get_tracer("t").start_as_current_span("op"):
            await handler.handle(RequestCreatedEvent(**common, template_id="t", machine_count=1))
            await handler.handle(
                RequestCompletedEvent(**common, completion_status="complete", machine_ids=["m"])
            )
    finally:
        logging.getLogger().removeHandler(capture)

    (span,) = spans.get_finished_spans()
    assert span.attributes["request_id"] == "req-1"
    assert span.attributes["provider_type"] == "aws"

    import json

    logged = [json.loads(line) for line in lines if '"working"' in line]
    assert logged and all(
        entry["request_id"] == "req-1" and entry["provider_type"] == "aws" for entry in logged
    )

    by_name = {
        metric.name: list(metric.data.data_points)
        for metric in reader.get_metrics_data().resource_metrics[0].scope_metrics[0].metrics
    }
    for points in by_name.values():
        for point in points:
            assert set(point.attributes) <= correlation.METRIC_ATTRS
    for name in ("orb.requests.pending", "orb.requests.total", "orb.provisioning.duration"):
        assert {p.attributes["provider_type"] for p in by_name[name]} == {"aws"}


@pytest.mark.asyncio
async def test_event_without_provider_type_records_metrics_without_the_label(monkeypatch):
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import InMemoryMetricReader

    from orb.application.events.handlers import metrics_event_handler
    from orb.application.events.handlers.metrics_event_handler import MetricsEventHandler

    reader = InMemoryMetricReader()
    meter = MeterProvider(metric_readers=[reader]).get_meter("test")
    monkeypatch.setattr(metrics_event_handler, "_get_meter", lambda: meter)
    handler = MetricsEventHandler()
    await handler.handle(
        RequestCreatedEvent(
            aggregate_id="req-1",
            aggregate_type="Request",
            request_id="req-1",
            request_type="acquire",
            template_id="t",
            machine_count=1,
        )
    )
    metrics = reader.get_metrics_data().resource_metrics[0].scope_metrics[0].metrics
    attrs = [dict(p.attributes) for m in metrics for p in m.data.data_points]
    assert attrs == [{"request_type": "acquire"}]


def test_otlp_log_export_tags_records_without_log_instrumentation():
    factory = logging.getLogRecordFactory()
    _configure(instrument_logging=False, logs_exporter="otlp")
    assert logging.getLogRecordFactory() is not factory
