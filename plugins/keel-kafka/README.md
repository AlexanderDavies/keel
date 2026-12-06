# keel-kafka

Keel stack plugin for local Kafka in `kafka/` (or another folder you choose): a single-node broker and Confluent
Schema Registry, with every topic declared in `topics.sh` and every message value an Avro schema in `schemas/`. It
depends on `keel-core`.

## What it provides

| Kind | Name | Purpose |
|------|------|---------|
| Assets | `assets/component/` | What `keel add-component` writes: `docker-compose.yml`, `topics.sh`, `schemas/`, `lib/topics-lib.sh`, runbooks, `CLAUDE.md`, rules, CI job, `dev.sh` entry |
| Skill | `topics-and-schemas` | Topic names, keys, partitions, retention, personal data, message size; Avro schemas and how to evolve them |
| Skill | `producers-and-consumers` | Idempotent producers, the outbox, at-least-once consumers, dead letters, ordering and replays, local versus production; language-general |
| Skill | `scaffold` | User-run (`/keel-kafka:scaffold <folder>`): adds the Kafka component, commits and checkpoints |
| Skill | `refresh` | Run by `/keel-core:upgrade`: refreshes each Kafka component's Keel blocks and `lib/topics-lib.sh` |
| Agent | `reviewer` | Stack review of a Kafka component and the code that produces or consumes its messages |

## What the assets set up

- `apache/kafka` (KRaft, single node) and `confluentinc/cp-schema-registry`, each pinned to an exact tag. Host ports
  allocated per project: broker 9092 for apps, 9094 for the telemetry Collector, registry 8081 (the next one when this
  project's `ports` already records it). All bound to 127.0.0.1. On Linux that keeps the `obs` Collector (reaching
  it through `host-gateway`) from scraping the broker, so the Kafka alerts stay silent with no data; see keel-otel's
  "Open risk: Linux".
- Topics as code: `topics.sh` (project-owned) declares each topic's partitions, retention, cleanup, key and value
  schema; each gets a `<topic>.dlq`. `auto.create.topics.enable` is false, and Keel never deletes a topic.
- `lib/topics-lib.sh` (Keel-owned, the one entry in `block_files`, refreshed by `keel upgrade`) has the modes `check`,
  `list`, `apply`, `register` and `history-check`. It checks names and schemas, creates topics and sets their configs
  (`apply` never deletes a topic, and exits 1 when a topic's partition count differs from `topics.sh`), and
  registers each schema only after the registry finds it compatible.
- Every subject is `BACKWARD_TRANSITIVE`. `dev.sh up` waits for a one-shot `setup` (check, apply, register) and fails
  with the registry's reason when a schema is incompatible.
- A CI job that runs the check, then loads each schema's git history at the comparison base into a throwaway registry
  and fails when the working copy is incompatible with any earlier version. The base is the PR base, or the push's
  `before`; when that is not a commit, the merge-base with `origin/<default branch>`; with neither, the job skips the
  history check with a notice.
- `dev.sh up` prints the last 50 log lines of a failed container (a keel-core change that applies to every component).
- Every `VOLUME` path of the broker and registry images is mounted explicitly (the data in a named volume, the rest
  as tmpfs), so `dev.sh down` leaves no anonymous volume.
- Broker data in a named volume, kept across `dev.sh down`; the component README says how to reset it.
- Dead letters hold the original bytes, with the reason in headers. Keel ships no replay tool: the dead-letters runbook
  says what a project-owned one must do (replay byte for byte; piping through console tools corrupts Avro values).
- Runbooks for consumer lag and dead letters, linked by the `obs` alerts when Kafka reports to `obs`.

`kafka` is a shared component: servers are recorded as its clients (`project.json` `shared`), and it can itself be a
client of `obs`: `keel wiring record kafka --to obs` gives the Collector a `kafka_metrics` receiver and `obs`
two alerts (consumer lag, dead letters). A Spring Boot server is wired with `keel-spring-boot:wire-kafka`. Existing
projects are asked nothing until they add `kafka`.

The registry image is under the Confluent Community License; the local stack is plaintext and unauthenticated, for
development only.

To install it by hand:

```
/plugin install keel-kafka --marketplace AlexanderDavies/keel
```
