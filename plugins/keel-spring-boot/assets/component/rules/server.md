---
paths: ["{{component}}/**"]
---

<!-- keel:begin server-rules -->
# Server rules digest

- The domain package is pure Java (no Spring, Jakarta, Jackson, JDBC); ArchUnit enforces it.
- Collaborators are constructor-injected configured beans; never build clients inline.
- Aggregate writes go through a commit helper: persist in a transaction, publish after commit.
- Every outbound call has timeouts; HTTP dependencies use declarative @Retry + @CircuitBreaker (transient failures only).
- Every REST response is a WrappedResponse {data, errors[], traceId}.
- When the product has login, the acting user is the validated JWT sub, never a payload field.
- No secrets, tokens, PII or user content in logs, metrics, traces or errors.
- TDD with @SpringBootTest on Testcontainers + WireMock containers; tag scenario tests spec:<capability>/<scenario-slug>.
- Run ./gradlew check before reporting done.

Load before editing (Skill tool, `keel-spring-boot:<skill>`):

- Layout, packages, ports (repository and query), ArchUnit, injection: `keel-spring-boot:architecture`
- Aggregates, factories, value objects, clock: `keel-spring-boot:domain-model`
- Use cases, commit helper, handlers, mappers, ports, controllers, HTTP clients: `keel-spring-boot:use-cases-and-adapters`
- API conventions and the error envelope: `keel-spring-boot:api-and-errors`
- Writes and reads (aggregates vs projections), keyset paging, transactions, N+1, upserts, server-side Flyway: `keel-spring-boot:persistence`
- Retries, circuit breakers, timeouts, idempotency: `keel-spring-boot:resilience`
- Domain events, outbox, Kafka/Avro: `keel-spring-boot:events-and-messaging`
- Jobs, health, shutdown, scaling, rate limits: `keel-spring-boot:jobs-and-operations`
- Logs, metrics, traces, alerts: `keel-spring-boot:observability`
- Auth, tokens, input hygiene, config, flags: `keel-spring-boot:security-and-config`
- Tests, naming, spec tags: `keel-spring-boot:testing`
- Build, CI gates, packaging, release: `keel-spring-boot:tooling-and-release`

Full rules: the keel-spring-boot skills (listed in {{component}}/CLAUDE.md).
<!-- keel:end server-rules -->
