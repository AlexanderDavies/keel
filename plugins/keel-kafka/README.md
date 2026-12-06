# keel-kafka

Keel stack plugin for local Kafka in `kafka/` (or another folder you choose): a single-node broker and Confluent
Schema Registry, with every topic declared in `topics.sh` and every message value an Avro schema in `schemas/`. It
depends on `keel-core`.

## What it provides

| Kind | Name | Purpose |
|------|------|---------|
| Assets | `assets/component/` | What `keel add-component` writes: `docker-compose.yml`, `topics.sh`, `schemas/`, `lib/topics-lib.sh`, runbooks, `CLAUDE.md`, rules, CI job, `dev.sh` entry |

## What the assets set up

- `apache/kafka` (KRaft, single node) and `confluentinc/cp-schema-registry`, each pinned to an exact tag. Host ports
  allocated per project: broker 9092 for apps, 9094 for the telemetry Collector, registry 8081 (the next one when this
  project's `ports` already records it). All bound to 127.0.0.1.
- Topics as code: `topics.sh` (project-owned) declares each topic's partitions, retention, cleanup, key and value
  schema; each gets a `<topic>.dlq`. `auto.create.topics.enable` is false, and Keel never deletes a topic.
- `lib/topics-lib.sh` (Keel-owned, refreshed by `keel upgrade`) checks names and schemas, creates topics and sets
  their configs, and registers each schema once the registry finds it compatible.
- Every subject is `BACKWARD_TRANSITIVE`. `dev.sh up` waits for a one-shot `setup` (check, apply, register) and fails
  with the registry's reason when a schema is incompatible.
- A CI job that runs the check, then loads each schema's git history at the comparison base into a throwaway registry
  and fails when the working copy is incompatible with any earlier version.
- Broker data in a named volume, kept across `dev.sh down`; the component README says how to reset it.
- Runbooks for consumer lag and dead letters, linked by the `obs` alerts when Kafka reports to `obs`.

`kafka` is a shared component: servers are recorded as its clients (`project.json` `shared`), and it can itself be a
client of `obs`.

The registry image is under the Confluent Community License; the local stack is plaintext and unauthenticated, for
development only.

To install it by hand:

```
/plugin install keel-kafka --marketplace AlexanderDavies/keel
```
