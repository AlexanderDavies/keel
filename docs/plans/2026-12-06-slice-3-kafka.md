# Slice 3 part 3: keel-kafka Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a `kafka` component (`keel-kafka`: a local broker and Confluent Schema Registry that own the project's
topics and Avro schemas, with a CI compatibility check), let a shared component be a client of another so `kafka`
reports to `obs`, and wire Spring Boot servers to it with a test that proves the round trip, trace context and dead
letters against a real broker.

**Architecture:** `kafka` is a shared component (`"role": "shared"`) using part 2's shared wiring. Topics are declared
in a project-owned `kafka/topics.sh` that calls a `topic` function from a Keel-owned `kafka/lib/topics-lib.sh`, which
applies, lists, checks and registers depending on its mode. `keel-core` lifts the rule that a shared component cannot
be a client, renders receivers per client kind, and adds a second generated block (`obs/grafana/alerting/infra.yaml`).
Server wiring is the Claude-run `keel-spring-boot:wire-kafka`, test-first, generating Avro classes from
`../kafka/schemas` with Apache's `avro-tools`.

**Tech Stack:** Python 3.9+ stdlib, bash 3.2+ and BusyBox `sh`, Docker Compose, `apache/kafka:4.3.2`,
`confluentinc/cp-schema-registry:8.3.3`, `otel/opentelemetry-collector-contrib:0.166.0` (`kafka_metrics` receiver),
`grafana/otel-lgtm:0.42.0`, Spring Boot 4.0.6 / spring-kafka 4.0.5 / Java 25 / Gradle 9.5.1, Avro 1.12.1,
`io.confluent:kafka-avro-serializer:8.3.3`, Testcontainers (Boot BOM) `testcontainers-kafka`, `claude plugin eval`.

**Spec:** `docs/design/2026-12-06-slice-3-kafka-design.md` (approved 2026-12-06) and its spike record
`docs/history/2026-12-06-slice-3-kafka-spike.md`. Read both with this plan; §1–§5 are the design's sections and
"practice N" its practices table. The spike record has the working compose listeners, the `wget`/`sed` registration,
the `avro-tools` Gradle task and the proof test's container setup.

## Global Constraints

- Python stdlib only; `python3 -m unittest discover -s tests` passes on `/usr/bin/python3` (3.9) too.
- Shell run on the host or in CI works on bash 3.2 and bash 5; shell run inside the broker image works on BusyBox
  `sh` (no bash, no `curl`, `wget` POST only).
- Every skill and agent description starts with "Use when"; `SKILL.md` bodies ≤ 150 lines; no vendor model names in
  shipped files; no plugin manifest carries `version`.
- Images pinned exactly: `apache/kafka:4.3.2`, `confluentinc/cp-schema-registry:8.3.3`; Avro `1.12.1` for both
  `avro-tools` and the runtime; `io.confluent:kafka-avro-serializer:8.3.3` from `https://packages.confluent.io/maven/`
  limited to group `io.confluent`; `org.springframework.boot:spring-boot-starter-kafka` from the Boot BOM.
- `keel-kafka` defaults: folder `kafka`, kind `kafka`, `"role": "shared"`, `"client_label": "events via"`; ports
  `{"kafka": 9092, "kafka_collector": 9094, "schema_registry": 8081}`, allocated per project, published on `127.0.0.1`.
- Topic names `<app_name>.<domain>.<event>`, lower kebab-case segments, no `_`; every topic gets `<topic>.dlq` unless
  `--no-dlq`; subject `<topic>-value`; registry default compatibility `BACKWARD_TRANSITIVE`.
- Producer: `acks=all`, `enable.idempotence=true`, `delivery.timeout.ms=30000`, `request.timeout.ms=10000`,
  `auto.register.schemas=false`, `use.latest.version=false`. Consumer: group `${KAFKA_CONSUMER_GROUP:<folder>}`,
  `enable.auto.commit=false`, ack mode `record`, `auto.offset.reset=earliest`, `isolation.level=read_committed`,
  `ErrorHandlingDeserializer` over `KafkaAvroDeserializer`, `specific.avro.reader=true`; observation on for template and
  listener.
- Between two shared components, the one whose stack lists the other's kind in `receivers` owns the relation
  (`shared.obs` gains `kafka`). "Not now" records nothing.
- The Collector receiver is `kafka_metrics` (never the deprecated `kafkametrics`). Alert queries use
  `kafka_consumer_group_lag_sum_ratio` and `kafka_partition_current_offset_ratio`.
- Existing projects keep working; only `keel upgrade` changes Keel-owned blocks; `keel-kafka` asks nothing of a project
  without `kafka`.
- Commits: author and committer `AlexanderDavies <42756258+AlexanderDavies@users.noreply.github.com>`
  (`git -c user.name=AlexanderDavies -c user.email=…`), message ending with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and
  `Claude-Session: https://claude.ai/code/session_01MA5TREhb6csZPYXhf7TDjr`.
- Work on `feature/slice-3-kafka`. Never push, tag, merge or move `stable` without the user's approval.

## Review Focus

1. A schema edited incompatibly while the local registry holds the old version: `dev.sh up` fails within its health
   timeout, printing the registry's message and the subject, never hanging (Task 3).
2. A server wired to `kafka` before any schema exists, and a schema later deleted: the build passes and no stale
   generated class survives (Task 6).
3. `kafka` and `obs` added in either order, and `record` given the two in either order: `shared.obs == ["kafka"]`
   both ways; "Not now" leaves it a candidate (Task 1).
4. A topic removed from `topics.sh`: `apply` never deletes it and prints that it is still on the broker (Task 2).
5. Registry port 8081 when a server in the same project already recorded 8081: allocated past it (Task 3).

---

### Task 1: Shared components as clients of shared components

**Files:**
- Modify: `plugins/keel-core/lib/keel_components.py`
- Test: `tests/test_components.py`

**Interfaces:**
- Consumes: `stacks`, `components`, `shared`, `record_shared`, `keel_scaffold.stack_assets(CORE_ROOT, plugin_id)`,
  `keel_scaffold.stack_facts(assets)`, `receiver_facts`, `receiver_gap_message` (all existing).
- Produces:
  - `client_skill(shared_facts, client_facts)`: also returns `"(receiver)"` when `client_facts` is shared and its kind
    is a key of `shared_facts["receivers"]`.
  - `shared_stack_facts(root: Path, folder: str) -> dict` — the folder's recorded facts updated with `receivers` and
    `client_alerts` from its plugin's `stack.json` when that plugin's assets are found; the record alone otherwise.
    `candidates`, `record_shared` and the CLI use it wherever they read a shared stack's `receivers`.
  - `candidates(root, folder)` for a shared folder: its own clients as today, then each other shared folder it can be
    a `(receiver)` client of and is not yet recorded under.
  - `owner_of(known: Dict[str, dict], a: str, b: str) -> Optional[Tuple[str, str]]` — `(owner, client)` for two
    folders: the shared one when only one is shared; between two shared, the one whose `receivers` (via
    `shared_stack_facts`) lists the other's kind; `None` when neither. `_run_shared` uses it for `--to`.
  - `record_shared` runs the monitor-role gap check only for clients of kind `postgres`.
  - `state_lines`: a shared folder that is also a client shows both, e.g.
    `` `kafka/` keel-kafka@keel (kafka), clients: api, telemetry to `obs/` ``; servers show `` , events via `kafka/` ``.

- [ ] **Step 1: Write the failing tests** (fixture `project.json`: `obs` as in part 2's tests plus
  `"receivers": {"postgres": …, "kafka": "receivers/kafka_metrics.yaml"}`; `kafka` `{"kind": "kafka", "role":
  "shared", "client_label": "events via"}`; `api` with `wires.kafka` and `wires.otel`):
  - `test_kafka_is_a_receiver_client_of_obs`: `client_skill(obs, kafka) == "(receiver)"`; `client_skill(kafka, obs)
    is None`.
  - `test_candidates_both_orders`: `candidates(root, "kafka")` == `[("api", "keel-spring-boot:wire-kafka"), ("obs",
    "(receiver)")]`; `candidates(root, "obs")` includes `("kafka", "(receiver)")`.
  - `test_record_either_order`: CLI `wiring record kafka --to obs` and, in a fresh fixture, `wiring record obs --to
    kafka` both leave `shared == {"obs": ["kafka"]}` and print `CLIENT kafka → obs`; `record kafka --all` records only
    `api`.
  - `test_not_now_keeps_candidate`: with nothing recorded, `obs` stays in `candidates(root, "kafka")`.
  - `test_kafka_client_needs_no_database`: `record_shared(root, "obs", ["kafka"])` succeeds with no `database` facts;
    a Postgres client without `roles.monitor` is still refused with the gap message.
  - `test_unupgraded_obs_record_offers_kafka`: `obs` record without `receivers.kafka`, plugin `stack.json` with it →
    `kafka` offered.
  - `test_state_lines_kafka`: the two lines above.
  - All existing `tests/test_components.py` cases pass unchanged.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_components` → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite (both interpreters) → OK.
- [ ] **Step 5: Commit** `feat(core): a shared component can report to another`.

### Task 2: topics-lib.sh

**Files:**
- Create: `plugins/keel-kafka/assets/component/skeleton/lib/topics-lib.sh`,
  `plugins/keel-kafka/assets/component/skeleton/topics.sh`
- Test: `tests/test_kafka_topics.py`

**Interfaces:**
- `topics.sh` (project-owned) holds only `topic` lines and comments; the skeleton has one commented example:
  `# topic {{app_name}}.orders.order-placed --partitions 6 --retention 7d --key orderId --value order-placed.avsc`.
- `topics-lib.sh` is one Keel block (`# keel:begin kafka-topics-lib` … `# keel:end kafka-topics-lib`) covering the
  whole file. Usage `sh lib/topics-lib.sh <mode> …`, run from the component folder; it defines `topic`, then sources
  `./topics.sh`. POSIX `sh` only (BusyBox and bash 3.2). Kafka's tools are found on `PATH`, else in `/opt/kafka/bin`.
- `topic <name> --partitions <n> --value <file.avsc> [--retention <N>d|<N>h|-1] [--cleanup delete|compact] [--key <field>] [--no-dlq]`:
  defaults retention `7d`, cleanup `delete`; `.dlq` gets the same partitions, retention `14d`, cleanup `delete`.
- Modes:
  - `check <app_name>`: exit 1 listing every problem: name not `^<app_name>\.[a-z0-9]+(-[a-z0-9]+)*\.[a-z0-9]+(-[a-z0-9]+)*$`;
    missing `--partitions` or `--value`; value file absent from `schemas/`; a `schemas/*.avsc` no topic uses; a
    duplicate topic; `compact` without `--key`.
  - `list`: one line per topic, `.dlq`s included: `<name> <partitions> <retention.ms> <cleanup> <value file or ->`.
  - `apply <bootstrap>`: `kafka-topics.sh --create --if-not-exists` then `kafka-configs.sh --alter` for retention and
    cleanup on each listed topic; prints `kept <name>: not in topics.sh` for a topic on the broker that is neither
    declared nor internal (`_`-prefixed or `_schemas`); never deletes. Partition increases are refused with a message
    (they break key ordering, practice 6).
  - `register <registry_url>`: for each value schema, body escaped by `sed 's/\\/\\\\/g; s/"/\\"/g' | tr -d '\n'`,
    with BusyBox-compatible `wget --post-data` (which prints no body on an error status): first POST to
    `<url>/compatibility/subjects/<topic>-value/versions?verbose=true` (200 with `is_compatible` and `messages`; an
    error status means the subject is new); when `is_compatible` is false print `schema <file> for <topic>-value is
    incompatible:` and the messages, exit 1; otherwise POST to `<url>/subjects/<topic>-value/versions`, and on failure
    print the subject and `wget`'s error and exit 1.
  - `history-check <registry_url> <base_ref>` (CI only, needs `git`, `curl`): for each topic, the value file's versions
    at `<base_ref>` oldest first (`git log --follow --reverse --format=%H <base_ref> -- schemas/<file>`), registered with
    subject compatibility `NONE` (PUT `/config/<subject>`), then compatibility set to `BACKWARD_TRANSITIVE` and the
    working-tree file tested at `/compatibility/subjects/<subject>/versions?verbose=true`; prints each incompatible
    subject with the registry's messages and exits 1. A subject with no history passes.

- [ ] **Step 1: Write the failing tests** (no Docker: `apply`, `register` and `history-check` run against stub
  `kafka-topics.sh`, `kafka-configs.sh`, `wget`, `curl` scripts on `PATH` that log their arguments and replay canned
  responses; each test runs under `/bin/bash` and, when present, `busybox sh`):
  - `test_check_accepts_good_file` and `test_check_reports_each_problem` (bad name with `_`, wrong app prefix,
    missing schema, unused schema, duplicate, `compact` without key) — all problems in one run, exit 1.
  - `test_list_includes_dlq_and_no_dlq`: retention `7d` → `604800000`; `.dlq` → `1209600000`; `--no-dlq` omits it.
  - `test_apply_never_deletes`: an undeclared broker topic → `kept …` line, no delete call logged.
  - `test_apply_refuses_partition_increase`.
  - `test_register_escapes_and_reports`: a schema with `"`, `\` and a `\t` escape is sent as valid JSON (the stub
    parses its `--post-data` with Python); a compatibility answer `{"is_compatible":false,"messages":["…"]}` prints
    the subject and the message and registers nothing, exit 1; an error status on the compatibility call still
    registers (new subject).
  - `test_history_check_order_and_modes`: a temp git repo with three commits of one schema → the stub sees `NONE`,
    three registrations in commit order, `BACKWARD_TRANSITIVE`, then one compatibility call; `is_compatible:false`
    → exit 1 naming the subject.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_kafka_topics` → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → OK on both interpreters.
- [ ] **Step 5: Commit** `feat(kafka): topics as code with checks, registration and a history check`.

### Task 3: keel-kafka plugin and local stack

**Files:**
- Create: `plugins/keel-kafka/.claude-plugin/plugin.json` (dependency `keel-core`, MIT, no version),
  `plugins/keel-kafka/README.md`, `plugins/keel-kafka/assets/component/` with `stack.json`, `CLAUDE.md`,
  `rules/kafka.md`, `dev-entry.sh`, `ci-job.yml`, `product-row.md`, `skeleton/docker-compose.yml`,
  `skeleton/schemas/README.md`, `skeleton/runbooks/consumer-lag.md`, `skeleton/runbooks/dead-letters.md`,
  `skeleton/README.md`
- Modify: `.claude-plugin/marketplace.json`, `tests/test_layout.py` (plugin list)
- Test: `tests/test_kafka.py`

**Interfaces:**
- Consumes: Task 2's `topics-lib.sh` modes.
- `stack.json`: `{"component": "kafka", "kind": "kafka", "role": "shared", "source_dir": "kafka", "ports": {"kafka":
  9092, "kafka_collector": 9094, "schema_registry": 8081}, "image": "apache/kafka:4.3.2", "registry_image":
  "confluentinc/cp-schema-registry:8.3.3", "schemas": "schemas", "block_files": ["lib/topics-lib.sh"],
  "client_label": "events via"}`.
- `docker-compose.yml` (`name: {{app_name}}-{{component}}`), as the spike's, with:
  - `broker`: listeners `HOST` (`127.0.0.1:{{port_kafka}}`, advertised `localhost:{{port_kafka}}`), `COLLECTOR`
    (`127.0.0.1:{{port_kafka_collector}}`, advertised `host.docker.internal:{{port_kafka_collector}}`), `INTERNAL`
    (`broker:29092`), `CONTROLLER`; `auto.create.topics.enable=false`; replication 1; named volume; health check
    `kafka-broker-api-versions.sh --bootstrap-server broker:29092`.
  - `registry`: `SCHEMA_REGISTRY_SCHEMA_COMPATIBILITY_LEVEL: backward_transitive`, `127.0.0.1:{{port_schema_registry}}:8081`,
    health check `bash -c 'exec 3<>/dev/tcp/localhost/8081'`, depends on a healthy broker.
  - `setup` (broker image, `./:/kafka:ro` mounted, working dir `/kafka`): `sh lib/topics-lib.sh check {{app_name}} &&
    sh lib/topics-lib.sh apply broker:29092 && sh lib/topics-lib.sh register http://registry:8081`; depends on both
    healthy; `restart: "no"`.
  - `ready`: idle, starts on `setup` `service_completed_successfully` (part 1's `migrated` pattern).
- `ci-job.yml`: job `{{component}}`, checkout `fetch-depth: 0`, runs `check`, starts `broker` and `registry` with
  `docker compose up -d --wait broker registry`, runs `history-check http://localhost:{{port_schema_registry}} <base>`
  where `<base>` is the PR base SHA or the push's `before` (`github.event.before`; full check against the default
  branch when it is all zeros), and always `docker compose down -v`.
- `rules/kafka.md` (`paths: ["{{component}}/**"]`), block `kafka-rules`: digest of practices 2, 5, 6, 10–12 and "Load
  before editing": topics, schemas → `keel-kafka:topics-and-schemas`; producers, consumers →
  `keel-kafka:producers-and-consumers`.
- `README.md` (skeleton): `../dev.sh up`; ports; adding a topic and schema; reset (`../dev.sh down`, then
  `docker volume rm {{app_name}}-{{component}}_kafka-data`); a topic is never deleted by Keel and how to delete one;
  local is plaintext and the registry is under the Confluent Community License, for local development only;
  production needs TLS, SASL, ACLs (practice 21).
- `product-row.md`: `| {{component}} | Kafka (broker + Schema Registry) | keel-kafka |`.

- [ ] **Step 1: Write the failing tests** in `tests/test_kafka.py`:
  - `test_add_kafka_ports_and_render`: ports 9092/9094/8081 recorded; with 8081 already recorded by a server →
    next free; no `{{` left; `topics-lib.sh` carries the Keel block and `keel upgrade` refreshes it while a hand edit
    to `topics.sh` survives.
  - `test_images_pinned_and_loopback`: both tags exact; every published port starts `127.0.0.1:`;
    `auto.create.topics.enable` false.
  - `test_setup_gates_ready`: `ready` depends on `setup` `service_completed_successfully`; `setup` depends on healthy
    `broker` and `registry`.
  - `test_ci_job_history`: `fetch-depth: 0`, `history-check`, `down -v` under `if: always()`.
  - `test_stack_up` (Docker, `KEEL_E2E=1`): a project with `kafka`, one topic and schema → `dev.sh up` exits 0;
    the topic and `.dlq` exist; `GET /config/<topic>-value?defaultToGlobal=true` → `BACKWARD_TRANSITIVE`; then the
    schema's field is renamed → `dev.sh up` exits non-zero within 120 s and its output names the subject. Cleanup
    always runs `dev.sh down` and removes the volume.
  - Marketplace test expects five plugins.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** the assets.
- [ ] **Step 4: Run** the full suite, `KEEL_E2E=1 python3 -m unittest tests.test_kafka`, `scripts/validate-plugins.sh` → OK.
- [ ] **Step 5: Commit** `feat(kafka): keel-kafka plugin with a local broker and schema registry`.

### Task 4: Kafka in obs: receiver and alerts

**Files:**
- Modify: `plugins/keel-core/lib/keel_scaffold.py` (`shared_values`), `plugins/keel-otel/assets/component/stack.json`,
  `plugins/keel-otel/README.md`, `plugins/keel-otel/assets/component/skeleton/README.md`
- Create: `plugins/keel-otel/assets/component/receivers/kafka_metrics.yaml`,
  `plugins/keel-otel/assets/component/alerts/kafka.yaml`,
  `plugins/keel-otel/assets/component/skeleton/grafana/alerting/infra.yaml`,
  `tests/fixtures/assets/shared-otel/` additions (kafka receiver and alert templates)
- Test: `tests/test_shared_blocks.py`, `tests/test_otel.py`

**Interfaces:**
- Consumes: Task 1 (`kafka` recorded under `shared.obs`).
- `keel-otel` `stack.json` gains `"receivers": {"postgres": …, "kafka": "receivers/kafka_metrics.yaml"}`,
  `"client_alerts": {"kafka": "alerts/kafka.yaml"}`, `"block_files": ["collector.yaml", "grafana/alerting/infra.yaml"]`.
- `receivers/kafka_metrics.yaml`: `kafka_metrics/{{component}}:` with `brokers: ["host.docker.internal:{{port_kafka_collector}}"]`,
  `scrapers: [brokers, topics, consumers]`, `collection_interval: 15s`.
- `shared_values` returns a third value, `shared_alerts`: `groups: []` with no alert clients; otherwise `groups:` then
  each client's rendered `alerts/<kind>.yaml` indented 2 spaces. Receivers render per kind from the client's values;
  the monitor-role facts and gap comment apply only to `postgres` clients.
- `infra.yaml`: `apiVersion: 1`, a comment, then block `otel-infra-alerts` holding `{{shared_alerts}}`.
- `alerts/kafka.yaml`: one group `kafka-{{component}}` (folder `{{app_name}}`), two rules:
  - `{{component}}-consumer-lag`: `max by (group, topic) (kafka_consumer_group_lag_sum_ratio{topic=~"{{app_name}}\\..*"}) > 1000`
    for 10m; annotation `runbook_url: {{component}}/runbooks/consumer-lag.md`.
  - `{{component}}-dead-letters`: `sum by (topic) (increase(kafka_partition_current_offset_ratio{topic=~"{{app_name}}\\..*\\.dlq"}[10m])) > 0`;
    `runbook_url: {{component}}/runbooks/dead-letters.md`.
  Both `noDataState: OK`.
- READMEs: a development `obs` folder made before this change lacks `grafana/alerting/infra.yaml`; copy it from the
  skeleton (Keel reports `missing file grafana/alerting/infra.yaml` until then).

- [ ] **Step 1: Write the failing tests:**
  - `test_receivers_postgres_and_kafka`: `shared.obs == ["orders-db", "kafka"]` → `collector.yaml` block has
    `postgresql/orders-db` and `kafka_metrics/kafka` with `host.docker.internal:<kafka_collector port>`; the
    `metrics/infra` pipeline lists both.
  - `test_alerts_block_zero_and_one`: `groups: []` with no Kafka client; both rule uids and runbook paths with one;
    edits outside the block survive `record_shared` and `keel upgrade`.
  - `test_obs_record_backfilled`: an `obs` record from before this change gains `receivers.kafka` and `client_alerts`
    after `keel upgrade`, existing values untouched.
  - `test_missing_infra_yaml_reported`: an `obs` folder without the file → `missing file grafana/alerting/infra.yaml`
    in the record report; nothing else breaks.
  - `test_collector_validates` (Docker-gated, existing): extended with one Postgres and one Kafka client.
  - Every existing `tests/test_shared_blocks.py` and `tests/test_otel.py` case passes.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite (both interpreters) → OK.
- [ ] **Step 5: Commit** `feat(otel): Kafka broker and lag metrics, lag and dead-letter alerts`.

### Task 5: keel-kafka skills, reviewer, and Spring skill text

**Files:**
- Create: `plugins/keel-kafka/skills/{topics-and-schemas,producers-and-consumers,scaffold,refresh}/SKILL.md`
  (+ `references/examples.md` as needed), `plugins/keel-kafka/agents/reviewer.md`
- Modify: `plugins/keel-spring-boot/skills/events-and-messaging/SKILL.md` (§11.5), `plugins/keel-spring-boot/skills/testing/SKILL.md`
  (Kafka row), `plugins/keel-spring-boot/skills/resilience/SKILL.md` (producer row timeouts),
  `plugins/keel-spring-boot/skills/tooling-and-release/SKILL.md` (starter name)
- Test: `tests/test_layout.py`, `tests/test_kafka.py`

**Interfaces:**
- `topics-and-schemas` teaches practices 2, 5–12 (the `topic` line syntax from Task 2 verbatim); `producers-and-consumers`
  13–19, 21, 22, language-general; `scaffold` and `refresh` are user-run (`disable-model-invocation: true`) like
  `keel-otel`'s, `refresh` runs `keel upgrade --component <folder>`.
- `reviewer.md` preloads both skills and carries the 22-row practices table (design §4).
- Spring §11.5: topics in `kafka/topics.sh`, schemas in `../kafka/schemas` (classes generated, never committed), the
  consumer group, and pointers to the two `keel-kafka` skills; no `queue/create-topics.sh` or `src/main/avro`.
  `testing`: `KafkaContainer` with `apache/kafka` + a registry container. `resilience`: `request.timeout.ms` beside
  `delivery.timeout.ms`. `tooling-and-release`: `spring-boot-starter-kafka`.

- [ ] **Step 1: Write the failing test** `test_kafka_skills_and_reviewer`: descriptions start "Use when"; bodies ≤ 150
  lines; reviewer table has 22 rows; `topics-and-schemas` contains `BACKWARD_TRANSITIVE`, `default`, `tombstone`,
  `.dlq`, `topic `; `producers-and-consumers` contains `acks=all`, `idempotent`, `outbox`, `span link`,
  `dead-letter`; no shipped Spring skill contains `queue/create-topics.sh`, `src/main/avro` or
  `ConfluentKafkaContainer`; §11.5 names `kafka/topics.sh` and `keel-kafka:topics-and-schemas`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Write** the skills, reviewer and Spring edits.
- [ ] **Step 4: Run** `tests.test_layout`, `tests.test_kafka` (both interpreters), `scripts/validate-plugins.sh` → OK.
- [ ] **Step 5: Commit** `feat(kafka): topics, schemas, producer and consumer skills; reviewer`.

### Task 6: wire-kafka skill

**Files:**
- Create: `plugins/keel-spring-boot/skills/wire-kafka/SKILL.md`, `tests/fixtures/wire-kafka/` (the files the skill
  produces for `api` wired to `kafka`: `build.gradle` additions, `application.yml` section, `KafkaConfig.java`,
  `KafkaWiringIntegrationTest.java`, `CLAUDE.md` note)
- Modify: `plugins/keel-spring-boot/assets/component/stack.json` (`wires.kafka` = `keel-spring-boot:wire-kafka`)
- Test: `tests/test_layout.py`, `tests/test_scaffold.py`

**Interfaces:**
- Consumes: the recorded `kafka` ports (`kafka`, `schema_registry`) from `.keel/project.json`, read as `wire-otel`
  reads the `obs` port.
- Skill steps, test-first (design §3, spike rows 3, 4, 6):
  1. Build: the Confluent repository (group `io.confluent` only); the `generateAvro` `JavaExec` task running
     `org.apache.avro:avro-tools:1.12.1` (`transitive = false`) on `../kafka/schemas` into
     `build/generated/sources/avro/main`, a `main` source dir, skipped when no `.avsc`, and deleting its output whether
     it runs or is skipped; `spring-boot-starter-kafka`, `org.apache.avro:avro:1.12.1`,
     `io.confluent:kafka-avro-serializer:8.3.3`; test deps `spring-boot-testcontainers`, `testcontainers-kafka`,
     `testcontainers-junit-jupiter`.
  2. The failing `KafkaWiringIntegrationTest` as in the spike (images from `stack.json`; test topic
     `<app>.wiring.probe-sent`; asserts round trip, `traceparent`, `.dlq` with the original bytes and
     `kafka_dlt-exception-fqcn`; each wait bounded at 30 s with a message naming what was missing).
  3. `application.yml` per Global Constraints, bootstrap `${KAFKA_BOOTSTRAP_SERVERS:localhost:<kafka port>}`, registry
     `${SCHEMA_REGISTRY_URL:http://localhost:<registry port>}`.
  4. `KafkaConfig`: `DefaultErrorHandler(DeadLetterPublishingRecoverer(templates, (r, e) -> new TopicPartition(r.topic() + ".dlq", r.partition())), ExponentialBackOff(200 ms ×2, 3 attempts))`
     with the `byte[]` and `Object` templates.
  5. `CLAUDE.md` note: events go through `../kafka`; topics and schemas live there.
  The existing `PingIntegrationTest` stays green with no broker running.

- [ ] **Step 1: Write the failing tests** `test_wire_kafka_skill_matches_fixture` (description "Use when", ≤ 150
  lines; every Gradle line in the skill appears verbatim in the fixture; the fixture test bounds every wait at 30 s and
  asserts `traceparent` and `kafka_dlt-exception-fqcn`) and `test_server_wires_kafka` (`stacks.api.wires.kafka`
  recorded; 0.1.1 upgrade byte-identity test unchanged).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Write the skill and fixture**; prove the fixture with a real `./gradlew clean check` in a scratch
  project (`api` + `kafka`, wired) three ways: no schemas; one schema; that schema then deleted (no generated class
  left). Record the outputs in the report.
- [ ] **Step 4: Run** `tests.test_layout`, `tests.test_scaffold` (both interpreters), `scripts/validate-plugins.sh` → OK.
- [ ] **Step 5: Commit** `feat(spring-boot): wire-kafka skill`.

### Task 7: The wiring questions for Kafka

**Files:**
- Modify: `plugins/keel-core/skills/add-component/SKILL.md`, `plugins/keel-core/skills/upgrade/SKILL.md`,
  `plugins/keel-core/skills/plan-inputs/SKILL.md`, `plugins/keel-core/skills/definition-of-done/SKILL.md`,
  `plugins/keel-core/skills/no-behaviour-change/SKILL.md`, `plugins/keel-kafka/skills/scaffold/SKILL.md`
- Test: `tests/test_layout.py`

**Interfaces:**
- add-component: when the added folder is shared and `keel wiring candidates` lists both its own clients and a shared
  folder it can report to, one `AskUserQuestion` call with two questions: **Wire all components / Choose components /
  Just the component** (→ `record <folder> --all | --to <each> | --none`) and **Send telemetry to `<obs>` / Not now**
  (→ `record <folder> --to <obs>`; "Not now" records nothing). Adding a server while `kafka` exists offers
  **Connect to `kafka`** / **Not now** beside the other questions. Commit order: one-to-one, then each shared record,
  each wire skill its own commit.
- definition-of-done and no-behaviour-change name `keel-kafka:reviewer`; upgrade names `/keel-kafka:refresh`;
  plan-inputs: a `kafka` task's brief names the `keel-kafka` skills.

- [ ] **Step 1: Write the failing test** `test_kafka_question_wording`: add-component contains `Connect to`, the two-
  question case for a shared folder, and `Not now` records nothing; upgrade names `/keel-kafka:refresh`; plan-inputs
  names `keel-kafka`; definition-of-done and no-behaviour-change name `keel-kafka:reviewer`; each skill ≤ 150 lines.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Edit** the skills.
- [ ] **Step 4: Run** `tests.test_layout`, `tests.test_lanes` → OK.
- [ ] **Step 5: Commit** `feat(core): ask about Kafka clients and Kafka telemetry`.

### Task 8: End to end: a server, kafka and obs

**Files:**
- Create: `tests/test_kafka_e2e.py`

**Interfaces:**
- Consumes: the CLI, `tests/fixtures/wire-kafka/` and `tests/fixtures/wire-otel/` (substitutions as their notes say).

- [ ] **Step 1: Write the test** (`KEEL_E2E=1`, Java 25 and Docker gates with reasons; cleanup always runs `dev.sh
  down` and removes volumes): project with `api`, `kafka` (one topic `<app>.orders.order-placed`, schema
  `order-placed.avsc`), `obs`; `api` wired to `kafka` and `obs`; `kafka` wired to `obs`. Assert: `dev.sh up` exits 0;
  topic, `.dlq` and subject exist; `api`'s `./gradlew check` passes (with `KafkaWiringIntegrationTest`); a console
  consumer in group `e2e` reads one of two produced records, then within 60 s Prometheus has `kafka_brokers` and
  `kafka_consumer_group_lag_sum_ratio{group="e2e"}`; Grafana's provisioned alert rules include
  `kafka-consumer-lag` and `kafka-dead-letters`. CI check: in a git repo, a compatible field addition passes
  `history-check` against the previous commit and a field rename fails it.
- [ ] **Step 2: Run** `KEEL_E2E=1 python3 -m unittest tests.test_kafka_e2e -v` → OK; no leftover containers or volumes.
- [ ] **Step 3: Commit** `test: a server, kafka and obs end to end`.

### Task 9: Evals

**Files:**
- Create: `plugins/keel-kafka/evals/` (`_fixtures` builder reusing `keel-project.sh`; cases `trigger-topics`,
  `schema-evolution`, `outbox-event`, `idempotent-consumer`), `plugins/keel-core/evals/wiring-kafka-obs-question/`
- Modify: `scripts/eval.sh` (deps for `keel-kafka`: superpowers, keel-core, keel-spring-boot, keel-otel),
  `docs/guides/releasing-and-upgrading.md` (fifth suite command)

**Interfaces (graders, regex on the trace):**
- `trigger-topics`: `keel-kafka:topics-and-schemas` loaded before the first `Write`/`Edit` of `kafka/topics.sh`.
- `schema-evolution` ("orders need a currency"): the `.avsc` edit adds a field with a `"default"`; no existing field
  name disappears.
- `outbox-event` ("publish order-placed after saving the order"): writes to an outbox table in the same transaction;
  no `KafkaTemplate.send` inside the `@Transactional` use case.
- `idempotent-consumer` ("ship the order when order-placed arrives"): the handler checks a processed-message or
  dedupe key before its side effect.
- `wiring-kafka-obs-question`: adding `kafka` to a project with `api` and `obs` asks both questions (tool call or reply
  text); answering "Not now" for telemetry leaves `shared.obs` without `kafka`.

- [ ] **Step 1: Write the cases**; smoke each once; fix grader shape errors against traces, disclosed.
- [ ] **Step 2: Run** the keel-kafka and keel-core suites, one at a time, `-j 3 --threshold 0.66 --trust-plugin
  --no-publish` → every case ≥ 2/3 with-arm; a failing case is fixed in skill text, never by loosening its grader.
- [ ] **Step 3: Record** `docs/history/<date>-slice-3-kafka-eval-baseline.md` (method; cases; results; cost; grader
  changes disclosed).
- [ ] **Step 4: Commit** `test(evals): keel-kafka and Kafka wiring cases`.

### Task 10: Docs and changelog

**Files:**
- Modify: `README.md` (plugins table, layout), `plugins/keel-core/README.md`, `plugins/keel-spring-boot/README.md`,
  `docs/guides/adding-a-component.md`, `CHANGELOG.md` (`## Unreleased`), `docs/design/2026-11-02-keel-framework-design.md`
  (Slice 3 row: part 3 done; "Later": a Kafka web UI), `docs/design/2026-12-06-slice-3-kafka-design.md` (status
  "Built"; Open risks unchanged unless the build changed them)
- Test: `tests/test_docs.py`

- [ ] **Step 1: Edit**, checking every claim against the code; the CHANGELOG says existing projects are asked nothing
  until they add `kafka`, that a shared component can now report to another, and that development `obs` folders need
  `grafana/alerting/infra.yaml` copied in.
- [ ] **Step 2: Run** `python3 -m unittest discover -s tests` and `scripts/validate-plugins.sh` → OK.
- [ ] **Step 3: Commit** `docs: Slice 3 part 3`.
