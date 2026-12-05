# Latency SLO fast burn

Alert `latency-fast-burn` in `grafana/alerting/burn-rate.yaml`. The share of requests slower than 0.5 s is over 14.4x
the budget rate over both the last hour and the last 5 minutes: about 2% of the month's error budget (99% of requests
within 0.5 s) gone in an hour. Severity: page.

## What to do

1. Open the RED dashboard for the service in the alert's `service_name` label: "p95 duration by route" shows which
   routes are slow.
2. In Grafana → Explore → Tempo, search by the service's `service.name` and the slow route's `http.route`
   over the alert's time window, sorted by duration; open a slow trace and find the span that takes the time (a
   query, a call to another service, a lock).
3. Check the database's metrics (`postgresql_*`) and recent changes; fix forward or roll back.

## Notes

<!-- Project-owned: what caused it last time, and what fixed it. -->
