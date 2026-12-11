# OrbProvisioningLatencyHigh

The 95th percentile of provisioning duration is above 600 seconds for 15 minutes.

## Check

1. Open the "ORB requests and provisioning" dashboard. Compare the p50 and p95
   lines per provider type.
2. List slow requests with `orb requests list --status running` and read their
   status. A request that waits for capacity shows partial fulfilment.
3. Check the provider for capacity shortages, throttling or slow image pulls.
4. Check the ORB pods for CPU or memory pressure that slows polling.

## Act

- Capacity shortage: use more instance types or regions in the template.
- Provider throttling: reduce the request rate.
- Slow instance start: shorten the image or boot time.
