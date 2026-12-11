# OrbRequestFailureBurnRateSlow

Provisioning requests are failing steadily and are using the 28-day error budget
faster than planned. The alert is a warning.

## Check

1. Open the "ORB requests and provisioning" dashboard and compare failed against
   completed requests per provider type over the last 6 hours.
2. Look for one template, one region or one provider behind most failures with
   `orb requests list --status failed`.
3. Read the error on a few failed requests with `orb requests status <request_id>`.

## Act

Raise a ticket for the owner of the failing template or provider. If the failure
rate grows, `OrbRequestFailureBurnRateFast` fires and
[its runbook](OrbRequestFailureBurnRateFast.md) applies.
