# Adding a component

Components are added when the product design calls for them, through `/keel-core:add-component`. A project can hold
several components of one stack (two databases, two servers), each in its own folder.

| Stack | Default folder | Plugin | Scaffold skill |
|-------|----------------|--------|----------------|
| Spring Boot | `server` | `keel-spring-boot@keel` | `/keel-spring-boot:scaffold` |
| Postgres | `db` | `keel-postgres@keel` | `/keel-postgres:scaffold` |
| OpenTelemetry (shared) | `obs` | `keel-otel@keel` | `/keel-otel:scaffold` |
| Kafka (shared) | `kafka` | `keel-kafka@keel` | `/keel-kafka:scaffold` |
| Keycloak (shared) | `iam` | `keel-keycloak@keel` | `/keel-keycloak:scaffold` |
| iOS app | `app` | `keel-ios@keel` | `/keel-ios:scaffold` |

## Steps

1. The component is listed in `docs/specs/product.md`.
2. `keel enable-plugin <plugin>` writes it into `.claude/settings.json` (e.g. `keel-postgres@keel`).
3. You run `/reload-plugins` so the stack's skills, agents and hooks load.
4. Claude asks for the folder. `keel suggest-component --plugin <plugin>` proposes the default folder, or
   `<default>-2`, `<default>-3`, … when it is taken; you accept it or type another name. A folder name is one
   lowercase kebab-case segment, not `docs`, `scripts`, `specs`, `.keel`, `.claude` or `.github`, and not already in
   use (a file, a git-ignored folder such as `build/`, or another component).
5. You run the stack's scaffold skill with the folder (`/keel-postgres:scaffold db`), which runs
   `keel add-component <folder> --plugin <plugin> --assets <the plugin's assets/component>`, the component's gate,
   and commits the component.
6. Claude asks about the wiring. `keel wiring candidates <folder>` lists the components this one can be wired to (a
   database to a server that has no database yet, or the reverse); you choose **Just the component** or
   **Wire to `<partner>`**. Wiring is one-to-one: a server has at most one database, a database at most one server.
   Wiring a database to a server runs `keel-spring-boot:wire-postgres` on the server, test-first (an integration
   test against a Postgres container, the JDBC and Flyway dependencies, `application.yml` with the app and owner
   roles and the timeouts), and commits it as its own commit.

   `obs` is **shared**: it has many clients, not one partner. Adding it asks **Wire all components**, **Choose
   components** (at most four candidates; type more folders) or **Just the component**; adding a component while `obs`
   exists asks **Send telemetry to `obs`** or **Not now** (records nothing; send later with
   `keel wiring record <c> --to obs`). The answer is recorded in `project.json` under `shared`
   (`{"obs": ["server", "db"]}`; `[]` means just the component) by `keel wiring record obs --all | --to <client> |
   --none`. A server client runs `keel-spring-boot:wire-otel`; a Postgres client gets a generated Collector receiver
   through its `<app>_monitor` role (a Postgres whose `roles.monitor` is not recorded is refused: run `keel upgrade`,
   which fills it in, or add `database` and `roles.monitor` to `stacks.<c>` by hand; the role itself exists once the
   development volume is recreated). Recording a client rewrites only the Keel blocks `otel-receivers` and
   `otel-pipelines` in `obs/collector.yaml`.

   `kafka` is shared too. Adding it asks the same first question for its clients (servers; a server client runs
   `keel-spring-boot:wire-kafka`); adding a server while `kafka` exists asks **Connect to `kafka`** or **Not now**.
   When `obs` also exists, adding `kafka` asks a second question in the same call, **Send telemetry to `obs`** or
   **Not now** (records nothing). Adding `obs` while `kafka` exists asks the same thing the other way round: the first
   question names only obs's own clients, servers and databases, never `kafka` (`keel wiring record obs --all`
   records only non-shared clients), and a second asks
   **Send `kafka` telemetry to `obs`** or **Not now**; only a yes records `kafka`, with
   `keel wiring record kafka --to obs`. Either order gives the same result for the same answers.
   A shared component can be a client of another: the one whose stack lists the
   other's kind in `receivers` owns the relation, so `keel wiring record kafka --to obs` and
   `keel wiring record obs --to kafka` both record `kafka` under `shared.obs`. That gives `obs/collector.yaml` a
   Kafka receiver (`kafka_metrics`) and two alerts in `obs/grafana/alerting/infra.yaml` (consumer lag, dead letters),
   each linking a runbook in `kafka/runbooks/`.

   `iam` is shared in the same way. Adding it asks the same first question for its clients (servers; a server client
   runs `keel-spring-boot:wire-keycloak`), and a second, **Send telemetry to `obs`** or **Not now**, when `obs`
   exists; adding a server while `iam` exists asks **Sign in with `iam`** or **Not now**. `iam` reports to `obs` like
   `kafka`: a Collector receiver scraping Keycloak's metrics and two alerts in `obs/grafana/alerting/infra.yaml`
   (failed sign-ins, account lockouts), each linking a runbook in `iam/runbooks/`. A wired server is secure by
   default: every endpoint but `/v1/ping` and health needs a valid token for its own audience, `<server>-api`.

   An iOS app is neither one-to-one nor shared. Its questions are asked one at a time: first
   **Call `<server>`** (one per candidate server) or **Not now**, recorded in `project.json` under `calls`
   (`{"app": "server"}`, or `null` for just the component) by `keel wiring record <app> --to <server> | --none`; an app
   calls at most one server. A yes runs `keel-ios:wire-server` (Debug-Local points at the server's recorded port; the
   server's ping contract is noted in `docs/contracts/`). Only once a server is recorded, and only if that server signs
   in via `iam`, a second question asks **Sign in with `iam`** or **Not now**; a yes runs `keel-ios:wire-keycloak`
   (AppAuth with PKCE and the app's own public client in the realm). A server or `iam` added after the app is offered
   to it at the end of that `add-component` run (an app that answered **Not now**, `null`, is asked again then).

   `calls` means two things in `project.json`: the top-level `calls` maps each app to the server it calls, while
   `stacks.<app>.calls` (a stack fact) maps a server kind to the skill that wires the app to it.

## Adopting an existing folder

`keel add-component <folder> --plugin <plugin> --assets <assets> --adopt` records a folder that already holds the
component's code (`/keel-core:adopt` runs it). The folder must exist and must not be a component yet. Nothing in the
skeleton is written; each skeleton file the folder lacks is printed `ABSENT <path>`. Keel's own files are written as
for a new component, merged when they exist: blocks appended to the component `CLAUDE.md` (`MERGED`), or replaced with
`--overwrite`. The CI job, `dev.sh` entry and product row go into their `components` blocks; adjust them there to run
the folder's real build.

| Flag | Does |
|------|------|
| `--take <path>` | Writes one skeleton file (a path inside the folder). Refused for an existing file unless `--overwrite`. On a folder already adopted from the same plugin, writes only the named files |
| `--port <name>=<port>` | Records the host port the component already uses, for one of the stack's port names; refused if another component has it |
| `--overwrite` | Replaces the component `CLAUDE.md` and rules with Keel's, and lets `--take` replace a file |

The stack record gains `"adopted": true`. `keel suggest-component --adopt` prints `<folder> <plugin>` for each
top-level folder whose files match a stack's `adopt_hints` in `stack.json`.

## Ports

Each component records its host ports in `.keel/project.json` under `ports`. The first Spring Boot component gets
`http` 8080 and the first Postgres `postgres` 5432; each further one takes the next port no component has recorded
(8081, 5433, …). Allocation is per project: Keel does not check what other projects on the machine use. Edit a
recorded port to move a component; later allocations skip it. To move an `obs` port, see the keel-otel README.

## What `kafka` runs

| Port | Default | Published on |
|------|---------|--------------|
| Broker, for apps | 9092 | 127.0.0.1 |
| Broker, for the telemetry Collector | 9094 | 127.0.0.1 |
| Schema Registry | 8081 | 127.0.0.1 |

`apache/kafka` (KRaft, one node) and `confluentinc/cp-schema-registry`, pinned exactly, plaintext and without
authentication: local development only. `kafka/topics.sh` (project-owned) declares every topic, each with a
`<topic>.dlq`; `kafka/schemas/` holds one Avro schema per topic value, the only copy (servers generate classes from
it). `kafka/lib/topics-lib.sh` (Keel-owned) has the modes `check`, `list`, `apply`, `register` and `history-check`.
`apply` never deletes a topic and exits 1 when a topic's partition count differs from the declaration; `register`
asks the registry whether a schema is compatible before registering it. Every subject is `BACKWARD_TRANSITIVE`.
`dev.sh up` returns only once topics and schemas are applied, and prints the failed container's last 50 log lines
otherwise. Every volume path of the broker and registry images is mounted (a named volume or tmpfs), so
`dev.sh down` leaves no anonymous volume. The CI job checks `topics.sh` and then each schema against its history at
the comparison base (the PR base, or the push's `before`, or else the merge-base with `origin/<default branch>`; with
none, it skips with a notice).

## What `iam` runs

| Port | Default | Published on |
|------|---------|--------------|
| Keycloak (HTTP) | 8180 | 127.0.0.1 |
| Management (health, metrics) | 9180 | 127.0.0.1 |

Keycloak (`quay.io/keycloak/keycloak`, pinned exactly) as `start-dev --import-realm`, plain HTTP and a local-only admin
login: local development only. The realm is code: `iam/realm/<app>-realm.json` is the only copy, project-owned, and
Keycloak imports it on every start and keeps nothing (its data is on tmpfs, so `dev.sh down` leaves no volume).
A change to the realm file loads on the next `dev.sh down` then `up`; there is no apply-without-restart. Test users live
only in `iam/realm/<app>-users-0.json` (local-only passwords). The realm file holds no users but the service-account
users of the project's clients, whose role grants are client configuration. Client secrets are `${NAME}` placeholders
filled from `iam/.env`: `dev.sh up` copies `.env.example` to `.env` when `.env` is missing and never overwrites it, so
a placeholder added to `.env.example` later is not copied, and `up` fails pointing at `.env.example`. On every `up`, a
one-shot `setup` creates the local-only `dev-cli` client (never in the realm file), which gets every server's
audience, so one `curl` token works against every wired server. `iam/lib/realm-check.py` (Keel-owned) fails a realm
with a wildcard redirect URI, implicit or password grants on a project client, a public client without PKCE,
a literal secret, long token lifetimes, reusable refresh tokens, no brute-force protection, or users in the realm
file; `iam/lib/export-realm.sh` writes console changes back through the admin API (normalised: no built-in clients,
`dev-cli`, secrets or ordinary users, and checked). The CI job runs the check, then starts Keycloak with the realm.
Production needs HTTPS, an explicit hostname, its own database and more than one node (the component README says so).

Wiring a server adds its client `<server>-api` (public, every flow off, no secret), a scope of the same name that adds
the audience, and the role `<server>-user` to the realm, and a test user holding it. Keycloak adds a server's audience
only for users holding one of its roles, so a signed-in user with no role on a server gets 401 there, not 403.

## What `app` runs

Nothing in Docker: an app has no `ports` entry. `dev.sh up` prints the app's `dev-hint.txt` (generate the project,
open it, run the Debug-Local scheme on a simulator). The gate is `app/scripts/coverage.sh`: SwiftLint, the layering
check (`scripts/check-layers`), build, test and coverage of at least 90% on the pinned simulator, with no backend. The
sign-in UI test runs only with `KEEL_IOS_SIGNIN_TESTS=1` and a running `iam`. The CI job runs on a `macos-26` runner
and installs XcodeGen and SwiftLint from pinned release zips; those install lines are proven only by a project's first
CI run. The plugin README lists the pins.

## What `obs` runs

| Port | Default | Published on |
|------|---------|--------------|
| Grafana | 3000 | 127.0.0.1 |
| OTLP gRPC / HTTP | 4317 / 4318 | 127.0.0.1 |

Grafana is anonymous Admin, so it is reachable from this machine only. Retention is one day, and data goes on
`dev.sh down`. The Collector (`obs/collector.yaml`) runs `memory_limiter` (512 MiB), `resource_detection`,
`redaction` (secret-named header attributes, emails, bearer tokens, JWTs, tokens and API keys in query strings,
brand-prefixed card numbers) then `batch`, and exports with
`otlp_http` to Grafana LGTM. Four burn-rate alerts (availability and latency, fast and slow; latency is 99% within
0.5 s) each link `obs/runbooks/<alert>.md`. The latency alert needs the 500ms SLO bucket kept in the server's `application.yml`, and it only sees servers wired through `wire-otel`. Metrics do not carry exemplars, so find a trace by Tempo search.

## What gets written

Spring Boot, in `<folder>` (default `server`):

| Path | Owner after creation |
|------|----------------------|
| `<folder>/` build skeleton (Gradle, Checkstyle, JaCoCo, `ArchitectureBoundaryTest`, envelope, `/v1/ping`, OpenTelemetry over OTLP, Dockerfile) | Project |
| `<folder>/CLAUDE.md` | Keel block `server` + project-owned "Project notes" |
| `.claude/rules/<folder>/server.md` | Keel block `server-rules`: loads on `<folder>/**` and lists the stack skills to load before editing |

Postgres, in `<folder>` (default `db`):

| Path | Owner after creation |
|------|----------------------|
| `<folder>/docker-compose.yml` (Postgres 18 pinned, a Flyway sidecar that applies `migrations/`), `initdb/01-roles.sql` (owner and app roles), empty `migrations/`, `README.md` | Project |
| `<folder>/CLAUDE.md` | Keel block `postgres` + project-owned "Schema overview" and "Project notes" |
| `.claude/rules/<folder>/postgres.md` | Keel block `postgres-rules`: loads on `<folder>/**` and lists the `keel-postgres` skills to load |

OpenTelemetry, in `<folder>` (default `obs`):

| Path | Owner after creation |
|------|----------------------|
| `<folder>/docker-compose.yml` (Collector and Grafana LGTM, pinned), `collector.yaml`, `grafana/` dashboards and alert rules, `runbooks/`, `README.md` | Project |
| `<folder>/CLAUDE.md` | Keel block `otel` + project-owned notes |
| `.claude/rules/<folder>/otel.md` | Keel block `otel-rules`: loads on `<folder>/**` and lists the `keel-otel` skills to load |
| `<folder>/collector.yaml` blocks `otel-receivers`, `otel-pipelines` | Keel: generated from the recorded clients |

Kafka, in `<folder>` (default `kafka`):

| Path | Owner after creation |
|------|----------------------|
| `<folder>/docker-compose.yml` (broker, registry, `setup`, `ready`), `topics.sh`, `schemas/`, `runbooks/`, `README.md` | Project |
| `<folder>/lib/topics-lib.sh` | Keel (one block over the whole file; refreshed by `keel upgrade`) |
| `<folder>/CLAUDE.md` | Keel block `kafka` + project-owned notes |
| `.claude/rules/<folder>/kafka.md` | Keel block `kafka-rules`: loads on `<folder>/**` and lists the `keel-kafka` skills to load |

Keycloak, in `<folder>` (default `iam`):

| Path | Owner after creation |
|------|----------------------|
| `<folder>/docker-compose.yml` (Keycloak, `setup`, `ready`), `.env.example`, `realm/` (realm and users files), `runbooks/`, `README.md` | Project |
| `<folder>/lib/realm-check.py`, `<folder>/lib/export-realm.sh` | Keel (one block over each whole file; refreshed by `keel upgrade`) |
| `<folder>/CLAUDE.md` | Keel block `keycloak` + project-owned notes |
| `.claude/rules/<folder>/keycloak.md` | Keel block `keycloak-rules`: loads on `<folder>/**` and lists the `keel-keycloak` skills to load |

iOS app, in `<folder>` (default `app`; `/keel-ios:scaffold` asks for the bundle id, passed as `--value bundle_id=...`):

| Path | Owner after creation |
|------|----------------------|
| `<folder>/` XcodeGen `project.yml`, the layered `Packages/`, the app and test targets (UI tests in `<App>AppUITests`), `Config/`, `README.md`, `dev-hint.txt` | Project |
| `<folder>/scripts/coverage.sh` | Project |
| `<folder>/scripts/check-layers` | Keel (one block over the whole file; refreshed by `keel upgrade`) |
| `<folder>/CLAUDE.md` | Keel block `ios` + project-owned notes |
| `.claude/rules/<folder>/ios.md` | Keel block `ios-rules`: loads on `<folder>/**` and lists the `keel-ios` skills to load |
| `docs/contracts/ping.md`, `docs/contracts/fixtures/home-ping-response-ok.json` (the stack's `project_files`) | Project, written only where missing; `ping.md` is skipped (a `KEPT` line says so) when another contract in `docs/contracts/` already specifies `` `GET /v1/ping` `` |

All stacks also add:

| Path | Owner after creation |
|------|----------------------|
| `dev.sh` component entry, CI job in `.github/workflows/keel.yml`, row in `product.md`'s component table | Added once; never overwritten by upgrades |
| `.keel/project.json` → `components`, `stacks` (facts used for wiring), `ports`, `wiring`, `shared`, `calls` | Keel |
| `.claude/settings.json` → `enabledPlugins` | Project |

`keel add-component` refuses to write if the folder already exists.

## Existing projects

A project made before components could be renamed keeps `server/`, and nothing asks it anything. When it adds a
component, Keel first records the existing components' stack facts and ports (no file changes), so the wiring
question and port allocation see the server. Nothing is asked until the project adds `obs`, `kafka` or `iam`, and `keel upgrade` only
changes Keel-owned blocks.

## Customising

- Edit anything outside `keel:begin` / `keel:end` markers freely — upgrades never touch it.
- Content inside markers is refreshed by `/keel-core:upgrade` (via each stack's `refresh` skill, e.g.
  `/keel-spring-boot:refresh`, `/keel-postgres:refresh`). To diverge on purpose, delete the whole block; upgrades then
  report it as missing instead of re-adding it.
