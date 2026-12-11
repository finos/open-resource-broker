# OrbRequestFailureBurnRateFast

Provisioning requests are failing fast enough to use the 28-day error budget in
about two days. The alert is critical.

## Check

1. Open the "ORB requests and provisioning" dashboard. Find the provider type with
   failed requests.
2. List recent failures: `orb requests list --status failed` and
   `orb requests status <request_id>` for one of them. The status shows the error.
3. Follow one request through logs and traces: `orb requests correlation <request_id>`
   when a telemetry backend is configured. Otherwise filter your logs by `request_id`.
4. Check the provider side: quotas, capacity, credentials, and the provider's own
   status page.

## Act

- A provider outage or quota limit: stop new load or switch to another provider.
- A bad template: fix or disable the template the failing requests use.
- A bad release: roll back the deployment.

The alert clears when the error ratio is under the threshold for both windows.
