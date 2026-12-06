# Slice 3, part 3: keel-kafka — Design

- **Date:** 2026-12-06
- **Status:** Built (2026-12-06); the rows below marked "Built:" record where the build differs from the approved text
- **Builds on:** `main` at 59bd9cc (Slice 3 part 2: `keel-otel` and shared wiring),
  `docs/design/2026-12-06-slice-3-otel-design.md`
- **Source material:** the Spring Boot `events-and-messaging` skill §11.4–11.5 (topic names, Avro, outbox, DLQ), the
  `resilience` skill's producer and consumer rows, and the `testing` skill's Kafka row. Nothing Kafka exists in the
  Spring skeleton yet, and the `queue/create-topics.sh` the skill names does not exist.

## Why

Slice 3 adds the infrastructure a Spring Boot server runs against, one plugin at a time: Postgres, then OpenTelemetry,
now Kafka, then Keycloak. The Spring skills already teach Kafka conventions, but nothing gives a project a broker, a
schema registry or a single home for its event contracts. Today each server would keep its own copy of the schemas
it produces or consumes, and copies drift apart unnoticed until a consumer fails at runtime.

`keel-kafka` supplies the local broker and registry, makes the `kafka/` folder the one owner of topics and schemas,
checks schema compatibility in CI, and wires servers to it test-first.

## Goals

1. **`keel-kafka`** adds a `kafka` component: a local single-node broker and a schema registry, started by
   `../dev.sh up`, which returns only once the topics exist and the schemas are registered.
2. **Kafka owns the contracts.** Every topic is declared in `kafka/topics.sh`; every message value has an Avro schema in
   `kafka/schemas/`. Servers compile against those files; nobody keeps a copy.
3. **A breaking schema change fails CI**, by checking each changed schema against all of its earlier versions in git
   history (`BACKWARD_TRANSITIVE`).
4. **Servers wire to it** through shared wiring: `kafka` is a shared component, like `obs`. `keel-spring-boot:wire-kafka`
   makes a server a client and proves it against a real broker and registry.
5. **Kafka reports to `obs`.** When both exist, `kafka` can be a client of `obs`: the Collector scrapes broker and
   consumer-lag metrics, and Grafana alerts on lag and on dead letters, each alert linking a runbook.
6. **The 22 practices** below are taught, applied by the wiring, and checked by a reviewer.
7. **Nothing changes for existing projects** beyond what `keel upgrade` refreshes; a project without `kafka` is asked
   nothing.

## Non-goals

- Production Kafka (a managed cluster, TLS, SASL, ACLs, multi-broker replication). The skills say what production
  needs (practice 21); only the local stack is set up.
- Registering schemas in a production registry. Locally `dev.sh up` registers them; CI checks compatibility; a deploy
  pipeline's registration step is the project's own.
- Kafka Streams, Connect, ksqlDB, exactly-once transactions across topics.
- A Kafka web UI (goes in the framework design's "Later" table).
- Several `kafka` components in one project.
- Wiring non-Spring clients (other server stacks add their own `wires.kafka` skill later).

## Anti-goals

| Failure | Guardrail |
|---------|-----------|
| A schema change breaks a running consumer | `BACKWARD_TRANSITIVE` on every subject; CI replays each schema's git history into a throwaway registry and fails on an incompatible change; producers never auto-register |
| Two copies of one contract drift | Schemas live only in `kafka/schemas/`; servers generate classes from them at build time and check none in |
| A message is silently lost | Idempotent producer, `acks=all`, a failed send is an error; consumers commit after processing; undecodable or exhausted messages go to the topic's dead-letter topic with the reason in headers; nothing is skipped silently |
| Topics appear by accident | `auto.create.topics.enable=false` on the local broker; topics come only from `kafka/topics.sh` |
| Personal data spreads through the log | No personal data in keys or headers; schemas mark personal fields; retention is the shortest that serves |
| Keel overwrites what the project wrote | `topics.sh`, `schemas/` and runbooks are project-owned; only Keel-marked blocks and Keel's helper scripts are refreshed |
| Wiring the user didn't ask for | As parts 1 and 2: only after the user picks it; "just the component" touches nothing else |

## Decisions — yours

| Decision | Choice |
|----------|--------|
| Practices | All 22 below, as proposed |
| Who owns the contracts | **Approach A**: Kafka owns them (below) |
| Schema registry | **Confluent Schema Registry** (Confluent Community License; pinned, local development only) |

## Decisions — my calls (check these)

| Decision | Choice | Why |
|----------|--------|-----|
| Broker | `apache/kafka` (the Apache project's official image), single node, KRaft combined mode, pinned exactly; `auto.create.topics.enable=false`; replication factor 1 for internal topics | Practice 1; no ZooKeeper; the same image the proof test uses |
| Registry image | `confluentinc/cp-schema-registry`, pinned exactly, a major compatible with the broker's Kafka version, storing its schemas in the local broker | Your choice; the registry needs a broker for its `_schemas` topic anyway |
| Ports | Broker for apps 9092, broker for the Collector 9094, registry 8081; allocated per project like every component's ports, all published on `127.0.0.1` | As `obs`. Kafka advertises a listener address to clients, so the Collector (reaching the broker through `host.docker.internal`) needs its own listener that advertises that name |
| Default folder and kind | Folder `kafka`, kind `kafka`, `"role": "shared"` | Matches the conventions in the practices and the skill text |
| How topics are declared | `kafka/topics.sh`, project-owned, one line per topic calling a `topic` function: `topic <app>.orders.order-placed --partitions 6 --retention 7d --key orderId --value order-placed.avsc`. The function comes from Keel's `kafka/lib/topics-lib.sh`, which applies, lists or checks depending on how it is sourced | Plain shell: no YAML parser in the broker image, CI or `dev.sh`; the declarations stay readable and diffable. One file drives creation, registration, the CI checks and the dead-letter topics |
| Dead-letter topics | Each declared topic gets `<topic>.dlq` automatically (same partitions, longer retention, `--no-dlq` to opt out); its value is the original bytes, its headers carry the reason | Practice 16; Spring's dead-letter recoverer publishes to a per-topic `.dlq` by default with matching partitions, so ordering per key is kept for replay. Built: `wire-kafka`'s recoverer has a `byte[]` template for undecodable records and maps the Avro template's subject `<topic>.dlq-value` to `<topic>-value`; Keel ships no replay tool, a project-owned one replays byte for byte |
| Topic name check | `topics-lib.sh check` fails a name that isn't `<app_name>.<domain>.<event>` in lower kebab-case (no `_`: Kafka's metric names collide `.` and `_`), a topic without a value schema, or a schema file not used by any topic | Practices 5 and 10, enforced rather than taught only |
| Subject naming | Topic name strategy: subject `<topic>-value`; keys are strings and have no subject | The Confluent default; one schema per topic |
| How the stack starts | Compose: `broker` (health check through `kafka-broker-api-versions.sh`), `registry` (health check on `/subjects`), a one-shot `setup` from the broker image that runs `topics-lib.sh apply` (create topics with `--if-not-exists`, then alter their configs to match), then registers every schema through the registry's REST API (BusyBox `wget` POST; the registry's default compatibility is `BACKWARD_TRANSITIVE` through `SCHEMA_REGISTRY_SCHEMA_COMPATIBILITY_LEVEL`, since the broker image's `wget` cannot PUT), then an idle `ready` service that starts only once `setup` exits 0. Built: `topics-lib.sh` modes are `check`, `list`, `apply`, `register`, `history-check`; `apply` exits 1 on a partition mismatch; registration checks compatibility first; `dev.sh up` (keel-core, every component) prints the last 50 log lines of failed containers | Part 1's `migrated` pattern: `docker compose up --wait` returns only when everything is applied, and fails when a topic or schema fails |
| Data | Broker data in a named volume, so topics, messages and registered schemas survive `../dev.sh down`; the README says how to reset | Developers replay and inspect messages across restarts; registration is idempotent. Built: every `VOLUME` path of the broker and registry images is mounted (the data in the named volume, the rest as tmpfs), so no anonymous volume is left behind |
| CI | The `kafka` job runs `topics-lib.sh check`, then starts the broker and registry. For each topic's schema file it registers the versions on the comparison base (the PR base, or the push's `before` on the default branch, as the existing `specs` job resolves it), oldest first, following renames (`git log --follow --reverse <base> -- <file>`), with the subject's compatibility `NONE` while loading history. It then sets `BACKWARD_TRANSITIVE` and asks the registry whether the working-tree version is compatible. A schema new on this branch has no history and passes; a topic whose `--value` changes to a different file is checked against the old file's history. Checkout with full history. Built: when the PR base or push `before` is not a commit (a new branch, a force-push), the base is the merge-base with `origin/<default branch>`; with none, the job skips with a notice | The only way to check `BACKWARD_TRANSITIVE` without a shared registry. Loading history with `NONE` means a bad old commit can't block every later build, and checking against the base rather than the branch's own intermediate commits means a mistake fixed before merge doesn't count. Every Keel CI job already runs on every push, so servers rebuild when `kafka/schemas` changes without any path filter |
| Avro in servers | `wire-kafka` adds a Gradle `JavaExec` task running Apache's `avro-tools` (same Avro version as the runtime, non-transitive) that generates specific-record classes from `../kafka/schemas` into `build/generated/sources/avro/main`, a `main` source directory; skipped (and its output cleared) when there are no schemas; nothing generated is committed | Practice 10: one source of truth. The spike found the usual Avro Gradle plugin archived since 2023 with an older compiler; Apache's own compiler needs no third-party plugin. Built: `generateAvro` uses `avro-tools` with a separate `Delete` task for the output (a delete inside `onlyIf` defeats Gradle's up-to-date check), and `checkstyleMain` covers only `src/main/java` |
| Serializers | Confluent `kafka-avro-serializer` (from Confluent's Maven repository, added to `repositories`), `auto.register.schemas=false`, `use.latest.version=false`, `specific.avro.reader=true`; the value deserializer wrapped in Spring's `ErrorHandlingDeserializer` | Practices 10 and 16; the registry resolves the id for the exact schema the class was generated from |
| Producer settings | `enable.idempotence=true`, `acks=all`, `delivery.timeout.ms` 30 s with `request.timeout.ms` 10 s (Kafka requires delivery ≥ linger + request); sends are awaited or their failure is propagated, never only logged | Practice 13 |
| Consumer group | `spring.kafka.consumer.group-id` = `${KAFKA_CONSUMER_GROUP:<component folder>}`: one group per server, so two servers each get every event and lag is reported per server | Two servers sharing a group by accident would split events between them; the folder is already the server's `service.name` |
| Consumer settings | `enable.auto.commit=false` with the container's record ack mode, `auto.offset.reset=earliest`, `DefaultErrorHandler` with bounded exponential backoff (3 attempts) then `DeadLetterPublishingRecoverer` to `<topic>.dlq`; `isolation.level=read_committed` | Practices 15 and 16 |
| Observation | `spring.kafka.template.observation-enabled` and `spring.kafka.listener.observation-enabled` true (names verified in part 2) | Practice 19; `traceparent` rides in the record headers |
| Proof test | `wire-kafka` adds `KafkaWiringIntegrationTest`: Testcontainers `KafkaContainer` on the same `apache/kafka` tag as `stack.json` and a registry container on a shared network. With a throwaway test topic and a schema the test registers itself, it sends one record through the app's own producer settings and receives it through its consumer settings, then asserts the value round-trips, the record carries a `traceparent` header, and a record with undecodable bytes lands on the test topic's `.dlq` with the exception header | Mirrors parts 1 and 2: the wiring is proven against the real thing. A wiring test can't depend on the project's own schemas, which may not exist yet |
| Kafka as an `obs` client | Core change: a shared component may be a client of another shared component when the second lists its kind in `receivers`; then `client_skill` returns `"(receiver)"` as for infrastructure. `keel-otel`'s `stack.json` gains `receivers.kafka` = `receivers/kafka_metrics.yaml` (the contrib `kafka_metrics` receiver: brokers, topics, consumer groups) | Practice 4. The rule was there only because nothing needed it; lifting it is a one-place change with the same record and render paths |
| Receiver values per kind | `shared_values` stops assuming Postgres facts: each client kind's template renders from that client's values (its ports, `app_name`), and only Postgres keeps its monitor-role gap check | Today `receiver_facts` requires `database` and `roles.monitor`, which a Kafka client doesn't have |
| Kafka alerts | `keel-otel` gains a second generated block, in a new file `obs/grafana/alerting/infra.yaml` shipped in the `obs` skeleton (project-owned outside its Keel block), rendered from per-kind alert templates (`stack.json` `client_alerts`: `kafka` = `alerts/kafka.yaml`): consumer lag above a threshold for 10 minutes, and any dead-letter topic receiving messages. Each links `<kafka folder>/runbooks/<alert>.md`, which `keel-kafka`'s skeleton provides (lag, dead letters, with how to replay from `.dlq`) | Practice 20. Alerts appear only when Kafka is wired to `obs`, without editing project-owned alert files. Built: development `obs` folders copy `grafana/alerting/infra.yaml` in |
| `keel state` | `kafka/ keel-kafka@keel (kafka), clients: api, worker, telemetry to obs/`; on each server `, events via kafka/` | Same shape as `obs`; `client_label` = `events via` |
| Skills | `keel-kafka:topics-and-schemas` (practices 2, 5–12), `keel-kafka:producers-and-consumers` (13–19, 22, language-general), `scaffold`, `refresh`; agent `keel-kafka:reviewer` checking the practices table. Spring's `events-and-messaging` §11.5 keeps the Spring specifics and points to these for the general rules; its `queue/create-topics.sh` and `src/main/avro/` references change to `kafka/topics.sh` and `../kafka/schemas`. The `testing` skill's Kafka row changes from `ConfluentKafkaContainer` to `KafkaContainer` with the `apache/kafka` image | As `keel-otel`: general rules in the component's plugin, stack specifics in the stack's |

## Approaches considered (who owns the contracts)

| Approach | How | Trade-off |
|----------|-----|-----------|
| **A. Kafka owns the contracts (chosen)** | `kafka/` holds broker, registry, `topics.sh` and `schemas/`; CI checks compatibility there; `wire-kafka` generates classes from `../kafka/schemas` | One copy of every contract, and the compatibility check sees all of them. A server's build reads a folder outside its own, so a server built alone (a separate repository later) would need the schemas published as an artifact |
| B. Producers own the contracts | `kafka/` runs only broker and registry; each server keeps its schemas and topics; Keel collects topics from servers | Consumers need copies of producers' schemas, which drift; only the registry tells the truth, at runtime. Works against practices 2, 10 and 11 |
| C. One-to-one wiring like Postgres | One server per broker | Wrong shape: many services share a broker |
| D. A broker with no component | Just a compose file | Gives up topics as code, the CI check and the skills |

The user picked A.

## Design

### 1. Shared-of-shared wiring (keel-core)

- **Who is the owner.** Between two shared components, the one whose stack lists the other's kind in `receivers` owns
  the relation: `kafka` is recorded as a client of `obs` (`shared.obs` gains `kafka`), never the reverse.
- `client_skill(shared_facts, client_facts)`: when the client is itself shared and its kind is in the shared stack's
  `receivers`, return `"(receiver)"`. A shared client with no receiver template is still refused.
- **Where `receivers` is read from.** `candidates`, `client_skill` and `record_shared` read the shared stack's
  `receivers` and `client_alerts` from its plugin's `stack.json` (as rendering already does), not from the project
  record, so an `obs` recorded before this change offers Kafka without an upgrade first. The record still keeps the
  facts for `keel state`.
- `candidates(root, folder)` for a shared folder: its own possible clients, as today, **plus** the shared folders it
  could be a client of (today it returns before checking those). So adding `kafka` when `obs` exists offers **Wire all
  components / Choose components / Just the component** for `kafka`'s clients and, as a second question in the same
  `AskUserQuestion` call, **Send telemetry to `obs` / Not now**. `record kafka --all` covers only `kafka`'s own
  clients; reporting to `obs` is always the second question, recorded as `record kafka --to obs`. In the other order
  (`obs` added after `kafka`), `record obs --all` also covers only non-shared clients (R15): `kafka` is asked as its own
  question, **Send `kafka` telemetry to `obs` / Not now**, recorded the same way, so both orders give one result.
- **"Not now"** records nothing, as in part 2: the offer comes back the next time a component is added or `obs` is
  re-wired, and `keel wiring candidates` keeps listing it. No new record key.
- **The CLI** (`_run_shared`): with two shared folders, `record <a> --to <b>` resolves the owner by the rule above
  (whichever order they're given), and refuses when neither lists the other.
- **Receiver facts per kind.** The monitor-role check (`receiver_facts`, `receiver_gap_message`) runs only for clients
  whose kind is `postgres`, in both `record_shared` and `shared_values`. Other kinds render from the client's own values
  (ports, `app_name`, folder).
- `shared_values` gains a second generated value, `shared_alerts`, rendered from `client_alerts` templates into the
  Keel block of `grafana/alerting/infra.yaml` (added to `keel-otel`'s `block_files`). The file ships in the `obs`
  skeleton from now on. `keel-otel` is unreleased, so only development `obs` folders lack it: there `keel upgrade` and
  `record` report `missing file grafana/alerting/infra.yaml` (today's behaviour), and the `keel-otel` README says to
  copy it from the skeleton.
- `keel upgrade` backfills `receivers.kafka` and `client_alerts` into an existing `obs` record (part 2's backfill adds
  missing keys); `block_files` is read from the plugin's `stack.json`, so the record's copy needs nothing.

### 2. keel-kafka

Assets (`plugins/keel-kafka/assets/component/`), default folder `kafka`:

| File | Content |
|------|---------|
| `skeleton/docker-compose.yml` | `broker`, `registry`, `setup`, `ready` as above; listeners: `HOST` on `127.0.0.1:{{port_kafka}}` advertised as `localhost`, `COLLECTOR` on `127.0.0.1:{{port_kafka_collector}}` advertised as `host.docker.internal`, `INTERNAL` for the registry and `setup` |
| `skeleton/topics.sh` | Project-owned; a commented example line and none active |
| `skeleton/schemas/README.md` | One `.avsc` per topic value; namespace `<java-safe app name>.events`; how to evolve a schema (practice 12) |
| `skeleton/lib/topics-lib.sh` | Keel-owned (one Keel block over the whole file, refreshed by `keel upgrade`): `check`, `list`, `apply`, `register`, `history-check` modes |
| `skeleton/runbooks/consumer-lag.md`, `dead-letters.md` | Linked by the `obs` alerts; replay from `.dlq` with `kafka-console-consumer`/`producer` inside the broker container |
| `skeleton/README.md` | `../dev.sh up`; ports; adding a topic and a schema; resetting local data; what production needs |
| `CLAUDE.md`, `rules/kafka.md`, `dev-entry.sh`, `ci-job.yml`, `product-row.md` | As other components |
| `stack.json` | `{"component": "kafka", "kind": "kafka", "role": "shared", "source_dir": "kafka", "ports": {"kafka": 9092, "kafka_collector": 9094, "schema_registry": 8081}, "image": "…", "registry_image": "…", "schemas": "schemas", "block_files": ["lib/topics-lib.sh"], "client_label": "events via"}` |

`keel-otel` gains `receivers/kafka_metrics.yaml` and `alerts/kafka.yaml` with the `stack.json` entries above.

### 3. Spring Boot wiring (`keel-spring-boot:wire-kafka`)

Test-first, as `wire-postgres` and `wire-otel`:

1. Add the dependencies and the Avro plugin (generating from `../kafka/schemas`), then write the failing
   `KafkaWiringIntegrationTest` above.
2. Configure `spring.kafka.bootstrap-servers` from `${KAFKA_BOOTSTRAP_SERVERS:localhost:<kafka port>}` and the registry
   URL from `${SCHEMA_REGISTRY_URL:http://localhost:<registry port>}`, with the producer, consumer and observation
   settings above.
3. Add the error handler bean (bounded backoff, dead-letter recoverer).
4. The existing tests still pass with no broker running: `PingIntegrationTest` and the app's startup must not need
   Kafka (listeners start, retry in the background, and don't fail the context).
5. Note in the component's `CLAUDE.md`: events go through `../kafka`; topics and schemas live there.

`keel-spring-boot`'s `stack.json` `wires` gains `"kafka": "keel-spring-boot:wire-kafka"`.

### 4. Practices

| # | Practice | Taught in |
|---|----------|-----------|
| 1 | One local broker: single-node KRaft `apache/kafka` plus the registry, pinned, ports on localhost | assets |
| 2 | Topics as code, only in `kafka/topics.sh`, with partitions, retention and cleanup; no auto-creation | assets, `topics-and-schemas` |
| 3 | Servers wire through `wire-kafka`, proven against a real broker | `wire-kafka` |
| 4 | Kafka reports to `obs`: broker and consumer-lag metrics through a generated receiver | generated receivers |
| 5 | `<app>.<domain>.<event>`, past-tense facts; `.dlq`, and `.retry` only if used | `topics-and-schemas`, `check` |
| 6 | Key by the entity whose order matters; partitions sized up front; no key from personal data | `topics-and-schemas`, reviewer |
| 7 | Shortest sufficient retention; compaction only for latest-state topics, with non-null keys and tombstones | `topics-and-schemas` |
| 8 | No personal data in keys or headers; ids and status over personal data in bodies; schemas mark personal fields | `topics-and-schemas`, reviewer |
| 9 | Small messages; large payloads stored elsewhere and referenced | `topics-and-schemas` |
| 10 | Avro schema per topic in the repository; producers never register | assets, `check`, serializer settings |
| 11 | `BACKWARD_TRANSITIVE` by default, checked in CI | CI job, `setup` |
| 12 | Add fields with defaults; never rename or retype; breaking change = new topic or versioned name plus migration | `topics-and-schemas`, reviewer |
| 13 | Idempotent producer, `acks=all`, bounded delivery timeout; failed sends surface | `producers-and-consumers`, `wire-kafka` |
| 14 | Events after a database change go through the outbox, which stores `traceparent` | `producers-and-consumers`, Spring `events-and-messaging` |
| 15 | At-least-once; commit after processing; idempotent handlers (dedupe key or processed table in the same transaction) | `producers-and-consumers`, reviewer |
| 16 | Undecodable → dead letters directly; other errors retried with bounded backoff, then dead letters with the reason; nothing skipped silently | `wire-kafka`, `producers-and-consumers` |
| 17 | Order only within a partition; consumers state their concurrency | `producers-and-consumers` |
| 18 | Rebalances and replays cause no double side effects | `producers-and-consumers`, reviewer |
| 19 | Trace context in headers; batch consumers use span links | `wire-kafka`, `keel-otel:telemetry` |
| 20 | Consumer lag and dead letters are the key signals; each alert has a runbook covering replay | generated alerts, runbooks |
| 21 | Local is plaintext with local-only markings; production needs TLS, SASL, ACLs, no auto-creation | README, `producers-and-consumers` |
| 22 | Consumers tested against a real broker and registry, covering the dead-letter path and a redelivered duplicate; schemas checked in the build | `producers-and-consumers`, Spring `testing`, reviewer |

### 5. Existing projects

No `kafka` folder, no question. `obs` folders made from `main` gain the Kafka receiver and alert templates through
`keel upgrade`; their `infra.yaml` appears empty until Kafka is wired. Spring servers from 0.1.1 have no Kafka and are
untouched until `wire-kafka` runs. The Spring skill text change (`kafka/topics.sh`, `../kafka/schemas`) applies to new
work.

## Testing

- Unit: `client_skill` for a shared client with and without a receiver template; `record kafka --to obs` and
  `record obs --to kafka` both record `shared.obs = [kafka]`; an `obs` record without `receivers.kafka` still offers
  Kafka; `record_shared` accepts a Kafka client with no `database`; `candidates` for `obs` when `kafka`
  exists and for `kafka` when `obs` exists; the receivers block with one Postgres and one Kafka client; the alerts
  block for zero and one Kafka client; the Postgres gap message still appears only for Postgres; state lines with
  both labels; every image pinned; backfill brings the new `obs` facts to an old record.
- `topics-lib.sh` (shell, no Docker): `check` accepts a good file and rejects a bad name, a missing schema, an unused
  schema; `list` prints topics with their `.dlq`s.
- End to end (Docker, `KEEL_E2E=1`): `api/` (Spring Boot), `kafka/` with one topic and schema, `obs/`, `api` wired to
  `kafka`, `kafka` wired to `obs`. `dev.sh up` exits 0 only after `setup` succeeds; the topic, its `.dlq` and the
  `-value` subject with `BACKWARD_TRANSITIVE` exist; each server's consumer group is its folder; `api`'s `./gradlew check` passes including
  `KafkaWiringIntegrationTest`; Prometheus has `kafka_*` broker metrics and a consumer-group lag series. An
  incompatible schema change makes the CI compatibility step fail and a compatible one passes. Cleanup always runs.
- Collector: `otelcol validate` with Postgres and Kafka receivers rendered.
- Evals: editing `kafka/topics.sh` loads `keel-kafka:topics-and-schemas`; adding a field to a schema adds a default
  and does not rename; "publish an order event after saving the order" uses the outbox; a consumer handler gets an
  idempotency check; the wiring question when `kafka` is added with `obs` present asks both questions; the Spring and
  `obs` trigger cases still pass.

## Spike first

Ran 2026-12-06: [docs/history/2026-12-06-slice-3-kafka-spike.md](../history/2026-12-06-slice-3-kafka-spike.md). What it
settles here:
- Pinned tags: `apache/kafka:4.3.2`, `confluentinc/cp-schema-registry:8.3.3`; Avro 1.12.1 (`avro-tools` and runtime),
  `io.confluent:kafka-avro-serializer:8.3.3` from Confluent's repository (group `io.confluent` only),
  `spring-boot-starter-kafka` from the Boot BOM.
- The three listeners work on Docker Desktop, the Collector included.
- `setup` registers schemas from the broker image with BusyBox `wget` and a `sed` JSON escape; the registry's health
  check uses bash's `/dev/tcp`.
- Avro classes come from `avro-tools`, not a plugin; an empty or missing `../kafka/schemas` builds.
- The proof test passes as designed; the dead-letter recoverer uses a `byte[]` template beside the Avro one.
- Lag metric `kafka_consumer_group_lag_sum_ratio{group,topic}`; dead-letter depth from
  `kafka_partition_current_offset_ratio{topic=~".+\\.dlq"}`.
- A server with a listener starts and serves requests with the broker down.

## Review focus for the plan

1. A server wired to `kafka` before any schema exists: the Avro plugin with an empty `../kafka/schemas` must build.
2. A schema edited incompatibly while the local stack has the old version registered: `dev.sh up` must fail with the
   registry's message, not hang, and the README must say how to reset.
3. `kafka` and `obs` added in either order: `kafka` is offered as an `obs` client either way, recorded under `shared.obs`
   whichever order the CLI is given; "Not now" records nothing and the offer returns; the receiver and alerts blocks
   follow the record.
4. Ports: two projects on one machine share defaults (as `obs`); within one project the registry's 8081 must not clash
   with a server's allocated port.
5. A topic renamed or removed in `topics.sh`: `apply` never deletes a topic; the README says how.

## Open risks

| Risk | Status |
|------|--------|
| The Collector reaches the broker's loopback-published `COLLECTOR` listener through `host.docker.internal`. Docker Desktop forwards to the host's loopback; on Linux `host-gateway` does not reach loopback-bound ports | Same class as part 2's Linux risk; the spike checks Docker Desktop only |
| The Confluent Community License restricts offering the registry as a competing service | Keel pins it for local development only; noted in the README |

## Builder's discretion

- Exact image tags (latest stable at build time, pinned exactly) and the Avro plugin version.
- Skill boundaries within `keel-kafka` inside the 150-line `SKILL.md` budget.
- `topics-lib.sh` option spelling beyond the ones named; retention defaults for `.dlq`; the lag threshold.
- Wording of the questions.
