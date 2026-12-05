# Availability SLO slow burn

Alert `availability-slow-burn` in `grafana/alerting/burn-rate.yaml`. The 5xx ratio is over 6x the budget rate over both
the last 6 hours and the last 30 minutes: about 5% of the budget gone in 6 hours. Not urgent, but the budget runs out
within days. Severity: ticket.

## What to do

1. On the RED dashboard, find the routes with a steady 5xx share and when it started.
2. Look for a pattern in their traces and logs (one dependency, one input shape, one deployment).
3. Open a change to fix it; if the SLO itself is wrong, change it in `grafana/alerting/` and the SLO table in
   `CLAUDE.md`.

## Notes

<!-- Project-owned: what caused it last time, and what fixed it. -->
