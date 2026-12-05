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
- Topics `<app>.<domain>.<event>`, defined only in `queue/create-topics.sh`.
- **Key by the entity whose ordering matters**; never by a value derived from sensitive content.
- **Avro values** with `.avsc` in `src/main/avro/`, **registered by CI** (no producer auto-registration);
  string keys; registry behind the standard serdes and one `schema.registry.url`.
- Typed `KafkaTemplate<String, YourRecord>` from your own producer config, with observation on
  (`spring.kafka.template.observation-enabled` and `spring.kafka.listener.observation-enabled`) so `traceparent`
  rides in the record headers.
- At-least-once; idempotent consumers; exhausted retries → `<app>.<domain>.dlq`.
- Keys and headers carry routing data only. Shortest sufficient retention.
