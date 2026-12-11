# Monitoring and Observability

## Overview

ORB uses [OpenTelemetry](https://opentelemetry.io/) as its observability foundation.
Metrics, traces, and logs are emitted through the OTel API and exported via configurable
backends.  The `[monitoring]` install extra activates the full stack; a minimal install
without it runs without any metrics overhead (the OTel API no-op default).

## Installation

```bash
# Full observability stack (Prometheus scrape + OTLP push + FastAPI/botocore spans)
pip install orb-py[monitoring]

# AWS-specific (adds botocore instrumentation)
pip install orb-py[monitoring-aws]

# API-only embedding (OTel API, no SDK weight — for library consumers)
pip install orb-py[otel]
```

## Configuration

Observability is configured under the `observability` key in your ORB config file, or
via standard `OTEL_*` environment variables (env vars win over file values).

```json
// config.json
{
  "observability": {
    "enabled": true,
    "service_name": "my-orb-instance",
    "metrics_exporters": ["prometheus", "file"],
    "traces_exporter": "file",
    "otlp_endpoint": "http://collector:4317",
    "traces_sample_rate": 0.1,
    "telemetry_file_dir": "/var/log/orb/telemetry"
  }
}
```

> **Config format note:** ORB configuration is JSON, not YAML.  The canonical
> filename is `config.json` (default path `~/.orb/config/config.json`; an
> annotated example ships at `config/config.example.json`).  Standard
> `OTEL_*` environment variables are also accepted and take precedence over
> file values (`OTEL_SERVICE_NAME`, `OTEL_EXPORTER_OTLP_ENDPOINT`,
> `OTEL_TRACES_SAMPLER_ARG`, `ORB_TELEMETRY_FILE_DIR`).
>
> **Strict key validation:** The `observability` section uses strict schema
> validation — unknown keys are rejected with a `ValidationError` at startup
> (unlike some other config sections).  Typos in key names will hard-crash
> config load by design, so the key names above must be used exactly.

### Metrics exporters

| Value | Effect |
|---|---|
| `"prometheus"` | Registers a `PrometheusMetricReader` on the global `prometheus_client.REGISTRY`; expose via the `/metrics` route. |
| `"otlp"` | Pushes via `PeriodicExportingMetricReader(OTLPMetricExporter(...))`. |
| `"file"` | Writes OTLP JSON Lines to `telemetry_file_dir/metrics.jsonl`. Mandatory for CLI commands — the process exits before any scrape fires. |

Multiple values can be listed simultaneously (e.g. `["prometheus", "file"]`).

### Auto-instrumentation toggles

All default to `true` when `enabled: true` and the package is installed.

| Toggle | Package required | What it instruments |
|---|---|---|
| `instrument_fastapi` | `opentelemetry-instrumentation-fastapi` | HTTP request spans + `http.server.request.duration` histogram, `http.server.active_requests` gauge |
| `instrument_sqlalchemy` | `opentelemetry-instrumentation-sqlalchemy` | Database query spans |
| `instrument_botocore` | `opentelemetry-instrumentation-botocore` | AWS API call spans (complements `BotocoreMetricsHandler`) |
| `instrument_click` | `opentelemetry-instrumentation-click` | Span per CLI command invocation |
| `instrument_system_metrics` | `opentelemetry-instrumentation-system-metrics` | CPU, memory, GC, thread gauges |
| `instrument_logging` | `opentelemetry-instrumentation-logging` | Injects `trace_id`/`span_id` into log records |

## Per-surface export model

ORB runs as four distinct surfaces with different process lifecycles:

| Surface | Recommended exporters | Notes |
|---|---|---|
| REST server (`uvicorn`) | `["prometheus"]` or `["prometheus", "otlp"]` | Long-lived; scrape works. Multiprocess caveat: each uvicorn worker has its own in-process REGISTRY; only one worker's metrics are exposed per scrape when `workers > 1`. |
| CLI (`orb` commands) | `["file"]` | Short-lived; `MeterProvider.shutdown()` is called at process exit to flush all pending data before termination. |
| MCP server | `["otlp"]` or `["file"]` | OTLP push is the safe default regardless of transport. |
| SDK (embedded library) | Host application supplies its own `MeterProvider` | ORB uses OTel API internally; the host wires the provider. |

## What is instrumented

### Domain / application metrics (OTel Meter, bridged to Prometheus)

| OTel instrument name | Prometheus name | Type | Description |
|---|---|---|---|
| `orb.requests.pending` | `orb_requests_pending` | UpDownCounter | Requests in-flight |
| `orb.requests.total` | `orb_requests_total` | Counter | Completed requests |
| `orb.active.instances` | `orb_active_instances` | UpDownCounter | Active machine instances |
| `orb.provisioning.duration` | `orb_provisioning_duration_seconds` | Histogram | End-to-end provisioning wall-clock |
| `orb.requests.failed.total` | `orb_requests_failed_total` | Counter | Failed requests |

### AWS provider metrics (via `BotocoreMetricsHandler`)

Per-service/operation labelled counters and histograms for AWS API calls, errors,
throttles, retries, and payload sizes.  8 OTel instruments total: 5 counters
(`orb_aws_api_calls_total`, `orb_aws_api_errors_total`, `orb_aws_api_successes_total`,
`orb_aws_api_retries_total`, `orb_aws_api_throttles_total`) and 3 histograms
(`orb_aws_api_duration_seconds`, `orb_aws_api_response_size_bytes`,
`orb_aws_api_request_size_bytes`).

### k8s provider metrics (OTel Meter, bridged to Prometheus)

`orb_k8s_acquire_total`, `orb_k8s_release_total`, `orb_k8s_pod_creations_total`,
`orb_k8s_watch_events_total`, `orb_k8s_watch_reconnects_total`,
`orb_k8s_active_pods`, `orb_k8s_active_requests`, `orb_k8s_apiserver_latency_seconds`,
`orb_k8s_circuit_breaker_state`.

### Storage operation metrics (OTel Meter)

Per-operation labelled counters and histograms for storage backend calls.

### FastAPI auto-instrumentation (when `instrument_fastapi: true`)

`http_server_request_duration_seconds` (histogram) and `http_server_active_requests`
(gauge) per route; request spans for distributed tracing.  The `/health` and `/metrics`
routes are excluded from instrumentation to avoid self-telemetry noise.

## Endpoints

### `GET /metrics`

Serves Prometheus text format.  Includes:

- OTel SDK metrics bridged via `PrometheusMetricReader`
- Native `prometheus_client` metrics (k8s `K8sMetrics`, process collectors)
- Python process metrics (`python_gc_*`, `python_info`, etc.)

```bash
curl http://localhost:8000/metrics
```

Prometheus scrape configuration:

```yaml
scrape_configs:
  - job_name: orb-api
    static_configs:
      - targets: [orb-api:8000]
    metrics_path: /metrics
    scrape_interval: 30s
```

### `GET /api/v1/observability/telemetry`

Read-only status endpoint.  Returns the current OTel configuration — enabled state,
active exporters, service name, sampler rate, and which instrumentors are active.
Requires `viewer` role.

```bash
curl http://localhost:8000/api/v1/observability/telemetry
```

Example response (telemetry enabled):

```json
{
  "enabled": true,
  "service_name": "orb",
  "metrics_exporters": ["prometheus"],
  "traces_exporter": null,
  "logs_exporter": null,
  "traces_sample_rate": 0.1,
  "instrumentors": {
    "fastapi": true,
    "sqlalchemy": true,
    "botocore": true,
    "click": true,
    "system_metrics": true,
    "logging": true
  }
}
```

When telemetry is disabled:

```json
{"enabled": false}
```

### `GET /api/v1/machines/{machine_id}/metrics`

Time-series metrics for one machine. Requires `viewer` role. Query parameter
`range` is one of `1h` (default), `6h`, `24h`, `7d`; any other value is treated as `1h`.

```bash
curl "http://localhost:8000/api/v1/machines/i-0123456789abcdef0/metrics?range=6h"
```

```json
{
  "machine_id": "i-0123456789abcdef0",
  "range": "6h",
  "source": "cloudwatch",
  "series": [
    {"name": "cpu_percent", "unit": "%", "available": true, "reason": null,
     "points": [{"ts": "2026-01-01T00:00:00+00:00", "value": 12.5}]},
    {"name": "memory_percent", "unit": "%", "available": false, "reason": "no_agent", "points": []},
    {"name": "network_in_bytes", "unit": "bytes", "available": true, "reason": null, "points": []},
    {"name": "network_out_bytes", "unit": "bytes", "available": true, "reason": null, "points": []}
  ]
}
```

| Series | CloudWatch source | Statistic |
|---|---|---|
| `cpu_percent` | `AWS/EC2` `CPUUtilization` | Average |
| `network_in_bytes` | `AWS/EC2` `NetworkIn` | Sum per period |
| `network_out_bytes` | `AWS/EC2` `NetworkOut` | Sum per period |
| `memory_percent` | `CWAgent` `mem_used_percent` | Average |

- **Granularity.** EC2 basic monitoring publishes every 5 minutes, so the period is 300 s for `1h`, `6h` and `24h` and 3600 s for `7d`. Detailed monitoring is not required.
- **Memory needs the CloudWatch agent.** EC2 publishes no memory metric. Install the CloudWatch agent on the instance with `mem_used_percent` enabled. The agent may publish under `InstanceId` alone or with `ImageId` and `InstanceType` (`append_dimensions`); ORB looks up the dimension set with one `ListMetrics` call, so either layout works. Without the agent the series is unavailable with reason `no_agent`.
- **No zero filling.** A series with no datapoints at all, or whose newest datapoint is older than 3 periods (`stale`, delayed publishing), is reported as missing: `available` is `false` and `reason` says why (`no_data`, `stale`, `no_agent`, `permission`, `throttled`, `error`, `provider_unsupported`). Gaps inside a series are absent timestamps and the series stays `available`. Consumers must not chart absent timestamps as zero.
- **`source`.** `cloudwatch` when AWS answered; `unavailable` when it could not (missing IAM permission, throttling, a non-AWS provider). The response is `200` in both cases; an unknown machine is `404`.
- **IAM.** `cloudwatch:GetMetricData`, plus `cloudwatch:ListMetrics` for memory. See [IAM permissions](iam-permissions.md#machine-metrics-via-cloudwatch-optional).
- **Cost.** CloudWatch bills `GetMetricData` at $0.01 per 1,000 metrics requested. One request asks for up to 4 metrics, so each uncached call costs at most $0.00004; the memory lookup adds one `ListMetrics` call ($0.01 per 1,000 requests). Answers are cached in process for 30 seconds per machine and range (at most 256 entries, oldest evicted first); failures, including a failed memory lookup, are not cached. A dashboard polling one machine and range every second therefore makes at most two lookups a minute.

### `GET /health`

Application health check (liveness/readiness probe).

## Traces

When `traces_exporter` is set, ORB emits distributed traces.

| Backend | Config |
|---|---|
| OTLP (Jaeger / Grafana Tempo / AWS X-Ray via ADOT) | `traces_exporter: otlp` + `otlp_endpoint: http://collector:4317` |
| File (offline / debug) | `traces_exporter: file` + optionally `telemetry_file_dir: /path` |

Traces include:
- FastAPI request spans (when `instrument_fastapi: true`)
- AWS botocore spans (when `instrument_botocore: true`)
- SQLAlchemy query spans (when `instrument_sqlalchemy: true`)
- Click CLI command spans (when `instrument_click: true`)

W3C TraceContext propagation is active (OTel SDK default).

## Logging

When `instrument_logging: true`, the `LoggingInstrumentor` injects `trace_id` and
`span_id` into every Python `logging` log record as extra fields.  Any log aggregator
that ingests both traces and logs (e.g. CloudWatch Insights, Grafana Loki) can use
these fields to correlate log lines with the originating trace.

### Exporting logs over OTLP

Set `logs_exporter: otlp` (with `otlp_endpoint`) to send log records to an OTLP collector, next to
traces and metrics:

```json
{"observability": {"enabled": true, "otlp_endpoint": "http://collector:4317", "logs_exporter": "otlp"}}
```

Each exported record carries the message, severity, `trace_id` and `span_id`, and, when
`instrument_logging` is on, `request_id`, `machine_id`, `provider_type` and `request_type`. Extra
fields passed with `extra=` are not exported, and records from the `orb.audit` logger, which hold user
ids and client addresses, are never exported. Free text inside a log message is exported as written.

The OTLP gRPC exporter ships with the `[monitoring]` extra. Without it, ORB logs one warning at startup
and exports no logs. Installing the extra also lets the existing OTLP metrics and traces exporters work:
an installation that already sets `otlp_endpoint`, `traces_exporter: otlp` or `otlp` in
`metrics_exporters` starts exporting after the upgrade, where before those exporters were skipped because
the package was missing. Without `[monitoring]`, or with `enabled: false`, nothing changes.

## OpenTelemetry Collector

ORB can send traces, metrics and logs to an OpenTelemetry Collector over OTLP. The collector configuration is one file, `deploy/helm/orb/files/otel-collector.yaml`: an OTLP receiver (gRPC 4317, HTTP 4318), a memory limiter and batch processor, and one pipeline each for traces, metrics and logs. It ships with the `debug` exporter only, which prints a summary and stores nothing; you choose the backend.

**Helm.** Set `observability.enabled` and `observability.collector.enabled`. The chart deploys the collector, and adds an `observability` block to ORB's configuration that points at it. Backend exporters go in `observability.collector.extraExporters`, which is merged into the collector's `exporters` and added to all three pipelines:

```yaml
observability:
  enabled: true
  collector:
    enabled: true
    extraExporters:
      otlphttp/backend:
        endpoint: https://otlp.example.com
```

With the defaults (`observability.enabled: false`) the chart renders exactly as before. To use a collector you already run, set `observability.enabled` and `observability.otlpEndpoint` instead.

**Docker Compose.** `deployment/docker/docker-compose.otel.yml` adds the collector next to `orb-api`, mounting the same file:

```bash
docker compose -f docker-compose.yml -f docker-compose.otel.yml up
```

The overlay sets `OTEL_EXPORTER_OTLP_ENDPOINT` for ORB; the `observability` block that turns telemetry on goes in the ORB configuration, shown in the overlay's header.

The ORB image needs the OTLP gRPC exporter from the `monitoring` extra. Which signals reach the collector is checked end to end by `tests/docker/test_otel_collector_smoke.py` (set `ORB_RUN_OTEL_SMOKE=1`; it needs Docker and is not part of the CI workflows). The chart's render checks and the collector configuration tests run in CI.

## Alerting (Prometheus)

```yaml
groups:
  - name: orb-api
    rules:
      - alert: ORBAPIDown
        expr: up{job="orb-api"} == 0
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: ORB API is down

      - alert: ORBHighProvisioningFailureRate
        expr: |
          rate(orb_requests_failed_total[5m]) /
          rate(orb_requests_total[5m]) > 0.05
        for: 2m
        labels:
          severity: warning
        annotations:
          summary: High provisioning failure rate (> 5%)

      - alert: ORBHighResponseLatency
        expr: |
          histogram_quantile(0.95,
            rate(http_server_request_duration_seconds_bucket[5m])
          ) > 2.0
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: p95 response time > 2s
```

## Grafana dashboard queries

```promql
# Active provisioning requests
orb_requests_pending

# Provisioning throughput (req/min)
rate(orb_requests_total[5m]) * 60

# p95 provisioning duration
histogram_quantile(0.95, rate(orb_provisioning_duration_seconds_bucket[5m]))

# HTTP request rate by route
rate(http_server_request_duration_seconds_count[5m])

# AWS API throttle rate
rate(orb_aws_api_throttles_total[5m])
```

## SDK usage guide

ORB library code calls OTel **API** instruments only (`meter.create_counter(...)` etc.).
The host application controls which backend receives the data by configuring the OTel
global `MeterProvider`.

Minimal example for an embedded consumer:

```python
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry import metrics

# Wire OTel global before importing ORB components
reader = PeriodicExportingMetricReader(OTLPMetricExporter(endpoint="http://collector:4317"))
provider = MeterProvider(metric_readers=[reader])
metrics.set_meter_provider(provider)

# ORB instruments now emit to the above provider
from orb.sdk import ORBClient

client = ORBClient(...)
```

For file-based offline use:

```python
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import (
    ConsoleMetricExporter,
    PeriodicExportingMetricReader,
)
from opentelemetry import metrics

reader = PeriodicExportingMetricReader(ConsoleMetricExporter())
provider = MeterProvider(metric_readers=[reader])
metrics.set_meter_provider(provider)
# Call provider.shutdown() when done to flush pending data.
```

> **Note:** Frontend / browser-side observability (RUM, browser OTel JS) is a
> separate workstream and is not covered by this guide.
