# keel-otel

Keel stack plugin for local OpenTelemetry in `obs/` (or another folder you choose): the project's own Collector
(`collector.yaml`, committed) in front of Grafana LGTM, with dashboards and alert rules as code. It depends on
`keel-core`.

## What it provides

| Kind | Name | Purpose |
|------|------|---------|
| Assets | `assets/component/` | What `keel add-component` writes: `docker-compose.yml`, `collector.yaml`, Grafana dashboards and alert rules, `CLAUDE.md`, rules, CI job, `dev.sh` entry |
| Assets | `assets/component/receivers/` | Receiver templates for infrastructure clients (Postgres), rendered into `collector.yaml` by `keel wiring record` |
| Skill | `telemetry` | Names, units and cardinality for traces, metrics and logs; context propagation; changing the Collector pipeline |
| Skill | `dashboards-and-alerts` | Dashboards, SLOs, burn-rate alerts and runbooks as code |
| Skill | `scaffold` | User-run (`/keel-otel:scaffold <folder>`): adds the OpenTelemetry component, commits and checkpoints |
| Skill | `refresh` | Run by `/keel-core:upgrade`: refreshes each OpenTelemetry component's Keel blocks |
| Agent | `reviewer` | Stack review of an OpenTelemetry component and the telemetry the other components emit |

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
- Provisioned Grafana dashboards (RED per service, the Collector) and four multi-window burn-rate alerts, fast and
  slow for availability and for latency (99% of requests within 0.5 s), each linking its runbook at
  `obs/runbooks/<alert>.md`. The latency alert needs the 500ms SLO bucket kept in the server's `application.yml`, and
  it only sees servers wired through `wire-otel`.
- Traces are reached by Tempo search: Micrometer's OTLP registry does not emit exemplars, so metrics do not link to
  traces.
- Host ports bound to 127.0.0.1 only (Grafana in `otel-lgtm` has no login and makes every visitor Admin).
- One-day retention in Prometheus, Tempo and Loki; data lives in the container and goes on `dev.sh down`.
- `dev.sh up` waits until the Collector's health check and Grafana answer (the `lgtm` service's health check probes
  both, since the Collector image has no shell).
- A CI job that runs `otelcol-contrib validate` on `collector.yaml` in the pinned image.

## Wiring

`obs` is shared, so wiring it records many clients rather than one partner: `keel wiring record obs --all`,
`keel wiring record <client> --to obs` or `keel wiring record obs --none`. `/keel-core:add-component` asks it as
**Wire all components**, **Choose components** (at most four; type more folders) or **Just the component**, and, for
a component added after `obs`, **Send telemetry to `obs`** or **Not now** (which records nothing). Recording a client
rewrites only the Keel blocks `otel-receivers` and `otel-pipelines` in `obs/collector.yaml`; `keel upgrade` and
`/keel-otel:refresh` rewrite all of the component's Keel blocks. A Spring Boot server is wired with
`keel-spring-boot:wire-otel`; a Postgres component added before it had the monitor role is refused with a message.
Existing projects are asked nothing until they add `obs`.

To install it by hand:

```
/plugin install keel-otel --marketplace AlexanderDavies/keel
```
