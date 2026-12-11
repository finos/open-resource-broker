# OrbTelemetryExportFailing

The OpenTelemetry Collector reports failed sends of spans, metric points or log
records for 15 minutes. ORB keeps working, but traces, metrics or logs do not
reach the backend.

## Check

1. Open the "ORB telemetry pipeline" dashboard. Find the exporter with failed sends.
2. Read the collector logs: `kubectl logs deploy/<release>-otel-collector`.
3. Check the backend endpoint, credentials and network policy of that exporter.
4. Check for refused data on the receiver panel. Refusals mean the memory limiter
   is shedding load. Raise `observability.collector.resources.limits.memory`.

## Act

Fix the exporter endpoint or credentials in `observability.collector.extraExporters`
and upgrade the release. Data sent while the backend was down is dropped after the
collector's queue is full.
