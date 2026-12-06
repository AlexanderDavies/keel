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
| Grafana | <http://localhost:{{port_grafana}}>: no login, every visitor is Admin, so its port (like the OTLP ports) is bound to 127.0.0.1 only |
| Traces | Grafana → Explore → Tempo; search by `service.name` (the component folder) |
| Logs | Grafana → Explore → Loki; `{service_name="<folder>"}`, linked to traces by `trace_id` |
| Metrics | Grafana → Explore → Prometheus; labels `service_name` and `service_namespace` (`{{app_name}}`) |
| Dashboards | Grafana → Dashboards → `{{app_name}}`: "RED: requests, errors, duration" and "Collector" |
| Alert rules | Grafana → Alerting → Alert rules → `{{app_name}}` |

Apps send to the Collector only; it is the one place that knows the backend. `collector.yaml` processes every signal
with `memory_limiter`, `resource_detection`, `redaction` (emails, bearer tokens and card numbers masked by value,
secret-named keys masked) and `batch`. Infrastructure components recorded as clients (`keel wiring record`) get a
generated receiver, such as Postgres through its `_monitor` role or Kafka through its Collector listener, in the Keel
blocks of `collector.yaml`. A Kafka client also gets consumer-lag and dead-letter alerts in the Keel block of
`grafana/alerting/infra.yaml`, each linking its runbook in the Kafka folder (`runbooks/consumer-lag.md`,
`runbooks/dead-letters.md`).

Retention is short on purpose: one day in Prometheus, Tempo and Loki, and the data lives in the container, so
`../dev.sh down` removes it.

## Adding a dashboard or an alert

Dashboards and alert rules are code, provisioned when Grafana starts:

1. Build the dashboard in Grafana, then Share → Export → "Export for sharing externally" off, and save the JSON in
   `grafana/dashboards/<name>.json` (a unique `uid`, datasource uid `prometheus`, `tempo` or `loki`).
2. Alert rules go in `grafana/alerting/*.yaml` (Grafana's file provisioning format), each with a `runbook_url`
   annotation pointing at its runbook in `runbooks/<alert uid>.md`. Keel regenerates the block of
   `grafana/alerting/infra.yaml`, so put your own rules in another file.
3. Restart: `docker compose restart lgtm`, or `../dev.sh down && ../dev.sh up`.

Grafana does not save UI edits to provisioned dashboards; change the file.

## Runbooks

The example SLOs, per service over 30 days: availability, 99.5% of requests answer without a 5xx; latency, 99% of
requests answer within 0.5 s. Each has a fast-burn (page) and a slow-burn (ticket) multi-window alert, and each alert's
`runbook_url` points at its runbook here:

| Alert | Runbook |
|-------|---------|
| Availability SLO fast burn | [runbooks/availability-fast-burn.md](runbooks/availability-fast-burn.md) |
| Availability SLO slow burn | [runbooks/availability-slow-burn.md](runbooks/availability-slow-burn.md) |
| Latency SLO fast burn | [runbooks/latency-fast-burn.md](runbooks/latency-fast-burn.md) |
| Latency SLO slow burn | [runbooks/latency-slow-burn.md](runbooks/latency-slow-burn.md) |
