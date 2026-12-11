# Service Level Objectives

ORB ships three service level objectives, the recording rules and alerts that
watch them, and three Grafana dashboards. The defaults below are a starting point.
Change the targets in `deploy/observability/prometheus-rules.yaml` to match what
your consumers expect.

| Objective | Target | Window | Measured with |
|-----------|--------|--------|---------------|
| Request success | 95% of finished requests complete | 28 days | `orb_requests_total`, `orb_requests_failed_total` |
| Provisioning latency | p95 under 600 seconds | 30 minutes | `orb_provisioning_duration_seconds` |
| API availability | 99.5% of responses are not 5xx | 28 days | `http_server_duration_milliseconds_count` |

## Burn-rate alerts

An alert fires when the error ratio is above a multiple of the error budget over
two windows at once. The short window makes the alert reset quickly after a fix.
The long window keeps short spikes from paging anyone.

| Alert | Windows | Burn rate | Severity |
|-------|---------|-----------|----------|
| `OrbRequestFailureBurnRateFast`, `OrbApiErrorBurnRateFast` | 5m and 1h | 14.4x | critical |
| `OrbRequestFailureBurnRateSlow`, `OrbApiErrorBurnRateSlow` | 30m and 6h | 6x | warning |

At 14.4x the 28-day budget is used up in two days. At 6x it lasts about five days.
`OrbProvisioningLatencyHigh` and `OrbTelemetryExportFailing` are threshold alerts.
Each alert links to a runbook in `docs/root/operational/runbooks/`.

## Install

Load `deploy/observability/prometheus-rules.yaml` into Prometheus, or enable the
chart's `PrometheusRule`:

```yaml
observability:
  prometheusRule:
    enabled: true
    labels:
      release: kube-prometheus-stack
```

The collector's own metrics, used by `OrbTelemetryExportFailing`, are served on
port 8888 of the in-chart collector. Add that port to your Prometheus scrape
configuration. Import the dashboards from `deploy/observability/dashboards/`
into Grafana and pick your Prometheus data source.

## Test the rules

```bash
cd deploy/observability
promtool check rules prometheus-rules.yaml
promtool test rules prometheus-rules.test.yaml
```

The chart carries a copy of the rules in `deploy/helm/orb/files/`. A unit test
fails when the two copies differ.
