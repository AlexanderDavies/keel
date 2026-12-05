# Availability SLO fast burn

Alert `availability-fast-burn` in `grafana/alerting/burn-rate.yaml`. The 5xx ratio is over 14.4x the budget rate over
both the last hour and the last 5 minutes: about 2% of the month's error budget (99.5% of requests without a 5xx) gone
in an hour, and still happening. Severity: page.

## What to do

1. Open the RED dashboard for the service in the alert's `service_name` label: which routes return 5xx, since when.
2. From the error ratio panel, search Tempo for the service with `status=error` to find a failing trace; its logs are
   linked by `trace_id`.
3. Check what the service depends on (database, other services) and recent changes; fix forward or roll back.

## Notes

<!-- Project-owned: what caused it last time, and what fixed it. -->
