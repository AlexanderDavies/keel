# {{component}}

Local OpenTelemetry for {{AppName}}, scaffolded by Keel (`keel-otel`): the project's own Collector in front of
Grafana LGTM (Grafana, Tempo, Loki, Prometheus). Development only. See `CLAUDE.md` for the rules and the skills that
carry them.

| Task | Command |
|------|---------|
| Start with the rest of the app | `../dev.sh up` (from the repo root) |
| Telemetry only | `docker compose up -d --wait` here |
| Check the Collector config | `docker run --rm -v "$PWD/collector.yaml:/etc/otelcol-contrib/collector.yaml:ro" otel/opentelemetry-collector-contrib:0.166.0 validate --config=/etc/otelcol-contrib/collector.yaml` |
| Stop (drops all telemetry) | `../dev.sh down` |

`../dev.sh up` returns once the Collector's health check and Grafana both answer.

## Where things are

| What | Where |
|------|-------|
| OTLP for apps (the Collector) | gRPC `localhost:{{port_otlp_grpc}}`, HTTP `http://localhost:{{port_otlp_http}}` |
| Grafana | <http://localhost:{{port_grafana}}> (anonymous admin, local only) |
| Traces | Grafana → Explore → Tempo; search by `service.name` (the component folder) |
| Logs | Grafana → Explore → Loki; `{service_name="<folder>"}`, linked to traces by `trace_id` |
| Metrics | Grafana → Explore → Prometheus; labels `service_name` and `service_namespace` (`{{app_name}}`) |
| Dashboards | Grafana → Dashboards → `{{app_name}}`: "RED: requests, errors, duration" and "Collector" |
| Alert rules | Grafana → Alerting → Alert rules → `{{app_name}}` |

Apps send to the Collector only; it is the one place that knows the backend. `collector.yaml` processes every signal
with `memory_limiter`, `resource_detection`, `redaction` (emails, bearer tokens and card numbers masked by value,
secret-named keys masked) and `batch`. Infrastructure components recorded as clients (`keel wiring record`) get a
generated receiver, such as Postgres through its `_monitor` role, in the Keel blocks of `collector.yaml`.

Retention is short on purpose: one day in Prometheus, Tempo and Loki, and the data lives in the container, so
`../dev.sh down` removes it.

## Adding a dashboard or an alert

Dashboards and alert rules are code, provisioned when Grafana starts:

1. Build the dashboard in Grafana, then Share → Export → "Export for sharing externally" off, and save the JSON in
   `grafana/dashboards/<name>.json` (a unique `uid`, datasource uid `prometheus`, `tempo` or `loki`).
2. Alert rules go in `grafana/alerting/*.yaml` (Grafana's file provisioning format), each with a `runbook_url`
   annotation pointing at a runbook section below or in `docs/runbooks/`.
3. Restart: `docker compose restart lgtm`, or `../dev.sh down && ../dev.sh up`.

Grafana does not save UI edits to provisioned dashboards; change the file.

## Runbooks

The example SLO: 99.5% of a service's requests answer without a 5xx over 30 days (error budget 0.5%). Both alerts
are multi-window burn-rate alerts on the 5xx ratio of `http.server.request.duration`.

<a id="availability-fast-burn"></a>

### Availability SLO fast burn

Over 14.4x the budget rate over both the last hour and the last 5 minutes: about 2% of the month's budget gone in an
hour, and still happening.

1. Open the RED dashboard for the service in the alert's `service_name` label: which routes return 5xx, since when.
2. From the error ratio panel, follow an exemplar or search Tempo for the service with `status=error` to find a
   failing trace; its logs are linked by `trace_id`.
3. Check what the service depends on (database, other services) and recent changes; fix forward or roll back.

<a id="availability-slow-burn"></a>

### Availability SLO slow burn

Over 6x the budget rate over both the last 6 hours and the last 30 minutes: about 5% of the budget gone in 6 hours.
Not urgent, but the budget runs out within days.

1. On the RED dashboard, find the routes with a steady 5xx share and when it started.
2. Look for a pattern in their traces and logs (one dependency, one input shape, one deployment).
3. Open a change to fix it; note the decision in the project's `CLAUDE.md` SLO table if the SLO itself is wrong.
