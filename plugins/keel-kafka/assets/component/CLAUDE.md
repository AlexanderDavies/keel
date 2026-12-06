# Events (Kafka)

<!-- keel:begin kafka -->
The project's Kafka: a single-node broker (KRaft) and Confluent Schema Registry, run locally in Docker for development
only. This folder owns every topic and every message contract; servers wire to it and generate their classes from
`schemas/`. Root `CLAUDE.md` owns invariants, workflow and principles. How a Spring Boot server produces and consumes
lives in `keel-spring-boot:events-and-messaging`.

## What lives here

| Path | Purpose |
|------|---------|
| `docker-compose.yml` | `broker` (pinned Apache Kafka image, no topic auto-creation), `registry` (pinned, `BACKWARD_TRANSITIVE`), the one-shot `setup` and `ready`, which `../dev.sh up` waits on |
| `topics.sh` | **Every topic, as code**: one `topic` line each (partitions, retention, cleanup, key, value schema); project-owned |
| `schemas/` | **One Avro schema per topic value**, the single copy of each contract; subject `<topic>-value` |
| `lib/topics-lib.sh` | Keel-owned (`keel upgrade` replaces it): `check`, `list`, `apply`, `register`, `history-check` |
| `runbooks/` | Consumer lag and dead letters, linked by the `obs` alerts; replaying from `<topic>.dlq` |
| `README.md` | Ports (loopback only), adding a topic and a schema, resetting local data, what production needs |

## Guardrails

1. Topics come only from `topics.sh`; `auto.create.topics.enable` stays false and Keel never deletes a topic.
2. Names `{{app_name}}.<domain>.<event>`, lower kebab-case, no `_`; each topic has `<topic>.dlq` unless `--no-dlq`.
3. One schema per topic value in `schemas/`; producers never register; `BACKWARD_TRANSITIVE` everywhere.
4. Add fields with defaults; never rename or retype; a breaking change is a new topic plus a migration.
5. No personal data in keys or headers; schemas mark personal fields; the shortest retention that serves.
6. Host ports bind 127.0.0.1 only; plaintext and unauthenticated, so development only. Images stay pinned.

## Rules: loaded as skills

| Need | Skill |
|------|-------|
| Topics, names, keys, partitions, retention, schemas and their evolution | `keel-kafka:topics-and-schemas` |
| Producers, consumers, delivery, retries, dead letters, ordering, tracing, tests | `keel-kafka:producers-and-consumers` |

## Commands

| Task | Command |
|------|---------|
| Run with the app (creates topics, registers schemas) | `../dev.sh up` |
| Check `topics.sh` and `schemas/` | `sh lib/topics-lib.sh check {{app_name}}` |
| List the declared topics | `sh lib/topics-lib.sh list` |
| Re-apply topics and schemas | `docker compose up -d --wait` |
<!-- keel:end kafka -->

## Topics and consumers

Keep this table current as topics and consumers are added.

| Topic | Producer | Consumers (group) | Key |
|-------|----------|-------------------|-----|
| | | | |

## Project notes

<!-- Project-owned: anything specific to this project's events (environments, retention decisions). -->
