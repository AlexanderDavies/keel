# Server (Spring Boot)

<!-- keel:begin server -->
Java 25 / Spring Boot 4 on **Spring Web MVC + virtual threads**, built as **Hexagonal + DDD under mandatory TDD**.
Root `CLAUDE.md` owns the invariants, workflow, Definition of Done and shared principles; this file adds the server.

## Rules — loaded as skills

The `keel-spring-boot` skills load automatically when working on files in `api/`. Tasks touching `api/` are
dispatched to the `keel-spring-boot:implementer` agent, which preloads them all.

| Need | Skill |
|------|-------|
| Layout, packages, suffixes, ArchUnit, injection, anti-patterns, checklists | `keel-spring-boot:architecture` |
| Aggregates, factories, value objects, `DomainClock` | `keel-spring-boot:domain-model` |
| Use cases, commit helper, handlers, mappers, ports, controllers, HTTP clients, WebSocket | `keel-spring-boot:use-cases-and-adapters` |
| API conventions and the error envelope | `keel-spring-boot:api-and-errors` |
| Flyway, optimistic locking, keyset pagination, atomic claims | `keel-spring-boot:persistence` |
| Retries, circuit breakers, timeouts, idempotency | `keel-spring-boot:resilience` |
| Domain events, outbox, Kafka/Avro | `keel-spring-boot:events-and-messaging` |
| Scheduled jobs, health, shutdown, scaling, rate limits | `keel-spring-boot:jobs-and-operations` |
| Correlation, logs, metrics, OTLP, alerts | `keel-spring-boot:observability` |
| JWKS validation, token trust, input hygiene, config, flags | `keel-spring-boot:security-and-config` |
| TDD on Testcontainers + WireMock, naming, spec tags, Karate | `keel-spring-boot:testing` |
| Virtual threads, CI gates, toolchain gotchas, packaging, release | `keel-spring-boot:tooling-and-release` |

## Non-negotiables

- TDD on real infrastructure: `@SpringBootTest` on Testcontainers + WireMock containers; `@MockBean` never replaces a port.
- Pure domain; constructor injection of configured beans; persist, then publish.
- Timeouts everywhere; declarative `@Retry` + `@CircuitBreaker` per HTTP dependency; idempotent consumers.
- One envelope, `WrappedResponse {data, errors[], traceId}`, including 401/403.
- When the product has login, the acting user is the JWT `sub`; no secrets, PII or content in any signal.
- Tests proving a scenario carry `@Tag("spec:<capability>/<scenario-slug>")`.

## Commands

| Task | Command |
|------|---------|
| Run | `./gradlew bootRun` |
| Unit + ArchUnit | `./gradlew test` |
| Integration | `./gradlew integrationTest` |
| **Full gate — before "done"** | `./gradlew check` |

Java 25 is required; Docker is required once a component adds Testcontainers.
<!-- keel:end server -->

## Project notes

<!-- Project-owned: anything specific to this server (bounded contexts, downstreams, environments). -->

- Events go through `../kafka` (the project's broker and Schema Registry): topics are declared in
  `../kafka/topics.sh` and their Avro schemas live in `../kafka/schemas`, never here. The build generates the
  event classes from those schemas (`generateAvro`); nothing generated is committed. Locally the broker is
  `localhost:9092` and the registry `http://localhost:8081` (`KAFKA_BOOTSTRAP_SERVERS`, `SCHEMA_REGISTRY_URL` and
  `KAFKA_CONSUMER_GROUP` override); `../dev.sh up` starts them. The app starts without them. A failing record is
  delivered three times, then goes to `<topic>.dlq`; `KafkaWiringIntegrationTest` proves it (Docker required).
