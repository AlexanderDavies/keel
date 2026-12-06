# Slice 3, part 2: keel-otel and shared wiring — Design

- **Date:** 2026-12-06
- **Status:** Built
- **Builds on:** `main` at 90012bd (Slice 3 part 1: component foundation and `keel-postgres`),
  `docs/design/2026-12-05-slice-3-foundation-and-postgres-design.md`
- **Source material:** the Spring Boot `observability` skill and skeleton (OTLP export already in place); the Templates
  repo's `obs/` is an empty `dashboards/` folder, so most of this is new

## Why

Slice 3 adds the infrastructure the Spring Boot server runs against, one plugin at a time. OpenTelemetry comes first
of the remaining three (then Kafka, then Keycloak). The server already sends metrics, traces and logs over OTLP to
`localhost:4318` and expects an `obs/` component from `keel-otel` to receive them; today nothing does. `keel-otel`
supplies that local backend, the practices that hold across projects and languages, and the wiring that tells each
component where to send its telemetry and under which name.

Unlike a database, the observability backend is shared: every service and every piece of infrastructure in the
project reports to one `obs`. The part 1 foundation wires one server to one database. This design adds shared wiring,
which Kafka will also need (many services, one broker).

## Goals

1. **`keel-otel`** adds an `obs` component: a local OpenTelemetry Collector in front of a local backend for traces,
   metrics, logs and dashboards, started by `../dev.sh up`.
2. **Shared wiring.** A shared component has many clients. Adding `obs` asks once whether to wire every existing
   component or just add the component; adding a component later asks whether it sends telemetry to `obs`. The answer
   is recorded and Keel follows it.
3. **Every service is told apart.** Each wired service reports under its own `service.name` (its component folder),
   so `api` and `worker` are separate services in the backend.
4. **Infrastructure is observed too.** A wired Postgres component's metrics reach the backend through a Collector
   receiver that Keel generates from the recorded wiring.
5. **Proof, not assumption.** Wiring a Spring Boot component adds a test that sends a request and finds its trace and
   metric in the real backend.
6. **The 20 practices** below are taught, applied by the wiring, and checked by a reviewer.
7. **Nothing changes for existing projects** beyond what `keel upgrade` refreshes; a project without `obs` is asked
   nothing.

## Non-goals

- Production telemetry deployment (Collector as gateway or agent, a hosted backend, retention policies). The Collector
  config is production-shaped, but only the local stack is set up.
- Continuous profiling (Pyroscope); goes in the framework design's "Later" table.
- Kafka and Keycloak instrumentation beyond what their own slices add (context propagation over Kafka headers is taught
  here, wired in the Kafka slice).
- Several `obs` components in one project.

## Anti-goals

| Failure | Guardrail |
|---------|-----------|
| Telemetry takes a service down | Exporters stay asynchronous, bounded and fail-open; the existing fail-open check stays; the Collector starts `memory_limiter` first |
| Personal data leaves the app in telemetry | Redaction in the app first (the existing `TelemetryPrivacyIntegrationTest`), and a Collector redaction processor as a second line |
| Metric cardinality explodes | No user ids or unbounded values as metric attributes; the reviewer checks every new metric attribute |
| A backend choice leaks into application code | Apps send OTLP to the Collector only; swapping the backend changes Collector config, not services |
| Keel overwrites what the project wrote | Dashboards, alert rules and project-added Collector config are project-owned; only the receivers Keel generates sit in a Keel-owned block |
| Wiring the user didn't ask for | As part 1: only after the user picks it; "just the component" touches nothing else |

## Decisions — yours

| Decision | Choice |
|----------|--------|
| Order | OpenTelemetry, then Kafka, then Keycloak; release 0.1.2 and Slice 3 together after all three |
| Practices | All 20 below, as proposed |
| Later | Continuous profiling; a production Collector deployment |
| Connecting components to `obs` | **Approach A**, shared wiring (below) |

## Decisions — my calls (check these)

| Decision | Choice | Why |
|----------|--------|-----|
| Local stack shape | Two containers: `otel/opentelemetry-collector-contrib` (the project's Collector, config committed) in front of `grafana/otel-lgtm` (Grafana, Tempo, Loki, Prometheus). Apps reach only the Collector's ports | Practices 2 and 3 need a Collector whose pipeline is code the project owns; `otel-lgtm`'s built-in Collector is not meant to be reconfigured, so it only receives from ours |
| Ports | Collector OTLP gRPC 4317 and HTTP 4318 (what the server already targets), Grafana 3000; allocated like every component's ports, per project: the next one not recorded in this project's `ports` | Matches the existing skeleton default. Allocation does not probe the host, so a second project on the same machine gets the same defaults; moving a port is a documented hand edit (keel-otel README), and probing host ports is in the framework design's Later list |
| `service.name` | The component folder, set by the wire skill through `OTEL_SERVICE_NAME` with the folder as default; `service.namespace` is the app name | Today every service reports the app name, so two services merge into one |
| Where shared clients are recorded | A new `shared` map in `.keel/project.json`: `{"obs": ["api", "orders-db"]}`. The one-to-one `wiring` map is unchanged | Keeps part 1's rules and data intact; one list per shared component is easy to show and refresh |
| How a stack says it is shared | `stack.json` gets `"role": "shared"` for `obs`. A stack with `wires` is a server, as today; anything else is infrastructure | Part 1 treats "has `wires`" as "is a server"; a role field avoids Postgres becoming a server when it gains a client role |
| Who does the client-side work | A client stack that needs code changes declares a skill for the shared kind (`keel-spring-boot` `stack.json` `wires.otel` = `keel-spring-boot:wire-otel`). An infrastructure client needs no code: `keel-otel`'s `stack.json` maps its kind to a receiver template (`receivers.postgres`), rendered by Keel | The change happens where its code lives: the server's build and config, or the Collector's config |
| Postgres monitoring role | `keel-postgres`'s roles script gains `<app_name_sql>_monitor` (`pg_monitor` only, local password); the generated receiver connects as it | Least privilege: the Collector never uses the owner or app role |
| Generated receivers | A Keel-owned block in `obs/collector.yaml` holds one receiver per wired infrastructure client, regenerated by `keel wiring record` and by `/keel-otel:refresh`; the project's own receivers and processors sit outside the block | The receiver list follows the recorded wiring without Claude having to remember; project edits survive upgrades |
| Proof test | `keel-spring-boot:wire-otel` adds an integration test using the Testcontainers Grafana LGTM module: one request, then the trace is found by id in Tempo and `http.server.request.duration` appears in Prometheus, both through their HTTP APIs | Mirrors part 1's `SHOW statement_timeout` check: wiring is proven against the real thing |
| Instrumentation | The existing Micrometer/OTel SDK bridge stays; no Java agent | Practice 15; the skeleton is built on the bridge already |
| Sampling locally | Parent-based, 100% | Practice 8; production ratios are per environment |
| How the Collector reaches infrastructure | Through the host: `host.docker.internal:<the client's allocated port>`, with `extra_hosts: ["host.docker.internal:host-gateway"]` on the Collector so it also works on Linux and in CI | Each component is its own compose project with no shared network; going through the host needs no change to other components' compose files (a shared network would change Postgres now and Kafka later) |
| Where generated receivers plug in | Two Keel-owned blocks in `collector.yaml`: one under `receivers:` defining each client's receiver, one under `service.pipelines:` defining a `metrics/infra` pipeline (`receivers` as a block list) exporting to the backend. With no infrastructure clients both blocks are empty and the pipeline is absent | A receiver does nothing until a pipeline lists it; a separate Keel pipeline keeps the project's own `metrics` pipeline untouched, and block lists fit Keel's whole-line markers |
| Who renders the generated blocks | `keel-core` gains data-driven blocks: a shared stack's `stack.json` names its client templates (`receivers`); one function renders them from `shared` plus each client's facts, called by `keel wiring record`, `/keel-otel:refresh` and `keel upgrade` | One renderer, three callers, so the blocks never disagree; it needs no Docker |
| Endpoint variable | Standard names win: `application.yml` reads `${OTEL_EXPORTER_OTLP_ENDPOINT:${OTLP_HTTP_URL:http://localhost:<port>}}` so the old `OTLP_HTTP_URL` keeps working; the skeleton for new projects and `wire-otel` both use it; the fail-open test keeps passing | Practice 4 without breaking existing projects or tests |
| Monitor role | In `keel-postgres`'s `initdb/01-roles.sql` from the start. `keel-postgres` is unreleased, so no released project has a volume without it; a development volume made before this change is recreated (`../dev.sh down` then remove the volume), as the README says | No grant step at wiring time, no Docker needed to record wiring |
| Proof test path | `wire-otel`'s test sends straight to the LGTM test container (fast, one container). The Collector path, redaction included, is proven by the end-to-end test, which runs the real `obs/` | Keeps the per-server test small; the Collector config is still exercised before release |
| Dashboards | One provisioned RED dashboard with a `service.name` variable, plus one for the Collector; dashboards stay project-owned and wiring writes none | Recording wiring never writes a project file outside a Keel block |

## Approaches considered (connecting components to `obs`)

| Approach | How | Trade-off |
|----------|-----|-----------|
| **A. Shared wiring (chosen)** | Shared components record a client list; the same wiring question flow as part 1; each client stack has a wire skill, and infrastructure clients become generated Collector receivers | Reuses the proven flow; the record keeps receivers and proof tests in step as components come and go. Costs a change to the wiring rules and their tests |
| B. Ambient, no wiring | `obs` is simply present; components already send to `localhost:4318`; the `obs` scaffold reads `project.json` for receivers | No wiring code change, but nothing records who sends where; a database added later needs a manual refresh; per-service names and the proof test would have to land in every server scaffold whether or not `obs` exists |
| C. A Collector beside every service | One Collector container per service | Production-like but heavy locally; dropped |

The user picked A.

## Design

### 1. Shared wiring

- `stack.json` `role`: `"shared"` marks a component many others connect to. Absent means today's rule (with `wires`:
  server; without: infrastructure).
- `.keel/project.json` gains `shared`: shared folder → list of client folders. An empty list means "just the
  component" was chosen; the question is not asked again for existing clients.
- `keel wiring candidates <folder>`:
  - for a shared folder: every existing component whose stack can connect to its kind (a server whose `wires` names
    the kind, or infrastructure whose kind is in the shared stack's `receivers`) and is not yet a client;
  - for any other folder: as today, plus the shared folders it is not yet a client of.
- `keel wiring record <folder> --to <shared>` appends the client; `--to <shared> --all` records every candidate;
  `--none` on a shared folder records the empty list. One-to-one rules apply only to non-shared pairs. Recording an
  infrastructure client re-renders the Collector's generated receivers block.
- The question (in `add-component`):
  - adding `obs` with candidates: **Wire all components** (lists them), **Choose components**, **Just the component**;
  - adding any component when `obs` exists: **Send telemetry to `obs`**, **Not now** (asked alongside any one-to-one
    wiring question, one `AskUserQuestion` call with two questions).
- Order of work after the answer: the scaffold commits the component (as part 1); each chosen server's wire skill
  runs as its own commit; infrastructure clients are covered by the receivers re-render in the same commit as the
  record.
- `keel state` shows `obs/ keel-otel@keel (otel), clients: api, worker, orders-db`, and on each client
  `, telemetry to obs/`.

### 2. keel-otel

Assets (`plugins/keel-otel/assets/component/`), default folder `obs`:

| File | Content |
|------|---------|
| `skeleton/docker-compose.yml` | The Collector (pinned contrib tag, `collector.yaml` mounted, health-check extension, OTLP ports from `stack.json`) and `otel-lgtm` (pinned tag, Grafana port, provisioning folders mounted, OTLP not published to the host); short local retention |
| `skeleton/collector.yaml` | Receivers: OTLP; the Keel-owned generated receivers block. Processors in order: `memory_limiter`, `resourcedetection` (local), `redaction` (deny-list of attribute keys and value patterns: emails, bearer tokens, card numbers), `batch`. Exporters: OTLP to `otel-lgtm`. Extensions: `health_check` |
| `skeleton/grafana/dashboards/` | A RED dashboard per service, templated on `service.name`, plus one for the Collector itself |
| `skeleton/grafana/alerting/` | Example burn-rate alert rules (multi-window) for availability and latency SLOs, each linking `docs/runbooks/<alert>.md` |
| `skeleton/README.md` | `../dev.sh up`; Grafana URL; where traces, logs and metrics are; how to add a dashboard |
| `CLAUDE.md` | What lives here, guardrails (Keel block); a project-owned section listing SLOs and dashboards |
| `rules/otel.md` | `paths: ["{{component}}/**"]`, digest and skills to load |
| `dev-entry.sh`, `ci-job.yml`, `product-row.md` | As other components; the CI job validates `collector.yaml` (`otelcol validate`) |
| `stack.json` | `{"component": "obs", "kind": "otel", "role": "shared", "source_dir": "obs", "ports": {"otlp_grpc": 4317, "otlp_http": 4318, "grafana": 3000}, "collector_image": "…", "backend_image": "…", "receivers": {"postgres": "receivers/postgresql.yaml"}}` |
| `receivers/postgresql.yaml` | Template for one Postgres client: host, port and database from that component's facts, the `_monitor` role, a collection interval |

`dev.sh up` waits until the Collector reports healthy (health-check extension), the way part 1 waits for migrations.

Skills: `telemetry` (signals, naming, propagation, sampling, cardinality, logs, privacy: practices 4 to 15),
`dashboards-and-alerts` (RED/USE, SLOs, burn-rate alerts, runbooks, provisioning: practices 10, 16, 17), `scaffold`
and `refresh` (user-run, as the others). Agent: `keel-otel:reviewer` checking the practices table. The Spring Boot
`observability` skill keeps the Spring specifics (Boot property prefixes, the Logback appender version match, MDC,
`@Observed`, `TracingAttribute`) and points to `keel-otel:telemetry` for the general rules instead of repeating them.

### 3. Spring Boot wiring (`keel-spring-boot:wire-otel`)

Test-first, as `wire-postgres`:

1. Write the failing integration test: start the LGTM container (Testcontainers Grafana module, same backend tag as
   `stack.json`), point the app's OTLP endpoint at it, send one request, then assert through the backend's HTTP APIs
   that the trace with the response's `X-Trace-Id` exists in Tempo with `service.name` = the component folder, and
   that `http.server.request.duration` for that service is in Prometheus. Poll with a bounded wait (export is batched).
2. Set `OTEL_SERVICE_NAME` default to the component folder, `service.namespace` to the app name,
   `deployment.environment.name` to `local`, `service.version` from the build; OTLP endpoint from the `obs` port in
   `project.json`, overridable by `OTEL_EXPORTER_OTLP_ENDPOINT`.
3. Keep fail-open: a second test (or the existing one) shows requests succeed with the endpoint unreachable.
4. Note in the component's `CLAUDE.md`: telemetry goes to `../obs`; Grafana URL.

### 4. Practices

Each is taught where the code it governs is written; the reviewer checks it.

| # | Practice | Taught in |
|---|----------|-----------|
| 1 | Local stack `grafana/otel-lgtm` pinned, development only, short retention | assets, `README` |
| 2 | Apps send OTLP to a Collector, never to a backend directly; a backend swap is Collector config only | `telemetry`, reviewer |
| 3 | `collector.yaml` is code: `memory_limiter` first, `batch`, redaction, health check | assets, `telemetry` |
| 4 | Standard `OTEL_*` variables (`OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_SERVICE_NAME`, `OTEL_RESOURCE_ATTRIBUTES`) | `telemetry`, `wire-otel` |
| 5 | Resource attributes: `service.name` (component folder), `service.namespace`, `service.version`, `deployment.environment.name`, `service.instance.id` | `wire-otel` |
| 6 | Semantic-convention names and units (`http.*`, `db.*`, `messaging.*`); no invented names where a convention exists | `telemetry`, reviewer |
| 7 | W3C `traceparent`/`baggage` across HTTP and message headers; the outbox stores `traceparent`; no PII in baggage | `telemetry`, Spring `events-and-messaging` |
| 8 | Parent-based sampling; 100% locally; head ratio plus Collector tail sampling (keep errors and slow traces) in production | `telemetry` |
| 9 | Cardinality budget: no unbounded values or user ids as metric attributes; exemplars link metrics to traces | `telemetry`, reviewer |
| 10 | RED for services (histograms), USE for resources | `dashboards-and-alerts` |
| 11 | Every log record carries `trace_id`/`span_id`; correct severity; no payloads | `telemetry`, reviewer |
| 12 | Redaction in the app first, Collector redaction second | `telemetry`, assets |
| 13 | Fail-open and bounded: async exporters, bounded queues, timeouts | `telemetry`, reviewer |
| 14 | Batch consumers use span links, not one giant parent span | `telemetry` |
| 15 | One instrumentation approach (SDK bridge or Java agent), never both | reviewer |
| 16 | Dashboards and alert rules as code in `obs/`, provisioned at startup; a RED dashboard per service | assets, `dashboards-and-alerts` |
| 17 | SLO alerts use multi-window burn rates; every alert links a runbook | `dashboards-and-alerts` |
| 18 | Infrastructure observed through Collector receivers (Postgres now, Kafka later) | generated receivers |
| 19 | Wiring proven by a test that finds the request's trace and metric in the backend | `wire-otel` |
| 20 | `dev.sh up` waits until the Collector is healthy | assets |

### 5. Existing projects

No `shared` map means no shared wiring; nothing is asked until `obs` is added. Projects with `server/` from 0.1.1 keep
reporting the app name until `wire-otel` runs for them. `keel upgrade` refreshes Keel-owned blocks only, including the
generated receivers block in `obs/collector.yaml`.

## Testing

- Unit: `role` parsing (shared, server by `wires`, infrastructure); `candidates` for a new `obs` and for a component
  added after `obs`; `record --to obs`, `--all`, `--none`; one-to-one rules untouched (part 1 tests stay green); the
  generated receivers block for zero, one and two Postgres clients; project edits outside the block survive `refresh`
  and `upgrade`; state lines; every image reference is a pinned tag; the Postgres roles script creates the monitor role
  with `pg_monitor` only.
- End to end (Docker, `KEEL_E2E=1`): `api/` and `worker/` (Spring Boot), `orders-db/`, and `obs/` wired to all three.
  `dev.sh up` exits 0 only after the Collector is healthy; each server's `./gradlew check` passes including its
  `wire-otel` test; through the backend APIs, Tempo has traces for both `api` and `worker` as separate services and
  Prometheus has `postgresql_*` metrics for `orders-db`. Cleanup always runs.
- Collector: `otelcol validate` on the rendered config with zero and two receivers.
- Evals: editing `obs/collector.yaml` loads `keel-otel:telemetry`; the wiring question when `obs` is added to a project
  with two components (offers all three choices; "just the component" touches nothing); adding a metric "count orders
  per customer" does not use the customer id as an attribute; a cross-service call propagates context; the Spring
  trigger cases still pass with `obs` present.

## Spike first

Ran 2026-12-06: [docs/history/2026-12-06-slice-3-otel-spike.md](../history/2026-12-06-slice-3-otel-spike.md). What it
settles here:
- `wire-otel` declares Spring's `OpenTelemetryServerRequestObservationConvention` as a bean, so the server emits the
  semantic-convention `http.server.request.duration`; the proof test, dashboard and alerts query that name.
- The proof test uses `org.testcontainers:testcontainers-grafana` (version from the Testcontainers BOM) and its
  `LgtmStackContainer` Tempo and Prometheus URLs.
- The Collector reaches infrastructure through `host.docker.internal` with `host-gateway`; the Linux run is the
  Docker e2e in CI.
- `dev.sh up` waits on the Collector through the `otel-lgtm` service's health check, which calls the Collector's
  health-check port and Grafana's health API; the Collector service itself has no health check.
- Pinned tags at design time: `otel/opentelemetry-collector-contrib:0.166.0`, `grafana/otel-lgtm:0.42.0`; exporter
  name `otlp_http`; the CI job runs `otelcol-contrib validate`.

## Review focus for the plan

The likeliest ways this breaks for a user, for the plan to pin with tests:
1. The Collector container has no shell, so a compose health check must use the health-check extension from outside
   (or a sidecar like part 1's `migrated`); `dev.sh up` must still wait on it.
2. A component added after `obs` while `obs` is down, then wired: the receivers re-render must not need Docker.
3. Two components in one project: allocated OTLP and Grafana ports differ (allocation is per project; two projects
   on one machine share the defaults until a port is moved by hand), and each server's endpoint follows its own
   project's `obs` port.
4. Removing a client folder by hand: `candidates`, state and the receivers block skip folders that no longer exist.
5. The proof test's bounded wait: long enough for batched export locally, short enough to fail fast in CI.

## Open risks

| Risk | Status |
|------|--------|
| On Linux the Collector reaches a Postgres client through `host.docker.internal:host-gateway`, which works only because keel-postgres publishes its port on all interfaces | Untested on Linux, and Keel's CI does not run; tested on Docker Desktop for macOS only |

## Builder's discretion

- Exact Collector-contrib and `otel-lgtm` tags (latest stable at build time, pinned exactly).
- Skill boundaries within `keel-otel` inside the 150-line `SKILL.md` budget.
- Redaction patterns beyond the three named; dashboard panel layout.
- Wording of the questions.
