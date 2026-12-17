---
name: producers-and-consumers
description: Use when writing or reviewing code that produces or consumes Kafka messages in a Keel project, including delivery settings, retries, dead letters, ordering, tracing and consumer tests.
---

# Kafka — producers and consumers

> Topics, keys, partitions and schemas: `keel-kafka:topics-and-schemas`. Trace context and span links:
> `keel-otel:telemetry`. Spring Boot specifics (properties, the error handler bean, the proof test):
> `keel-spring-boot:events-and-messaging` §11.5 and `keel-spring-boot:wire-kafka`. The rules below hold in any language.

## 1. Producers: nothing lost silently

- **`enable.idempotence=true` and `acks=all`**: the broker writes each message once per producer session, and
  acknowledges only when every in-sync replica has it. Leave `retries` at its default (unbounded within the delivery
  timeout) and `max.in.flight.requests.per.connection` at 5 or fewer, which idempotence needs to keep order.
- **A bounded delivery timeout**: `delivery.timeout.ms=30000` with `request.timeout.ms=10000`. Kafka requires
  `delivery.timeout.ms` ≥ `linger.ms` + `request.timeout.ms`, and the request default (30 s) alone breaks that rule.
  The delivery timeout starts once `send()` returns; before that `send()` itself blocks for metadata or buffer space
  for up to `max.block.ms` (60 s by default), so set **`max.block.ms=10000`** too.
- **Failed sends surface.** A send is asynchronous: await its result, or propagate its failure to the caller (a
  failed request, a retried job, an outbox row left in place). Never fire and forget, and never only log the error.
- **A send is logged by topic and cause, never its key or value**: keys are entity ids (often a user's), and values
  are the payload. Spring's default `LoggingProducerListener` logs both, so set `includeContents` off on every
  template, and its debug lines print `ProducerRecord::toString`, so set a producer-record formatter that prints the
  topic (`keel-spring-boot:wire-kafka` §4). Its producer factory still prints records at TRACE: never TRACE
  `org.springframework.kafka.core` outside a developer's machine.
- Serializers come from the registry setup: `auto.register.schemas=false`, `use.latest.version=false`
  (`keel-kafka:topics-and-schemas` §6). The key is a string: the entity id the topic declares.

## 2. The outbox: events after a database change

- **An event that follows a database change goes through the outbox**: the use case inserts the event (topic, key,
  value bytes or fields) and the current `traceparent` into an `outbox` table **in the same transaction** as the
  change. A poller publishes rows in order, awaiting each send, under the stored trace context, and deletes (or marks)
  a row only after the broker acknowledged it.
- Never send to Kafka inside the database transaction, and never after the commit without the outbox: either can
  publish an event for a change that was rolled back, or lose one for a change that committed.
- The poller may publish a row twice (it crashed between send and delete): consumers are idempotent anyway (§4).

## 3. Consumers: at-least-once, commit after processing

- **One consumer group per server** (the component folder, overridable through `KAFKA_CONSUMER_GROUP`): two servers
  each receive every event; two instances of one server share the work. Lag is reported per group.
- **`enable.auto.commit=false`**; commit a record's offset **after** it was handled (per record, or per batch after
  the whole batch). A crash before the commit redelivers: at-least-once, never at-most-once.
- **`auto.offset.reset=earliest`**: a new group starts from the oldest retained message instead of skipping what was
  written before it first ran.
- **`isolation.level=read_committed`**: never read messages of an aborted transaction.
- Decode through the registry (specific records generated from `kafka/schemas`), wrapped so that a decoding failure
  is a handled error, not a crash loop on the same offset (§5).

## 4. Idempotent handlers: rebalances and replays are normal

At-least-once means duplicates: a rebalance, a restart before a commit, a retried batch, the outbox republishing, or
an operator replaying dead letters all redeliver. **A redelivered message must cause no second side effect.**

- **Dedupe key**: each event carries an id (an event id field, or the topic/partition/offset); the handler records it
  in a `processed_events` table **in the same transaction** as its own changes, with a unique constraint, and skips
  an id it already has.
- Or make the effect naturally idempotent: an upsert to the latest state, a conditional update on a version or status
  (`UPDATE … WHERE status = 'PENDING'`).
- A side effect outside the database (an email, a payment call) passes an idempotency key the far side honours, or
  goes through the handler's own outbox.
- Rebalances: commit what was handled before partitions are revoked; never hold state for a partition in memory
  across a rebalance without reloading it.

## 5. Errors: retry, then dead-letter, never skip

- **Undecodable** (bytes that don't match a registered schema): straight to the **dead-letter** topic
  `<topic>.dlq`; retrying cannot help.
- **Other errors**: retried with **bounded exponential backoff** (a few attempts, seconds not minutes), then
  published to `<topic>.dlq` with the reason (exception class and message, original topic, partition and offset) in
  its headers, and the offset committed. A blocking retry holds up its partition, so keep it short; a longer wait
  needs a `.retry` topic declared in `topics.sh`.
- The dead letter keeps the **original key and value bytes** and the record's partition, so a replay lands where the
  original did and keeps per-key order. Replay byte for byte, after the cause is fixed, with a byte-array consumer
  and producer: never through the console producer, which corrupts Avro (`kafka/runbooks/dead-letters.md`).
- **Nothing is skipped silently**: no `catch` that logs and commits, no filter that drops what it doesn't expect.
  Every message is handled, retried or dead-lettered, and dead letters raise an alert.
- Classify what retrying can never fix (a failed validation of the message itself) and send it to the dead-letter
  topic on the first failure.

## 6. Ordering and concurrency

- **Order holds only within a partition**, so only per key. Never assume order across keys or topics; a handler that
  needs another entity's state reads it, it does not wait for an event.
- **Each consumer states its concurrency** (threads or instances × threads) next to the listener, at most the topic's
  partition count: more consumers than partitions sit idle. Processing one partition's records in parallel breaks
  per-key order; don't.

## 7. Tracing

- **Trace context rides in the record headers** (W3C `traceparent`): instrumented producers add it, instrumented
  consumers continue it, and the outbox stores it (§2). Turn on the client's observation or instrumentation for both
  the producer and the listener.
- **Batch consumers use span links**: one span for the batch with a span link to each message's context, or one span
  per message parented on that message; never the whole batch as a child of its first message. Details:
  `keel-otel:telemetry` §9.
- No personal data in headers, span attributes or log lines; log the topic, partition, offset and event id.

## 8. Local and production

The local broker and registry are **plaintext and unauthenticated**, bound to `127.0.0.1`, for development only.
Production needs **TLS** on every listener, **SASL** authentication per service, **ACLs** (each producer writes only
its topics, each group reads only its own), replication factor 3 or more with `min.insync.replicas=2`, and topic
auto-creation off, with topics and schemas applied by the deploy pipeline. Bootstrap servers, the registry URL and
credentials come from the environment, never from code.

## 9. Tests

- **Consumers are tested against a real broker and registry** (containers on the same images as the component), not
  an embedded or mocked broker. Each test covers:
  - the happy path: a message produced with the real serializer is handled and its effect is visible;
  - the **dead-letter path**: undecodable bytes, and a handler failure after its retries, each land on `<topic>.dlq`
    with the reason header, and the next message is still handled;
  - a **redelivered duplicate**: the same message twice produces one side effect.
- Wait with a bounded poll (`await` with a timeout), never a fixed sleep. A fresh consumer group per test class.
- **Schemas are checked in the build**: classes generated from `kafka/schemas` every build, so a schema change that
  breaks a consumer fails compilation, and `sh lib/topics-lib.sh check` runs in CI.

## Before you finish

1. Every send is awaited or its failure propagates; every handler is idempotent and its concurrency stated.
2. The consumer tests above pass against real containers.
3. The component's `CLAUDE.md` topics table names the producer and each consumer group.
