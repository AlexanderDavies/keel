# keel-otel

Keel stack plugin for local OpenTelemetry in `obs/` (or another folder you choose): the project's own Collector
(`collector.yaml`, committed) in front of Grafana LGTM, with dashboards and alert rules as code. It depends on
`keel-core`.

## What it provides

| Kind | Name | Purpose |
|------|------|---------|
| Assets | `assets/component/` | What `keel add-component` writes: `docker-compose.yml`, `collector.yaml`, Grafana dashboards and alert rules, `CLAUDE.md`, rules, CI job, `dev.sh` entry |
| Assets | `assets/component/receivers/` | Receiver templates for infrastructure clients (Postgres, Kafka, Keycloak), rendered into `collector.yaml` by `keel wiring record` |
| Assets | `assets/component/alerts/` | Alert templates for infrastructure clients (Kafka, Keycloak), rendered into `grafana/alerting/infra.yaml` by `keel wiring record` |
| Skill | `telemetry` | Names, units and cardinality for traces, metrics and logs; context propagation; changing the Collector pipeline |
| Skill | `dashboards-and-alerts` | Dashboards, SLOs, burn-rate alerts and runbooks as code |
| Skill | `scaffold` | User-run (`/keel-otel:scaffold <folder>`): adds the OpenTelemetry component, commits and checkpoints |
| Skill | `refresh` | Run by `/keel-core:upgrade`: refreshes each OpenTelemetry component's Keel blocks |
| Agent | `reviewer` | Stack review of an OpenTelemetry component and the telemetry the other components emit |

## What the assets set up

- `otel/opentelemetry-collector-contrib` and `grafana/otel-lgtm`, each pinned to an exact tag. Host ports allocated
  per project: OTLP gRPC 4317, OTLP HTTP 4318, Grafana 3000 (the next one when this project's `ports` already records
  it). Keel does not probe the machine, so a second Keel project gets the same defaults: see Moving an `obs` port.
- Apps reach only the Collector; the backend's OTLP ports stay inside the compose project.
- `collector.yaml`: OTLP in; `memory_limiter` first, `resource_detection`, `redaction` (emails, bearer tokens, JWTs,
  tokens and API keys in query strings, and card numbers by value; secret-named keys including header attributes),
  `batch`; OTLP out to the backend; the
  `health_check` extension.
- `obs` is a shared component: other components are recorded as its clients (`project.json` `shared`). Each
  infrastructure client gets a generated receiver (Postgres through its `pg_monitor`-only `_monitor` role; Kafka's
  `kafka_metrics` receiver, broker, topic and consumer-group metrics through the broker's Collector listener) and a
  `metrics/infra` pipeline, inside Keel blocks of `collector.yaml`.
- A Kafka client also gets two Grafana alerts in the Keel block of `grafana/alerting/infra.yaml`: consumer lag above
  1000 for 10 minutes, and any dead-letter (`.dlq`) topic receiving messages. Each links its runbook in the Kafka
  component (`<kafka folder>/runbooks/consumer-lag.md`, `dead-letters.md`). With no such client the block is
  `groups: []`.
- A Keycloak (`iam`) client gets a `prometheus/<iam folder>` receiver scraping the realm's management port at
  `/metrics` every 15 s, and two alerts in the same block: more than 20 failed sign-ins (`keycloak_user_events_total`,
  `event="login"` with an error) in 10 minutes, and any account lockout (`user_disabled_by_*_lockout`) in 10
  minutes. Each links its runbook in the Keycloak component (`<iam folder>/runbooks/failed-logins.md`,
  `lockouts.md`).
- Provisioned Grafana dashboards (RED per service, the Collector) and four multi-window burn-rate alerts, fast and
  slow for availability and for latency (99% of requests within 0.5 s), each linking its runbook at
  `obs/runbooks/<alert>.md`. Those `runbook_url` values are repository paths, not web links: Grafana shows them as
  links that go nowhere. A team with a repository browser URL can prefix it (for example
  `https://github.com/<org>/<repo>/blob/main/obs/runbooks/<alert>.md`). The latency alert needs the 500ms SLO bucket kept in the server's `application.yml`, and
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
rewrites only the Keel blocks `otel-receivers` and `otel-pipelines` in `obs/collector.yaml` and `otel-infra-alerts` in
`obs/grafana/alerting/infra.yaml`; `keel upgrade` and
`/keel-otel:refresh` rewrite all of the component's Keel blocks. A Spring Boot server is wired with
`keel-spring-boot:wire-otel`; a Postgres component whose `roles.monitor` is not recorded is refused with a message
(`keel upgrade` fills it in; the role itself exists once the development volume is recreated).
Existing projects are asked nothing until they add `obs`. A Kafka or Keycloak component is a client of `obs`
(`keel wiring record kafka --to obs`, or the reverse order); it needs no monitor role. `keel wiring record obs --all`
records only non-shared clients, never Kafka: when `obs` is added after Kafka, `add-component` asks
**Send `kafka` telemetry to `obs`** / **Not now** as a separate question.

An `obs` folder made during development, before Kafka support, lacks `grafana/alerting/infra.yaml`: copy this
plugin's `assets/component/skeleton/grafana/alerting/infra.yaml` to `<folder>/grafana/alerting/infra.yaml` as it is,
then run `keel upgrade`, which renders its Keel block. Until then `keel upgrade` and `keel wiring record` report
`missing file <folder>/grafana/alerting/infra.yaml` (for example `missing file obs/grafana/alerting/infra.yaml`) and
render everything else.

## Moving an `obs` port

Ports are allocated per project, so two Keel projects on one machine can both want 4317, 4318 or 3000. To move one
(say OTLP HTTP to 4328) in one of them:

1. Change `ports.obs.otlp_http` in `.keel/project.json`.
2. Change the rendered host port in `obs/docker-compose.yml` (`"127.0.0.1:4328:4318"`; the container port stays).
3. For OTLP HTTP, change the endpoint default in each wired server's `application.yml`
   (`${OTEL_EXPORTER_OTLP_ENDPOINT:${OTLP_HTTP_URL:http://localhost:4328}}`, in all three endpoints). For Grafana,
   the `CLAUDE.md` notes that name its URL.

Then `../dev.sh down && ../dev.sh up`.

## Open risk: Linux

On Linux the Collector reaches a Postgres client through `host.docker.internal`, mapped to `host-gateway`. That works
only because keel-postgres publishes its port on all interfaces, not just 127.0.0.1. It is untested on Linux, and
Keel's CI does not run, so nothing checks it.

Kafka and Keycloak do not work there yet. Keycloak publishes its management port (9180 by default) on 127.0.0.1 only, so
the `prometheus/<iam folder>` scrape fails and its two alerts have no data (OK, so they stay silent). Kafka: keel-kafka publishes its Collector port (9094 by default) on 127.0.0.1 only, so on
Linux the Collector cannot reach it through `host-gateway`. The `kafka_metrics` scrapes fail, and the consumer-lag
and dead-letter alerts have no data; their no-data state is OK, so they stay silent rather than firing.

To install it by hand:

```
/plugin install keel-otel --marketplace AlexanderDavies/keel
```
