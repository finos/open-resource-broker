# Observability Data Policy

What ORB puts in traces, metrics and logs, how long that data should be kept, and who decides. It applies to telemetry ORB itself creates. Instrumentation libraries that ORB enables add their own attributes; those are covered under [What this policy does not cover](#what-this-policy-does-not-cover).

Owner: the maintainers group in `.github/CODEOWNERS` (`@finos/open-resource-broker-maintainers`). Changes to the allowlists below go through review by that group.

## Allowed attributes

| Pillar | Attributes ORB sets | Source |
|---|---|---|
| Spans | `request_id`, `machine_id`, `provider_type`, `request_type` | `SPAN_ATTRS` in `orb.domain.base.correlation` |
| Logs (JSON output and OTLP export) | `request_id`, `machine_id`, `provider_type`, `request_type`, plus trace and span ids | `LOG_FIELDS` in `orb.domain.base.correlation` |
| Metrics | `provider_type`, `request_type` | `METRIC_ATTRS` in `orb.domain.base.correlation` |

`provider_type` and `request_type` are small fixed sets (for example `aws` and `acquire` or `return`). `request_id` and `machine_id` are opaque identifiers.

ORB never sets a user id, client address, email, token, query string or template parameter as an attribute on a span, metric or exported log record. The `orb.audit` logger, which carries user ids and client addresses, is not exported over OTLP, and extra record attributes outside the allowlist are removed from exported log records.

## Cardinality rule

A metric label must come from a small, fixed set of values. Identifiers such as `request_id` and `machine_id` are never metric labels, because every new value creates a new time series and the metrics store pays for it. Add a label only by adding it to `METRIC_ATTRS`, with a reviewer from the owner group.

`MetricsEventHandler` builds every attribute dictionary with `metric_attributes()`, which drops any key outside `METRIC_ATTRS`. A test fails if an emit site passes anything else.

## Retention

ORB does not delete telemetry; the backend does. These are starting points to configure there, not enforced limits:

| Signal | Retention |
|---|---|
| Traces | 7 days |
| Logs | 30 days |
| Metrics | 90 days |

## Personal data

Do not add personal data to attributes or to log messages. Request and machine identifiers are opaque and may be logged.

## What this policy does not cover

- **Auto-instrumentation.** The FastAPI, SQLAlchemy and botocore instrumentors set their own span attributes, for example `http.url` (which can include a query string) and `http.client_ip`. These are governed by the instrumentor, not by ORB. Disable an instrumentor with its `instrument_*` option if those attributes are not acceptable for your deployment.
- **Free text in log messages.** The HTTP logging middleware includes the authenticated user name in its message text. Exported log records carry the message as written.
- **Other instruments.** Kubernetes, storage and botocore instruments have their own label sets and are outside `METRIC_ATTRS`, which governs the request instruments of `MetricsEventHandler`.
