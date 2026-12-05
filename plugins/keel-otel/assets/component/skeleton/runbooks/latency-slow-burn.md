# Latency SLO slow burn

Alert `latency-slow-burn` in `grafana/alerting/burn-rate.yaml`. The share of requests slower than 0.5 s is over 6x the
budget rate over both the last 6 hours and the last 30 minutes: about 5% of the budget gone in 6 hours. Severity:
ticket.

## What to do

1. On the RED dashboard, find the routes whose p95 crept up and when it started.
2. Compare slow and fast traces of the same route: a missing index, a growing table, a chatty call.
3. Open a change to fix it; if the SLO itself is wrong, change it in `grafana/alerting/` and the SLO table in
   `CLAUDE.md`.

## Notes

<!-- Project-owned: what caused it last time, and what fixed it. -->
