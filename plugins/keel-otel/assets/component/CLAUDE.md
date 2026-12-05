# Observability (OpenTelemetry)

<!-- keel:begin otel -->
The project's OpenTelemetry Collector in front of Grafana LGTM (Grafana, Tempo, Loki, Prometheus), run locally in
Docker for development only. Root `CLAUDE.md` owns invariants, workflow and principles. How a Spring Boot component
emits telemetry lives in `keel-spring-boot:observability`.

## What lives here

| Path | Purpose |
|------|---------|
| `docker-compose.yml` | The Collector (pinned contrib tag, OTLP ports) and `otel-lgtm` (pinned tag, Grafana port, one-day retention); `lgtm`'s health check gates `../dev.sh up` on the Collector's health |
| `collector.yaml` | **The pipeline, as code**: receivers, `memory_limiter` first, `resource_detection`, `redaction`, `batch`, the exporter to the backend; Keel blocks hold the generated infrastructure receivers |
| `grafana/dashboards/` | Provisioned dashboards: RED per service (`service.name` variable) and the Collector |
| `grafana/alerting/` | Provisioned alert rules: multi-window burn rates on the availability and latency SLOs, each with a `runbook_url` |
| `runbooks/` | One runbook per alert, `<alert uid>.md`, linked from the rule |
| `README.md` | Ports (loopback only), Grafana, where each signal is, how to add a dashboard or an alert |

The SLO and dashboard list is project-owned: it sits below, outside this block.

## Guardrails

1. Apps send OTLP to the Collector only, never to a backend; swapping the backend changes `exporters` here, nothing else.
2. `memory_limiter` is first in every pipeline and `batch` last; the `health_check` extension stays on.
3. The Collector's `redaction` is a backstop: apps redact first. Never widen it to let PII or secrets through.
4. Semantic-convention names and units; no unbounded values or user ids as metric attributes.
5. Dashboards and alerts are files here, provisioned at start; every alert links its runbook in `runbooks/`.
6. Host ports bind 127.0.0.1 only: Grafana here has no login and makes every visitor Admin.
7. Images stay pinned to exact tags; development only, short retention.

## Rules: loaded as skills

| Need | Skill |
|------|-------|
| Pipeline, signals, naming, propagation, sampling, cardinality, logs, privacy | `keel-otel:telemetry` |
| RED/USE dashboards, SLOs, burn-rate alerts, runbooks, provisioning | `keel-otel:dashboards-and-alerts` |

## Commands

| Task | Command |
|------|---------|
| Run with the app | `../dev.sh up` |
| Telemetry only | `docker compose up -d --wait` |
| Validate `collector.yaml` | see `README.md` (`otelcol-contrib validate` in the pinned image) |
<!-- keel:end otel -->

## SLOs and dashboards

Keep this table current as services, SLOs and dashboards are added.

| Service | SLO | Dashboard | Alerts |
|---------|-----|-----------|--------|
| (every service) | 99.5% of requests without a 5xx, 30 days (example) | RED: requests, errors, duration | `availability-fast-burn`, `availability-slow-burn` |
| (every service) | 99% of requests within 0.5 s, 30 days (example) | RED: requests, errors, duration | `latency-fast-burn`, `latency-slow-burn` |

## Project notes

<!-- Project-owned: anything specific to this project's telemetry (extra receivers, processors, environments). -->
