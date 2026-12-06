---
name: dashboards-and-alerts
description: Use when adding or changing dashboards, SLOs, alert rules or runbooks for a Keel project's services and infrastructure in its keel-otel component.
---

# OpenTelemetry — dashboards and alerts

> Emitting the signals these read (names, units, cardinality): `keel-otel:telemetry`. Paths below are in the
> `keel-otel` component (`obs/` by default); its `README.md` has the Grafana URL.

## What the component ships

| File | What it is |
|------|------------|
| `grafana/dashboards/red.json` | "RED: requests, errors, duration" (`uid: keel-red`): a `service` variable over the Prometheus label `service_name`; request rate by `http.route`, 5xx ratio, p50/p95/p99 duration, p95 by route |
| `grafana/dashboards/collector.json` | The Collector itself: accepted, refused, sent and failed spans, metric points and log records; exporter queue size against capacity; memory |
| `grafana/dashboards/dashboards.yaml` | The provider: every JSON in the folder, in a Grafana folder named after the app, `allowUiUpdates: false` |
| `grafana/alerting/burn-rate.yaml` | Four multi-window burn-rate rules on two example SLOs (below) |
| `runbooks/<alert uid>.md` | One runbook per alert rule |

Every query selects on `service_namespace="<app>"` and, per service, `service_name` (the component folder). The
server metric is the semantic-convention `http.server.request.duration`, queried as
`http_server_request_duration_seconds`. The Collector reports itself as `service_name="collector"`.

## 1. RED for services, USE for resources

- **RED per service** (Rate, Errors, Duration), from the server's duration histogram:
  ```promql
  sum by (http_route) (rate(http_server_request_duration_seconds_count{service_namespace="<app>", service_name="$service"}[$__rate_interval]))
  sum(rate(http_server_request_duration_seconds_count{service_namespace="<app>", service_name="$service", http_response_status_code=~"5.."}[$__rate_interval]))
    / sum(rate(http_server_request_duration_seconds_count{service_namespace="<app>", service_name="$service"}[$__rate_interval]))
  histogram_quantile(0.95, sum by (le) (rate(http_server_request_duration_seconds_bucket{service_namespace="<app>", service_name="$service"}[$__rate_interval])))
  ```
  Errors are 5xx (the service's fault); 4xx are the caller's and stay out of availability. Duration is a quantile from
  histogram buckets, never an average.
- **USE per resource** (Utilisation, Saturation, Errors): connection pools (active against max, pending), the
  database through its Collector receiver (`postgresql_backends`, commits and rollbacks, deadlocks), JVM memory and
  GC, the Collector (queue size against capacity, refused data). Saturation leads: it rises before errors do.
- One RED dashboard covers every service through the `service` variable. Add a service's own dashboard only for its
  business metrics (orders placed, payments failed), next to RED, not instead of it.

## 2. Dashboards as code

1. Build or change the dashboard in Grafana (Explore helps), then Share → Export with "Export for sharing
   externally" off, and save the JSON as `grafana/dashboards/<name>.json`.
2. Give it a unique `uid`; datasources by uid: `prometheus`, `tempo`, `loki`. Select by `service_namespace` and a
   `service` variable on `service_name`, never by a hard-coded host or instance.
3. `docker compose restart lgtm` (or `../dev.sh down && ../dev.sh up`); Grafana provisions it at startup.
4. Grafana does not save UI edits to a provisioned dashboard: the file is the source. Add it to the SLOs and
   dashboards table in the component's `CLAUDE.md`.

## 3. SLOs

- Each critical user journey has an SLO, decided in the spec that ships the journey and listed in the component's
  `CLAUDE.md`: an SLI (good events / all events), a target and a 30-day window. Error budget = 1 − target.
- The examples, per service over 30 days:

  | SLO | SLI | Budget |
  |-----|-----|--------|
  | Availability: 99.5% of requests answer without a 5xx | non-5xx / all requests | 0.005 |
  | Latency: 99% of requests answer within 0.5 s | requests in the `le="0.5"` bucket / all requests | 0.01 |

- A latency threshold must be a bucket boundary, or the SLI is an estimate. The server exports the semantic-convention
  advisory buckets (0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1, 2.5, 5, 7.5, 10 s), so 0.5 s is exact.
  A threshold off that list needs explicit buckets in the server first.

## 4. Burn-rate alerts

An SLO's **burn rate** = the bad-event ratio over a window ÷ the error budget; 1 spends the budget exactly in 30
days. Alert on the rate the budget is spent, never on a raw threshold. Each rule is **multi-window**: it fires only when the long
window (the burn matters) **and** the short window (it is still happening) both exceed the factor:

| Rule | Long window | Short window | Factor | Budget spent | Severity |
|------|-------------|--------------|--------|--------------|----------|
| `<slo>-fast-burn` | 1h | 5m | 14.4 | 2% in 1 h | `page` |
| `<slo>-slow-burn` | 6h | 30m | 6 | 5% in 6 h | `ticket` |

The availability ratio, per service:

```promql
(
  sum by (service_name) (rate(http_server_request_duration_seconds_count{service_namespace="<app>", http_response_status_code=~"5.."}[1h]))
  / sum by (service_name) (rate(http_server_request_duration_seconds_count{service_namespace="<app>"}[1h]))
) / 0.005 > 14.4
and
( …the same over [5m]… ) / 0.005 > 14.4
```

Latency uses `1 - (rate of the le="0.5" bucket / rate of _count)` and the budget 0.01.

- Copy a rule in `burn-rate.yaml` for a new SLO: a new `uid`, `labels` (`severity`, `slo`), the annotations
  `summary`, `description` and `runbook_url`. Keep `noDataState: OK` (no traffic burns no budget) and `for: 2m`.
- Alert on symptoms users feel (errors, latency, consumer lag, dead letters, a job not succeeding), not on causes
  such as CPU; causes belong on dashboards.
- `sum by (service_name)` keeps one alert per service; never group by an unbounded label.

## 5. Runbooks

- **Every alert links a runbook:** `runbook_url: <component>/runbooks/<alert uid>.md`, and the file exists in the same
  commit as the rule. The README's runbook table lists it. The path is a repository path, so Grafana shows a link
  that goes nowhere; a team with a repository browser URL can prefix it (`https://…/blob/main/<component>/…`).
- A runbook says what fired and why it matters (the SLO, the budget spent), what to do (the dashboard panel to open,
  a Tempo search on `service.name`, `http.route` and the time window for a slow or failed trace, the logs by `trace_id`, how to mitigate: roll back, scale, shed load), and ends
  in a project-owned `## Notes` section for what caused it last time.

## Before you finish

1. `docker compose restart lgtm`; the dashboard opens and its panels show data after a few requests.
2. Grafana → Alerting → Alert rules → the app's folder lists every rule without an error state.
3. Every `runbook_url` names a file that exists; the component's `CLAUDE.md` SLO table matches the rules.
