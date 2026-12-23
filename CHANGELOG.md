# Changelog

## 0.3.1 — 2026-12-23

### keel-core
- Definition of done and the no-behaviour-change lane say how a reviewer's **Ready to merge?** maps onto
  `keel review record --verdict`: Yes is `approve`, No or With fixes is `changes`; `--help` says it too (adoption
  issue 27).
- The small-change lane sets an edited capability spec's `**Last changed by:**` header to the change's branch, since
  the lane has no change folder to name (adoption issue 28).

### keel-ios
- The implementer and reviewer agents teach the scenario tags `keel-specs coverage` finds, the display name
  `@Test("spec:…")` or a `.spec(…)` trait, instead of a `// spec:` comment, which never counted; a test fails if any
  plugin teaches the comment form (adoption issue 29).

### Evals
- `trigger-change-spec`'s prompt confirms the feature lane, so a run that confirms the lane before recording it, as
  change-spec says, no longer fails `records-the-feature-lane` (adoption issue 31).
- The keel-ios app fixture's delta specs carry the `## Purpose` a new capability needs, so `keel-specs check` passes
  on it; a test keeps it (adoption issue 32).

### Docs
- The README says to start each session in the project folder: from a parent folder the project's settings, and so
  Keel's skills, agents and hooks, do not load (adoption issue 30).

## 0.3.0 — 2026-12-20

### keel-ios
- The app skeleton's `Staging` and `Release` xcconfigs ship an empty `API_BASE_URL` instead of an `example.com`
  placeholder, so an unconfigured build stops at the startup-error screen instead of sending signed-in requests to
  a host the project does not own (adoption issue 26). An existing project: empty the placeholder by hand.

### keel-core
- `keel-specs check` warns on a contract in `docs/contracts/` with no `**Version:**` line: a plan cannot pin it,
  and `keel-specs pins` would not check it (adoption issue 25).

### keel-spring-boot
- The server skeleton's `Dockerfile` is two-stage: it extracts Boot's layers and runs them as uid 1001 on a JRE
  pinned by version and digest; a `.dockerignore` admits only the boot jar. The CI job builds the image and checks
  its user after `check`. tooling-and-release §20.1 describes it (adoption issue 24). `keel upgrade` does not touch
  an existing project's CI job, `Dockerfile` or `.dockerignore`: copy the two CI steps and both files by hand.

### keel-spring-boot, keel-keycloak
- api-and-errors §14.3: the envelope entry point and access-denied handler go on `oauth2ResourceServer` as well as
  `exceptionHandling`; otherwise a refused token gets an empty 401 whose `WWW-Authenticate` names the failed check
  (adoption issue 23). The Keycloak reviewer checks the envelope on every refused token.

### keel-core
- `keel lane set` refuses the default branch: a lane belongs to a change's branch (adoption issue 19).

### keel-keycloak
- `lib/realm-check.py` checks §9: login and admin events on, each kept at most 7 days, admin event details off
  (adoption issue 20). Existing realms without these settings fail the check after `keel upgrade`.

### keel-otel, keel-spring-boot
- Every OTLP export is bounded: telemetry §8 names the span processor's wait and the exporters' connect timeout
  (Boot defaults 30 s and 10 s) and notes Micrometer's metrics sender is fixed at 1 s / 10 s. The server skeleton
  sets 10 s per export, 2 s to connect and a 10 s span-processor wait; an existing server adds them through
  wire-otel's older-server list (adoption issue 22).

### keel-kafka, keel-spring-boot
- A Kafka send is logged by topic and cause, never its key or value: `wire-kafka` declares a
  `kafkaProducerListener` with `includeContents` off, gives it to every template, and sets a topic-only
  producer-record formatter; the wiring test checks a failed send at DEBUG (adoption issue 21).
- Producers set `max.block.ms=10000`: `send()` blocked up to 60 s for metadata before the delivery timeout began.

## 0.2.0 — 2026-12-16

### keel-core
- `/keel-core:adopt` brings an existing repository under Keel as one `feature`-lane branch: Keel's files, components
  recorded from their existing folders, wiring as it is, the product design from the existing docs, past designs as
  archived changes, `spec:` tags on existing tests, and a whole-folder audit by each stack reviewer.
- `keel adopt` writes Keel's project files into an existing repository. Merge mode (the default) never overwrites:
  missing files are written, Keel's blocks are appended to Markdown that lacks them, other files are kept, and a script
  or YAML file without Keel's blocks is a conflict that writes nothing. `--replace <path>` and `--overwrite` take
  Keel's version. `.claude/settings.json` is merged in both modes. `project.json` records `"adopted": true`.
- `keel add-component --adopt` records an existing folder as a component without writing its skeleton: `ABSENT`
  lists the skeleton files it lacks, `--take` writes named ones, `--port` records the ports it uses, `--overwrite`
  replaces its `CLAUDE.md` and rules.
- `keel suggest-component --adopt` names each top-level folder's stack from the `adopt_hints` every stack's
  `stack.json` now lists.
- `keel state` outside a Keel project names both `/keel-core:new-project` and `/keel-core:adopt`.
- In both modes `keel adopt` merges `.gitignore` as a union of lines, so overwriting never un-ignores a project's
  build output. `add-component --adopt` reports a stack's project files (a sample contract, a fixture) as `ABSENT`
  instead of writing them, and prints a `FACTS` line with the stack facts it recorded, to check against the folder.
- `keel adopt` records the repository's default branch (`origin/HEAD`, else a local `main` or `master`, else the
  current branch), not the adoption branch it runs on; `--default-branch` names it.
- An adopted component's stack record is no longer backfilled from `stack.json`, which brought back facts the
  adoption had removed.
- `keel-specs pins` treats a plan whose **Change:** line names `changes/archive/<change>/` as historical.
- `/keel-core:adopt`: each adopted component's Project notes name what Keel's block describes that the folder lacks,
  and a red flag rules out auditing inline instead of by the stack reviewers.
- A new project's `.gitignore` ignores `__pycache__/` and `*.pyc` (iam's `realm-check.py` and project scripts leave
  bytecode behind); an adopted project gains both lines through the union merge.

### keel-postgres
- The readiness check (compose healthcheck and the CI service) runs `pg_isready -h 127.0.0.1`: over the Unix socket
  it also answered initdb's temporary server, so Flyway could start before Postgres listened.

### keel-ios
- Scenario tags: the testing skill and the app `CLAUDE.md` taught a `// spec:` comment above `@Test`, which
  `keel-specs coverage` skips. They now teach `@Test("spec:<capability>/<slug>")`, and a `.spec(…)` trait for a test
  that proves several scenarios.

## 0.1.4 — 2026-12-15

### keel-ios
- `wire-keycloak`: a reinstall starts signed out. The Keychain outlives a deleted app, so the first launch of an install
  forgets any session left there (`KeychainTokenStore.forgetPreviousInstall`, marked in UserDefaults).
- `wire-keycloak`: a deep link opened while signed out is held and opened after sign-in (`PendingDeepLink`).
- Adding an app refuses a project whose `AppName` would shadow a module the app uses (`Foundation`, `SwiftUI`,
  `Testing`, `Data`, …): the app would not compile.

### keel-core
- add-component's "apps left behind" step asks an app only about a server or `iam` just added; an app that answered
  **Not now** is not asked again each time anything else is added.
- A stack's `stack.json` may list `reserved_values`: values `keel add-component` refuses.

## 0.1.3 — 2026-12-15

Slice 2: the iOS app. New plugin keel-ios.

### keel-ios
- Adds an `app` component (default folder `app`, kind `ios`): an XcodeGen and local SwiftPM iOS app (iOS 17, Swift 6,
  complete concurrency checking) with the full layered package graph from the first commit. The whole iOS architecture
  guide is carried into path-scoped skills (`plugins/keel-ios/README.md` maps each section), with an implementer and a
  reviewer agent, a rules digest, `scaffold`, `refresh`, `wire-server` and `wire-keycloak`.
- The gate is `scripts/coverage.sh`: SwiftLint, the layering check (`scripts/check-layers`), build, test, then
  coverage of at least 90%, on the iOS simulator with no backend. The sign-in UI test runs only with
  `KEEL_IOS_SIGNIN_TESTS=1` and a running `iam`.
- The app's CI job runs on `macos-26` and installs XcodeGen and SwiftLint from pinned release zips with SHA-256 checks.
  Those install lines are proven only by the first CI run of a real project.
- Wiring: `add-component` asks an app which server it calls, then, only once a server is recorded, whether to sign in
  with `iam` (AppAuth with PKCE and the app's own public client in the realm).
- `wire-keycloak`: calls that need no sign-in (Home's `GET /v1/ping`) go out without a token, and sign-in checks that
  the identity server answers (its discovery document, 5 s) before opening the hosted page; with it down, sign-in shows
  the app's error and can be retried instead of looking cancelled.
- `wire-keycloak` asks how long a sign-in lasts: 30 minutes idle (the realm's default) or staying signed in with
  offline access (30 days idle, revoked at sign-out); `references/session-length.md` has the realm and app changes.
- The scaffold skips its `docs/contracts/ping.md` when the project's own contract already specifies `GET /v1/ping`,
  and says so (`KEPT <contract>: …`).
- Two eval cases (`layering`, `offline-write`) have had one attempt each; their 3-attempt runs are owed to the release
  eval run (see `docs/history/2026-12-08-slice-2-ios-eval-baseline.md`).

### keel-core
- `add-component` first checks `keel state`: with Keel blocks out of date it offers `/keel-core:upgrade` before adding
  (an older `dev.sh` could not start `iam`).
- `keel add-component` honours a stack's `project_file_endpoints`: a project file that specifies an endpoint is not
  written when another contract in its folder already names that endpoint.
- Every Keel agent leaves shared processes alone: no `./gradlew --stop`, no killing containers, simulators or
  processes it did not start.
- Projects without an app see no change beyond `keel upgrade` refreshing the `dev.sh` block, which now also prints each
  component's `dev-hint.txt` (an app's run instructions) after `up`.
- `project.json` gains `calls` (`{"<app folder>": "<server folder>"}`, or `null` for just the component).
  `keel wiring record <app> --to <server>|--none` records it; an app calls at most one server.
- `keel add-component --value NAME=VALUE` passes a stack's own input (the iOS bundle id) to the templates.
- A stack's `stack.json` may list `project_files`: files written outside the component folder (the app's
  `docs/contracts/ping.md`), only where missing.
- `keel upgrade` renders a component's templates with the string facts recorded under its `stacks.<c>`, so an
  input such as `bundle_id` renders again.

### keel-spring-boot
- `wire-keycloak`: the `/.well-known/oauth-protected-resource` page Spring serves (RFC 9728) stays open, now names the
  realm as its authorization server and no longer claims certificate-bound tokens; the server's notes list it with
  ping and health as the open addresses.

## 0.1.2 — 2026-12-08

Slice 3: shared components and wiring. New plugins keel-postgres, keel-otel, keel-kafka and keel-keycloak.

### keel-core
- The workflow guard denies a gated push, merge or PR when `keel gate` cannot finish (for example, git cannot read
  an object it needs), instead of allowing it.
- The capability-spec guard and the edit counter also run for `MultiEdit` and `NotebookEdit`.
- Components live in folders you name (`keel suggest-component`; defaults `server`, `db`). Several components of one
  stack are allowed. `.keel/project.json` records `components`, `ports` (allocated per component), `stacks` and
  `wiring`; stack rules are path-scoped under `.claude/rules/<folder>/`; coverage, routing and session state read the
  components map.
- Wiring: `add-component` asks "Just the component" or "Wire to <partner>"; `keel wiring candidates|record` keeps
  it one-to-one (a server to at most one database).
- The definition of done reviews every touched component's stack.
- Upgrade note: existing projects run `/keel-core:upgrade`, which backfills `stacks` and `ports` for the existing
  `server/` component (it keeps its default ports), and adds to each recorded `stacks.<c>` the facts its stack has
  gained since (`wires.otel`, `roles.monitor`), never overwriting a recorded value. It cannot tell a fact removed by
  hand from one never recorded, so a removed fact comes back. Nothing is asked until the project adds `obs`, and `keel upgrade`
  only changes Keel-owned blocks.
- Shared wiring: `project.json` gains `shared` (`{"<shared folder>": ["<client>", ...]}`; `[]` is just the component).
  `keel wiring record <shared> --all | --to <client> | --none`; `add-component` asks Wire all components / Choose
  components (at most 4) / Just the component, then Send telemetry to `obs` / Not now (records nothing). `--none` now
  commits on both paths. Recording a client rewrites only `obs/collector.yaml`; `keel upgrade` and refresh rewrite all
  Keel blocks. A Postgres whose `roles.monitor` is not recorded is refused with a message: run `keel upgrade`, or add
  `database` and `roles.monitor` to `stacks.<c>` by hand; the role itself exists once the development volume is
  recreated, or once you run `CREATE ROLE <app_name_sql>_monitor LOGIN PASSWORD 'local-only-monitor'; GRANT pg_monitor
  TO <app_name_sql>_monitor;` as `postgres` (the component README has the command).
- A shared component can report to another: when the second's stack lists the first's kind in `receivers`, it owns
  the relation, so `keel wiring record kafka --to obs` and `record obs --to kafka` both record `kafka` under
  `shared.obs`. Adding `kafka` while `obs` exists asks Send telemetry to `obs` / Not now (records nothing) as a second
  question in the same call, and adding `obs` while `kafka` exists asks Send `kafka` telemetry to `obs` / Not now:
  `record obs --all` records only non-shared clients, so Kafka is recorded only on that yes. Adding a server while
  `kafka` exists asks Connect to `kafka` / Not now. The Postgres monitor-role check applies to Postgres clients only.
- Review at Definition of Done and in the no-behaviour-change lane also dispatches the reviewer of each shared
  component a touched folder is a client of, when the change touches what it owns there: a `@KafkaListener` added
  only under a server reaches `keel-kafka:reviewer`, and new spans or metrics reach `keel-otel:reviewer`.
- `dev.sh up` prints the last 50 log lines of the containers that exited with an error when a component fails to
  come up. This affects every component; existing projects get it with `keel upgrade`.
- Existing projects are asked nothing until they add `kafka`.
- `add-component` does not ask again a wiring question the user already answered in the conversation, and still asks
  every one they did not (with no `AskUserQuestion`, as in a headless run, it records nothing for an unanswered one).
  Its report opens with each wiring question and all its options, the answer marked.
- `iam` is a shared component like `kafka`: adding a server while `iam` exists asks Sign in with `iam` / Not now, and
  adding `iam` asks the clients question and Send telemetry to `obs` / Not now (records nothing); `record iam --to obs`
  and `record obs --to iam` give the same result. Joining `iam` loads `keel-spring-boot:wire-keycloak`.
- `dev.sh` (`up`, `down` and `status`) copies a component's `.env.example` to `.env` when the component has a
  compose file and no `.env`, so `down` works on a fresh clone; it never overwrites one. A placeholder added to
  `.env.example` later is not copied into an existing `.env`: `up` fails pointing at `.env.example`. Existing
  projects get it with `keel upgrade`.
- Existing projects are asked nothing until they add `iam`.
- The contract template's audience changed from `<app>-api` to `<server>-api`: each wired server accepts only its own
  audience. The `resilience` and `testing` skills describe the wired decoder and the Keycloak test container.

### keel-spring-boot
- Guidance, digest and agents follow the chosen folder. `/keel-spring-boot:wire-postgres` wires a server to a
  Postgres component.
- Reads go through query ports and projections in `usecase/query/`; `persistence` gains persistence practices.
- Skeleton: `service.name` is `${OTEL_SERVICE_NAME:<folder>}`, `service.namespace` the app, the endpoint
  `${OTEL_EXPORTER_OTLP_ENDPOINT:${OTLP_HTTP_URL:...}}`, explicit SLO buckets with `base-time-unit: seconds`; the
  fail-open test also pins `OTEL_EXPORTER_OTLP_ENDPOINT`.
- `/keel-spring-boot:wire-otel` adds the convention bean (`http.server.request.duration`),
  `deployment.environment.name`, `service.version` and a proof test against LGTM.
- The architecture skill names `spring-boot-starter-restclient` where it teaches `RestClient.Builder`.
- `/keel-spring-boot:wire-kafka` wires a server to a Kafka component, test-first with a proof test against a real
  broker and registry (round trip, `traceparent` header, undecodable and exhausted records on `.dlq`). Avro classes are
  generated at build time from `../kafka/schemas` by `avro-tools` (`generateAvro`, with a separate task that deletes
  the output when no schema is left; nothing generated is committed); `checkstyleMain` covers only `src/main/java`.
  The dead-letter recoverer has a `byte[]` template for undecodable records, and the Avro template maps the subject
  `<topic>.dlq-value` to `<topic>-value`. The `events-and-messaging` skill points to `kafka/topics.sh` and
  `../kafka/schemas`; the `testing` skill's Kafka row uses `KafkaContainer` on the `apache/kafka` image.
- `/keel-spring-boot:wire-keycloak` wires a server to a Keycloak component, test-first with real tokens from a
  Keycloak container: a wired server is secure by default (every endpoint but `/v1/ping` and health needs a valid
  token for `<server>-api`). A custom decoder checks tokens locally (keys cached 5 minutes, kept through 1 hour of
  outage, an unknown key id refetched at most every 30 s); a key-fetch failure answers 503 with `Retry-After`, except a
  rate-limited fetch answers 401 only while the server holds usable keys (the last fetch that parsed as a key set, not
  any 200, within the outage tolerance), and a server started during an outage answers 503. Roles come only from
  `resource_access.<server>-api`. Keycloak adds a server's audience only for users holding one of its roles, so
  `wire-keycloak` adds `<server>-user` to the realm's `default-roles-<app>`: every user, a real sign-up included, can
  call the server (the users file grants nothing); a user with another role of the server but not that one gets 403.
  The proof test also sends a validly signed token with the wrong `iss` (401). The server client `<server>-api` is a
  public client with every flow off (no secret).

### keel-postgres (new)
- Postgres 18.7 and Flyway 13.13.0 as a compose component with `<app_name_sql>_owner`, `<app_name_sql>_app`
  and `<app_name_sql>_monitor` (`pg_monitor` only, for the Collector; password `local-only-monitor`) roles (the app
  name with `-` replaced by `_`), timeouts (statement 5s, lock 2s, idle in transaction 10s, migration
  lock 5s) and `pg_stat_statements`.
- Skills `migrations`, `schema-and-data`, `scaffold` and `refresh`, and a `reviewer` agent.
- `dev.sh up` waits for the migrations (the idle `migrated` service).
- Recreate a development volume made before the monitor role existed.

### keel-otel (new)
- Your own OpenTelemetry Collector (`otel/opentelemetry-collector-contrib:0.166.0`) in front of Grafana LGTM
  (`grafana/otel-lgtm:0.42.0`) in `obs/`. Ports on 127.0.0.1, allocated: Grafana 3000, OTLP 4317 and 4318. Grafana is
  anonymous Admin, local only; retention is one day.
- Processors in order: `memory_limiter` (512 MiB), `resource_detection`, `redaction` (secret-named header
  attributes, emails, bearer tokens, JWTs, tokens and API keys in query strings, brand-prefixed card numbers), `batch`; exporter `otlp_http`. Keel-owned blocks `otel-receivers`
  and `otel-pipelines` are generated from the recorded clients (a Postgres client is scraped through its monitor role).
- Dashboards (RED, Collector) and four burn-rate alerts (availability and latency, 99% within 0.5 s), each with a
  runbook at `obs/runbooks/<alert>.md` (a repository path: Grafana shows it as a dead link unless a team prefixes
  its repository browser URL). The latency alert needs the 500ms SLO bucket kept in the server's
  `application.yml` and only sees servers wired through `wire-otel`. Micrometer's OTLP registry emits no exemplars, so traces are reached by Tempo
  search.
- Skills `telemetry`, `dashboards-and-alerts`, `scaffold` and `refresh`, and a `reviewer` agent. `dev.sh up` waits
  for the Collector and Grafana.
- `obs` gains `grafana/alerting/infra.yaml` (a Keel block of generated alerts), listed in `block_files`. Development
  `obs` folders made before this change lack it: copy `grafana/alerting/infra.yaml` from the plugin's
  `assets/component/skeleton/` into the folder, or `keel upgrade` and `keel wiring record` report
  `missing file <folder>/grafana/alerting/infra.yaml` (for example `missing file obs/grafana/alerting/infra.yaml`).
- Receiver and alert templates are rendered per client kind (`receivers`, `client_alerts` in `stack.json`).
- Receiver and alert templates for Keycloak (`prometheus/<iam folder>` scraping the management port, two alerts).

### keel-kafka (new)
- Local Kafka in `kafka/`: `apache/kafka:4.3.2` (KRaft, one node) and `confluentinc/cp-schema-registry:8.3.3`, which is
  under the Confluent Community License (local development only; plaintext, no authentication). Ports on 127.0.0.1,
  allocated: broker 9092, broker for the Collector 9094, registry 8081. Broker data in a named volume; every `VOLUME`
  path of both images is mounted explicitly, so no anonymous volume is left behind.
- Topics as code in `topics.sh` (project-owned), each with a `<topic>.dlq`; Avro schemas in `schemas/`, the only copy.
  `lib/topics-lib.sh` (Keel-owned, the component's `block_files`) has modes `check`, `list`, `apply`, `register` and
  `history-check`. `apply` never deletes a topic and exits 1 on a partition mismatch; registration checks
  compatibility first. Every subject is `BACKWARD_TRANSITIVE`; `dev.sh up` returns after `setup` applies topics and
  schemas, and shows why when it fails.
- CI job: `check`, then each schema's history at the comparison base is replayed into a throwaway registry and the
  working copy must be compatible with every version. The base is the PR base, the push's `before`, or the merge-base
  with `origin/<default branch>`; with none, the job skips the check with a notice.
- Dead letters keep the original bytes with the reason in headers. Keel ships no replay tool: a project-owned one
  replays byte for byte (the runbook says how).
- Skills `topics-and-schemas`, `producers-and-consumers`, `scaffold` and `refresh`, and a `reviewer` agent.
- Reports to `obs`: `keel-otel` gains the `kafka_metrics` receiver and two alerts, consumer lag and dead letters, in
  `obs/grafana/alerting/infra.yaml`, each linking a runbook in `kafka/runbooks/`.
- Open risk, Linux: the Collector port is published on 127.0.0.1 only, so the `obs` Collector cannot reach it through
  `host-gateway`; scrapes fail and the Kafka alerts stay silent (no data is OK). Untested; see keel-otel's README.
- Existing projects are asked nothing until they add `kafka`.

### keel-keycloak (new)
- Local Keycloak in `iam/`: `quay.io/keycloak/keycloak:26.8.2` as `start-dev --import-realm`, plain HTTP, a
  local-only admin login (development only). Ports on 127.0.0.1, allocated: HTTP 8180, management 9180. Nothing is
  kept between starts (tmpfs, no volume); `dev.sh down` then `up` loads a realm edit (applying it without a restart
  is not offered).
- The realm is code: `realm/<app>-realm.json` is the only copy, project-owned. Test users only in
  `realm/<app>-users-0.json` (`dev-user` has first and last names, which Keycloak 26.8 needs for the password grant).
  The realm file may hold service-account users (no credentials, no email) so client role grants reach production,
  where only the realm file is imported. Secrets are `${NAME}` placeholders filled from `.env` (copied from
  `.env.example` by `dev.sh`; the CI job copies it before the realm check). A one-shot `setup` creates the local-only `dev-cli` client on every `up`.
- The skeleton realm declares `default-roles-<app>` (with Keycloak's own composites, so servers' roles can join it)
  and expires admin events after 7 days (`attributes.adminEventsExpiration`), like login events.
- `lib/realm-check.py` (CI and local) fails wildcard redirects, implicit and password grants, public clients without
  PKCE, literal secrets, long tokens, reusable refresh tokens, brute-force protection off, `master`, ordinary users in
  the realm file, and clients with a flow and a full scope.
- A service-account role must be both held and in the client's scope (`fullScopeAllowed: false`); Keycloak 26.8's admin
  API also needs the `kc-admin-api` audience, which the admin-API client alone takes. These are rules in
  `tokens-and-clients` and the reviewer, not checked by `realm-check.py`.
- `lib/export-realm.sh` uses Keycloak's admin-API partial export through `kcadm.sh` inside the running container
  (`kc.sh export` hits "database file is locked" there; it logs in with the container's bootstrap admin). Normalising
  drops built-in clients, `dev-cli`, ordinary users and secrets, and keeps service-account users, their grants and
  `clientScopeMappings` for kept clients.
- Skills `realm`, `tokens-and-clients`, `scaffold` and `refresh`, and a `reviewer` agent. `/keel-keycloak:refresh` stays
  model-invocable (only `scaffold` is user-run) because `/keel-core:upgrade` invokes it.
- Reports to `obs`: `keel-otel` gains a Keycloak receiver and two alerts, failed sign-ins and account lockouts, each
  linking a runbook in `iam/runbooks/`.
- Open risk, Linux: the management port is published on 127.0.0.1 only, so the Collector cannot reach it through
  `host-gateway`; the Keycloak alerts stay silent. Untested; see keel-otel's README.

### Repository
- Release evals: keel-core, keel-spring-boot and keel-keycloak re-run (the suites whose skills changed since their last
  run); every case meets the bar of 2 of 3 with the plugins. Baseline `docs/history/2026-12-08-release-0.1.2-eval-baseline.md`.
- Evals: keel-keycloak suite and the keel-core `wiring-iam-question` case; baseline
  `docs/history/2026-12-07-slice-3-keycloak-eval-baseline.md`: 3 of 3 with the plugins on all four cases; the
  without-plugins arm ran for two of them only, to stay within the $15 cap.
- Evals: keel-kafka suite and the keel-core `wiring-kafka-obs-question` case; baseline
  `docs/history/2026-12-06-slice-3-kafka-eval-baseline.md`. Its 2026-12-07 rerun, after the add-component change
  above, puts every keel-core case that loads add-component at 3 of 3 with the plugins, `wiring-kafka-obs-question`
  included. `wiring-shared-question`'s option grader now reads only the model's own reply, not the loaded skill's
  text (a tightening: the part 2 pass came from the skill's text).
- Evals: keel-otel suite and the keel-core `wiring-shared-question` case; baseline
  `docs/history/2026-12-06-slice-3-otel-eval-baseline.md`.
- Eval `trigger-change-spec` no longer requires brainstorming when the prompt settles the design up front.
- Evals: new cases for Postgres, wiring and renamed folders, and a new baseline,
  `docs/history/2026-12-06-eval-baseline.md`. Unattended runs pass `--trust-plugin`.
- Roadmap: getting Keel's own CI running on GitHub added under Later.

## 0.1.1 — 2026-12-05

### keel-core
- `change-spec`: only the user approves a spec. A user who waives brainstorming's questions has not waived sign-off;
  Claude asks with `AskUserQuestion` and waits. The `handoff-brainstorming-opt-out` eval checks it.
- The project `CLAUDE.md` states subagent-driven-development's and executing-plans' exits once, in the embedded routing,
  instead of twice. Run `/keel-core:upgrade` to refresh the workflow block.

### Repository
- The overclaims test also reads `docs/design/`, allowing a claim only when it is quoted as a finding.
- Roadmap: a command-aware hook and a leaner stack reviewer added under Later.

## 0.1.0 — 2026-12-05

First release: the walking skeleton, hardened.

### keel-core
- Routing between Keel and Superpowers, injected at session start and repeated in each project's `CLAUDE.md`.
- Skills: help, new-project, product-design, add-component, change-spec, plan-inputs, small-change,
  definition-of-done, checkpoint, upgrade. Agent: spec-reviewer.
- `keel` (new-project, add-component, enable-plugin, upgrade, state, checkpoint) and `keel-specs` (check, pins,
  coverage incl. `--since`, archive).
- Hooks: session-start routing + state + memory restore; capability-spec guard; edit counter; Stop gate on check
  errors and checkpoint reminder.
- Worktree-or-branch preference: asked at the first change, then remembered per project (`keel preference`).
- Project templates with Keel-owned marker blocks; session memory in `.keel/memory/`.

### keel-spring-boot
- The server architecture guide as 12 skills scoped to `server/**`; implementer and reviewer agents; scaffold and
  refresh skills; once-per-session rules digest; server component assets (builds green with `./gradlew check`).

### Workflow and enforcement (keel-core)
- Three lanes, `feature`, `small-change` and `no-behaviour-change`, each a skill with fixed steps checked by `keel gate`.
  Gate facts are recomputed from git and the checked-out tree; evidence lives in `.keel/evidence`, and lane lowering
  and overrides are recorded by you, not Claude (`! keel override ...`).
- `workflow_guard` hook: a heuristic local backstop that denies Claude recording overrides, writing evidence, pushing
  to the default branch, merging on it, opening a PR without a passing gate, and lowering a lane.
- CI gate: runs `keel gate` and the spec checks on pull requests and pushes; resolves refs, skips merged-PR pushes,
  and fails closed when the default branch cannot be resolved.
- Reviews survive squash and rebase; project instructions override Superpowers' finishing exits; the supported Superpowers
  range (7.x) is documented and compatibility-tested, not enforced by Claude Code.
- Language-aware scenario coverage: strict lexer for test sources, nested classes, class-level `@Disabled`, and
  unparseable test files fail closed. Pins, spec and project names are validated.
- Per-branch session memory visible across worktrees; the capability guard sees other worktrees and branches.
- `keel upgrade` delivers workflow, `dev.sh` and settings, and tracks Keel-owned blocks in a ledger (`blocks.json`,
  written only on change); `dev.sh` runs on bash 3.2.
- Trigger-only skill and agent descriptions, in the Superpowers skill structure.
- Docs: an exact table of what is enforced and by what, and what is not.
- Evals: trigger and pressure evals for the lanes, and hand-off evals that start inside a Superpowers skill and check
  it hands over to Keel (plan exits to definition of done, the plan menu and stack implementer, brainstorming's
  opt-out, product design to add-component).
- Routing names Superpowers' plan exits (skip its final review, copy rulings before its workspace goes, definition of
  done before finishing) and loads a lane's skill before proposing the lane.
- Configurable Keel source (`KEEL_REPO`, `--keel-ref`) so CI and projects can pin a tag.

### keel-spring-boot (hardening)
- The implementer follows the Superpowers status and evidence contract; non-preloaded skills are reachable;
  ArchUnit 1.4.1 enforces the domain boundary on Java 25.

### From the sample-project acceptance run and the final review
- Product design starts feature 0's branch and lane and runs on to add-component, so the design, components and
  walking skeleton reach the default branch together, reviewed.
- Coverage counts every Gradle test source set (`src/integrationTest`, `src/*Test`).
- The Spring Boot starter keeps client errors as 4xx (405 with `Allow`, 406, 415, 400 `MALFORMED_REQUEST`, one
  `VALIDATION_ERROR` per field), is named after the app, and applies the JWT-subject rule only with login.
- A review override settles `post-review` when nothing was reviewed; a finished branch hands its next step to the
  default branch in a per-branch file, so merges never conflict and nothing is left to commit after them.
- `keel new-project` records the default branch, so one that is neither `main` nor `master` is found.
- Superpowers' final whole-branch review is replaced by definition of done, and execution rulings are copied into the
  plan before Superpowers deletes its workspace. Refactors route to `/keel-core:no-behaviour-change`.

### Public repository
- LICENSE, CONTRIBUTING, CODE_OF_CONDUCT, SECURITY, third-party notices, and a prepublish check.

### Known issues
- `keel-specs archive` refuses while any other draft change fails `check`.
- Change folder names aren't validated as kebab-case (capability folder names are).
- `workflow_guard` is heuristic: a gated command hidden in a script is out of its reach (a variable as the command
  word is denied for overrides and lane changes). CI re-runs `keel gate`, so it is the second line for gates, but not
  for who recorded an override.
- Review verdicts are recorded by Claude itself: the gate checks that code, spec and stack verdicts were recorded,
  not that the reviews ran.
- Evals run on macOS only, and Gradle cannot run inside the eval sandbox.
- Not enforced anywhere: that a human reviewed the PR, that `/code-review` or `/security-review` ran, and coverage
  thresholds beyond the component build.
