---
name: events-and-messaging
description: Use when editing code in the Spring Boot component that publishes or consumes domain events, uses the outbox or touches Kafka and Avro.
paths: ["server/**"]
---

# Spring Boot server — events and messaging

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.

## 11. Domain events & async messaging

### 11.1 Orchestrator

```java
@Component
@RequiredArgsConstructor
public class DomainEventOrchestrator {
    private final List<DomainEventProcessor<? extends DomainEvent>> processors;

    public void process(DomainAggregate aggregate) {
        aggregate.getDomainEvents().forEach(this::dispatch);
        aggregate.clearDomainEvents();
    }

    private void dispatch(DomainEventWithHeaders event) {
        processors.stream()
            .filter(p -> p.handlesType(event.domainEvent().getClass()))
            .forEach(p -> p.dispatch(event.domainEvent(), event.headers()));
    }
}
```

### 11.2 Processors

```java
public interface DomainEventProcessor<T extends DomainEvent> {
    void process(T event, DomainEventHeaders headers);
    boolean handlesType(Class<? extends DomainEvent> clazz);

    @SuppressWarnings("unchecked")
    default void dispatch(DomainEvent event, DomainEventHeaders headers) { process((T) event, headers); }
}
```

One processor per `(event, side effect)`. Optional side effects catch, log, count, continue. Delivery side
effects propagate and rely on redelivery or the outbox. A rollout flag per processor when needed (§17.2).

### 11.3 Headers
Trace context (W3C `traceparent`) and actor travel as headers through orchestrator → processor → publisher;
payloads carry ids + status. No PII in headers or baggage.

### 11.4 Transactional outbox
Insert the payload and the current `traceparent` into `outbox` in the same transaction; a scheduled poller (§12)
publishes under that stored context, so the consumer continues the producer's trace, and deletes. Example and the
general rules: `keel-otel:telemetry` (propagation, span links for batch consumers).

### 11.5 Kafka conventions
- Topics are declared only in the Kafka component's `kafka/topics.sh` (`<app>.<domain>.<event>`, each with its
  `<topic>.dlq`); schemas live in `../kafka/schemas`, one `.avsc` per topic value. The general rules (names, keys,
  retention, evolution; delivery, idempotency, dead letters, tests): `keel-kafka:topics-and-schemas` and
  `keel-kafka:producers-and-consumers`. Wiring a server: `keel-spring-boot:wire-kafka`.
- **Generated classes:** the Gradle `generateAvro` task runs Apache `avro-tools` (1.12.1, the runtime's version) over
  `../kafka/schemas` into `build/generated/sources/avro/main`, a `main` source directory; generated classes are
  never committed. Change a contract in `../kafka/schemas`, never in Java.
- **Serdes:** string keys; Confluent `KafkaAvroSerializer` with `auto.register.schemas=false` and
  `use.latest.version=false` (the registry resolves the id of the exact schema the class was generated from);
  `ErrorHandlingDeserializer` over `KafkaAvroDeserializer` with `specific.avro.reader=true`; one
  `schema.registry.url` from `${SCHEMA_REGISTRY_URL:…}`.
- **Producer:** `acks=all`, `enable.idempotence=true`, `max.block.ms=10000`, `delivery.timeout.ms=30000` with
  `request.timeout.ms=10000`; a typed `KafkaTemplate<String, YourRecord>`, given the app's `kafkaProducerListener`
  (`setProducerListener`: a hand-built template starts with Spring's default, which logs key and value); await the
  send's future or propagate its failure.
- **Consumer group** `${KAFKA_CONSUMER_GROUP:<folder>}` (the component folder: one group per server);
  `enable.auto.commit=false` with ack mode `record`, `auto.offset.reset=earliest`, `isolation.level=read_committed`.
  State each `@KafkaListener`'s `concurrency`, at most the topic's partitions.
- **Errors:** `DefaultErrorHandler` with bounded exponential backoff (3 attempts), then `DeadLetterPublishingRecoverer`
  to `<topic>.dlq` on the record's partition; deserialization failures go there directly. Spring's default destination
  is `<topic>.DLT`, so `<topic>.dlq` needs a custom destination resolver, and the Avro dead-letter template a subject
  naming strategy that maps `<topic>.dlq` to `<topic>-value` (`DeadLetterSubjects`): both are in the `KafkaConfig`
  that `keel-spring-boot:wire-kafka` sets up. Never `--no-dlq` a topic a listener reads.
- Observation on (`spring.kafka.template.observation-enabled` and `spring.kafka.listener.observation-enabled`), so
  `traceparent` rides in the record headers.
- At-least-once; idempotent consumers (a processed-events row in the handler's transaction). Keys and headers carry
  routing data only; never personal data.
