---
name: testing
description: Use when writing or changing any test in the Spring Boot component, including integration, contract and BDD tests.
paths: ["server/**"]
---

# Spring Boot server — testing

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.

## 18. Testing — TDD on real infrastructure

### 18.1 Why integration tests first
They exercise controller → use case → port → adapter → infrastructure and catch schema drift, serialisation,
transaction, retry, pool, and propagation bugs that mocks hide. With singleton containers they stay fast. The
domain still gets exhaustive unit tests.

### 18.2 The loop
1. **Red:** a failing `@SpringBootTest` driving the outermost boundary, asserting response + DB state +
   outbound event/call.
2. **Green:** minimum code; unit-TDD new domain rules inside this step.
3. **Refactor**, still green.
4. **Next:** error paths, concurrency, resilience.

### 18.3 Containers

| Dependency | Container | Notes |
|------------|-----------|-------|
| Postgres | `PostgreSQLContainer` | Real Flyway migrations |
| Kafka + Schema Registry | `KafkaContainer` (`apache/kafka:4.3.2`) + a `GenericContainer` on `confluentinc/cp-schema-registry:8.3.3`, on one `Network` | Real topics, Avro, consumer, dead letters |
| Keycloak | `KeycloakContainer` (`quay.io/keycloak/keycloak:26.8.2`, Testcontainers Keycloak module) | Imports `../iam/realm/*.json`; real tokens through the token helper `wire-keycloak` adds |
| Object storage | MinIO / LocalStack | Real SDK |
| HTTP downstream | `WireMockContainer` | One per downstream |

### 18.4 WireMock as a container

### 18.5 Singleton containers

### 18.6 Reset between tests

| Resource | Reset |
|----------|-------|
| Database | `TRUNCATE` all tables in `@AfterEach` |
| Kafka | Fresh consumer group per class |
| WireMock | `resetAll()` — stubs **and** request journal |
| Circuit breakers | Reset to `CLOSED` in `@AfterEach` |
| Outbox / lock tables | `TRUNCATE` |

### 18.7 Rules — non-negotiable
1. Red first.
2. Assert outcomes (response, row, event), not call sequences.
3. Real infrastructure in containers.
4. `@MockBean` only for clock, randomness, secret manager, OS identity.
5. Mocking a repository, listener, or HTTP client is a smell — use a container.
6. Pinned-thread tracing on in the test JVM.
7. Slow suite → suspect pool exhaustion or pinning first.
8. Assert sensitive values are **absent** from outbound payloads and error bodies.
9. Auth tests use real IdP-issued tokens.

### 18.8 Integration vs unit

| Coverage | Integration | Unit |
|----------|-------------|------|
| Routing, validation, auth | ✓ | |
| Orchestration, SQL, serialisation | ✓ | |
| Retry, breaker, lock, transaction | ✓ | |
| Events, headers, downstream contract | ✓ | |
| Resilience aspect wiring & order | ✓ (context test) | |
| Domain invariants, value objects, algorithms | | ✓ exhaustive |

Don't duplicate across tiers.

### 18.9 Pitfalls — refuse them
- Mocking the database "for speed" — tune the container instead.
- Skipping the test for a new branch.
- Stale WireMock stubs — `resetAll()`.
- CI-only failures — start containers in the base class.
- Not asserting the request body — contract drift goes silent.
- Opaque failures — messages, container logs, and captured requests should reveal the bug in a minute.

### 18.10 Naming & scenario tags
`state_action_outcome` (root §7.5). Every test that proves a spec scenario carries its tag, so
`specs.py coverage` can find it:

Karate scenarios carry the same as a Gherkin tag: `@spec:order-placement/replayed-request-returns-the-same-order`.


## More detail

- Full text with code examples: [references/examples.md](references/examples.md)
- Karate BDD layer (use cases, journeys, fixtures, chaos): [references/karate.md](references/karate.md)
