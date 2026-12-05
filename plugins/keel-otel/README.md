# keel-otel

Keel stack plugin for local OpenTelemetry in `obs/` (or another folder you choose): the project's own Collector
(`collector.yaml`, committed) in front of Grafana LGTM, with dashboards and alert rules as code. It depends on
`keel-core`.

## What it provides

| Kind | Name | Purpose |
|------|------|---------|
| Assets | `assets/component/` | What `keel add-component` writes: `docker-compose.yml`, `collector.yaml`, Grafana dashboards and alert rules, `CLAUDE.md`, rules, CI job, `dev.sh` entry |
| Assets | `assets/component/receivers/` | Receiver templates for infrastructure clients (Postgres), rendered into `collector.yaml` by `keel wiring record` |

## What the assets set up

- `otel/opentelemetry-collector-contrib` and `grafana/otel-lgtm`, each pinned to an exact tag. Host ports allocated
  per folder: OTLP gRPC 4317, OTLP HTTP 4318, Grafana 3000 (next free when taken).
- Apps reach only the Collector; the backend's OTLP ports stay inside the compose project.
- `collector.yaml`: OTLP in; `memory_limiter` first, `resource_detection`, `redaction` (emails, bearer tokens and card
  numbers by value, secret-named keys including header attributes), `batch`; OTLP out to the backend; the
  `health_check` extension.
- `obs` is a shared component: other components are recorded as its clients (`project.json` `shared`). Each
  infrastructure client gets a generated receiver (Postgres through its `pg_monitor`-only `_monitor` role) and a
  `metrics/infra` pipeline, inside Keel blocks of `collector.yaml`.
- Provisioned Grafana dashboards (RED per service, the Collector) and multi-window burn-rate alerts on example
  availability and latency SLOs, each linking its runbook in `obs/runbooks/`.
- Host ports bound to 127.0.0.1 only (Grafana in `otel-lgtm` has no login and makes every visitor Admin).
- One-day retention in Prometheus, Tempo and Loki; data lives in the container and goes on `dev.sh down`.
- `dev.sh up` waits until the Collector's health check and Grafana answer (the `lgtm` service's health check probes
  both, since the Collector image has no shell).
- A CI job that runs `otelcol-contrib validate` on `collector.yaml` in the pinned image.

To install it by hand:

```
/plugin install keel-otel --marketplace AlexanderDavies/keel
```
