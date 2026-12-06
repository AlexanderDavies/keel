---
name: topics-and-schemas
description: Use when declaring or changing a Kafka topic, its key, partitions or retention, or writing or evolving an Avro schema in a Keel project's keel-kafka component.
---

# Kafka — topics and schemas

> Producing, consuming, retries, dead letters and tests: `keel-kafka:producers-and-consumers`. Spring Boot specifics
> (generated classes, serializer settings): `keel-spring-boot:events-and-messaging` §11.5. Paths below are in the
> `keel-kafka` component (`kafka/` by default).

## 1. Topics are code

- **Every topic is one line in `kafka/topics.sh`**, project-owned; nothing else creates topics. The broker runs with
  `auto.create.topics.enable=false`, so nothing creates a topic with default settings: a producer sending to an
  undeclared topic fails (after `max.block.ms`), and a consumer keeps polling with `UNKNOWN_TOPIC_OR_PARTITION`
  warnings and reads nothing.
- The line calls the `topic` function from Keel's `lib/topics-lib.sh`:

  ```
  topic <name> --partitions <n> --value <file.avsc> [--retention <N>d|<N>h|-1] [--cleanup delete|compact] [--key <field>] [--no-dlq]
  ```

  | Option | Meaning | Default |
  |--------|---------|---------|
  | `--partitions <n>` | Partition count, a whole number above 0 | required |
  | `--value <file.avsc>` | The value schema, a file in `schemas/` | required |
  | `--retention <N>d\|<N>h\|-1` | How long messages are kept; `-1` is forever | `7d` |
  | `--cleanup delete\|compact` | Drop old segments, or keep the latest value per key | `delete` |
  | `--key <field>` | The value field the key is taken from (documents it; `compact` needs it) | none |
  | `--no-dlq` | No dead-letter topic: only for a topic no wired consumer reads (a wired consumer's dead letter would have nowhere to go, and its partition would stall) | a `<topic>.dlq` |

- Each topic gets `<topic>.dlq` (same partitions, retention `14d`) unless `--no-dlq`; it holds the original bytes of
  every message a consumer set aside, with the reason in its headers.
- `lib/topics-lib.sh` is Keel's (`keel upgrade` replaces it). Its modes:

  | Mode | What it does |
  |------|--------------|
  | `check <app_name>` | Lists every problem in `topics.sh` and `schemas/` (names, options, missing or unused schemas); exit 1 if any |
  | `list` | `<name> <partitions> <retention.ms> <cleanup> <value file>` per topic, `.dlq` included |
  | `apply <bootstrap>` | Creates missing topics and sets their configs; **never deletes**, refuses a partition change |
  | `register <registry_url>` | Registers each value schema once the registry finds it compatible |
  | `history-check <registry_url> <base_ref>` | CI only: each schema against all its versions in git history |

- `../dev.sh up` runs `check`, `apply` and `register` through the one-shot `setup` service and fails, printing why,
  when any of them fails. Run `sh lib/topics-lib.sh check <app_name>` after every edit.
- **Removing a line never deletes the topic**: `setup` prints `kept <topic>: not in topics.sh`. Deleting is a
  deliberate step (the component's `README.md`), after every consumer has moved off.

## 2. Names

- **`<app>.<domain>.<event>`**: three parts, each lower kebab-case (`a-z`, `0-9`, `-`), **no `_`** (Kafka's metric
  names turn `.` into `_`, so the two collide). `check` fails any other name.
- The event is a **past-tense fact**: `order-hub.orders.order-placed`, `order-hub.payments.payment-failed`; never a
  command (`place-order`) or a vague bucket (`order-events`).
- `.dlq` comes from the declaration. Add `<topic>.retry` topics only when a consumer actually uses non-blocking
  retries, declared in `topics.sh` like any other topic.

## 3. Keys and partitions

- **Key by the entity whose order matters** (`--key orderId`): every event for one order lands on one partition, in
  order. Order holds only within a partition; there is none across keys.
- **Never key by personal data** (email, name, phone): keys are logged, shown in tools and kept by compaction. Use the
  entity's id, or the subject id (`sub`) for user-scoped events.
- **Size partitions up front**: the most consumers that may ever read the topic in parallel, with headroom (6 is a
  sane start; 1 only when global order truly matters). Raising the count later moves keys between partitions and
  breaks per-key order, so `apply` refuses it; it is a new topic plus a migration (§7).
- Watch for hot keys: one key with most of the traffic pins one partition and one consumer.

## 4. Retention and compaction

- **The shortest retention that serves**: long enough for a consumer to recover from an outage and replay, no longer
  (`7d` by default). Kafka is not the system of record; `-1` needs a written reason in the component's `CLAUDE.md`.
- **`--cleanup compact` only for latest-state topics** (the current value per key, such as a profile or a price),
  never for event histories. Compacted topics need **non-null keys** on every message (`check` requires `--key`), and
  a delete is a **tombstone**: a message with the key and a `null` value, which compaction later removes along with
  the earlier values for that key. Consumers of a compacted topic must handle a `null` value.

## 5. Contents: privacy and size

- **No personal data in keys or headers**. In values, prefer ids and status over personal data: consumers that need
  more look it up from the owner. When a value must carry personal data, **mark the field in its schema `doc`**
  (`"doc": "personal: customer email"`), so retention and access reviews can find it.
- **Small messages** (kilobytes). A large payload (a document, an image, a big list) is stored elsewhere (object
  storage, the owner's database) and referenced by id or URL; the broker's default limit is 1 MB.

## 6. Schemas

- **One Avro schema per topic value** in `kafka/schemas/<event>.avsc`, named by the topic's `--value`. It is the only
  copy of the contract: servers generate their classes from it at build time and commit nothing generated. `check`
  fails a topic without a schema file and a schema file no topic uses.
- One record per file, namespace `<java-safe app name>.events`, the record named for the event (`OrderPlaced`); a
  `doc` on the record and on every field whose meaning is not obvious. Timestamps as `long` with
  `timestamp-millis`; money as a `string` decimal or minor units in a `long`, never `float` or `double`.
- **Subject `<topic>-value`** (topic name strategy); keys are strings and have no subject.
- **Producers never register** (`auto.register.schemas=false`, `use.latest.version=false`): the serializer looks up
  the id of the exact schema its class was generated from. Schemas are registered by `../dev.sh up` locally and by
  the deploy pipeline in other environments, so an unreviewed schema never reaches a registry.

## 7. Evolution: BACKWARD_TRANSITIVE

Every subject is **`BACKWARD_TRANSITIVE`**: a consumer on the new schema can read every message written with any
earlier version. It is checked twice: `../dev.sh up` registers the working copy only when the local registry accepts
it, and CI (`history-check`) loads each schema's versions at the comparison base, following renames, and fails when
the working copy is incompatible with any of them.

| Change | Allowed |
|--------|---------|
| Add a field **with a `default`** | Yes: old messages read the default |
| Remove a field that has a `default` | Yes |
| Add a field without a `default` | No |
| Rename a field or change its type | No |
| Add an enum symbol | Only when the enum already has a `default` symbol: it protects old consumers, which read the new symbol as the default (the registry accepts the add either way) |
| Remove an enum symbol | Only when the enum has a `default` symbol (the registry and CI reject it otherwise) |
| Make a field optional | As `["null", <type>]` with `"default": null` (null first) |

- Deploy consumers before producers when a new field matters to them; the default covers the gap either way.
- **A breaking change is a new topic** (or a versioned event name: `order-placed-v2`) with its own schema, plus a
  migration: producers write both, consumers move over, then the old topic is retired. Never relax compatibility to
  get a change through.

## Before you finish

1. `sh lib/topics-lib.sh check <app_name>` → `topics.sh: no problems`, exit 0.
2. `../dev.sh up` (or `docker compose up -d --wait` here) → `setup` exits 0; the topic, its `.dlq` and the subject
   `<topic>-value` exist (`curl -s http://localhost:<registry port>/subjects`).
3. The component's `CLAUDE.md` topics table names the new topic, its producer, its consumers (groups) and its key.
