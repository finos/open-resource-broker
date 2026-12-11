# OrbApiErrorBurnRateSlow

The ORB API is returning 5xx responses steadily and is using the 28-day error
budget faster than planned. The alert is a warning.

## Check

1. Open the "ORB API" dashboard and find the routes with the most 5xx responses
   over the last 6 hours.
2. Search the logs for errors on those routes and group them by message.
3. Check whether the errors began with a deployment or a configuration change.

## Act

Raise a ticket for the owner. If the error rate grows,
`OrbApiErrorBurnRateFast` fires and [its runbook](OrbApiErrorBurnRateFast.md) applies.
