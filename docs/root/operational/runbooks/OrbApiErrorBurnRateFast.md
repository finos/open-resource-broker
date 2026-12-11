# OrbApiErrorBurnRateFast

The ORB API is returning 5xx responses fast enough to use the 28-day error budget
in about two days. The alert is critical.

## Check

1. Open the "ORB API" dashboard. Find the routes with 5xx responses.
2. Check pod health: `kubectl get pods`, `kubectl logs deploy/orb`, and the
   `/orb/readyz` endpoint.
3. Read error logs around the first failure. Take a `request_id` from a failing
   response header and filter logs by it.
4. Check the storage backend and the provider credentials. A failing dependency
   shows up as 5xx on every route that uses it.

## Act

- Restart or roll back the deployment when a release caused the errors.
- Restore the storage backend when it is down.
- Scale out when pods are saturated.
