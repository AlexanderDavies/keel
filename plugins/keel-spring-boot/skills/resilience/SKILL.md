---
name: resilience
description: Use when editing outbound calls, retries, timeouts, transactions or failure handling in the Spring Boot component.
paths: ["server/**"]
---

# Spring Boot server — resilience

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.

## 10. Reliability & resilience

### 10.1 Retry policy — declarative, declared once

```yaml
resilience4j:
  retry:
    instances:
      optimistic-lock:
        max-attempts: 4
        wait-duration: 50ms
        enable-exponential-backoff: true
        exponential-backoff-multiplier: 2
        enable-randomized-wait: true
        randomized-wait-factor: 0.5
        retry-exceptions: [<base-pkg>.domain.OptimisticLockingFailure]
```

`@Retry(name = "optimistic-lock")` at the call site. Prove the starter's autoconfig and aspects fire on your
Boot version with a wiring test before relying on them. Programmatic decoration only where an annotation
can't reach.

### 10.2 Transaction boundary
- Writes: the commit helper only. Never on controllers or domain classes.
- Reads: `@Transactional(readOnly = true)` when multiple queries must be consistent.
- Never wrap event publishing in the transaction; use the outbox (§11.4).

### 10.3 Outbound HTTP — retry + circuit breaker per dependency

```yaml
resilience4j:
  circuitbreaker:
    instances:
      payments:
        sliding-window-size: 20
        failure-rate-threshold: 50
        wait-duration-in-open-state: 30s
        permitted-number-of-calls-in-half-open-state: 3
        record-exceptions: [<base-pkg>.adapter.output.externalapi.TransientDependencyException]
        ignore-exceptions: [<base-pkg>.adapter.output.externalapi.DependencyThrottledException]
  retry:
    instances:
      payments:
        max-attempts: 3
        wait-duration: 200ms
        enable-exponential-backoff: true
        enable-randomized-wait: true
        retry-exceptions:
          - <base-pkg>.adapter.output.externalapi.TransientDependencyException
          - <base-pkg>.adapter.output.externalapi.DependencyThrottledException
```

```java
@Component
@RequiredArgsConstructor
class PaymentsClient {
    private final RestClient paymentsRestClient;

    @CircuitBreaker(name = "payments")
    @Retry(name = "payments")
    ChargeResponse charge(ChargeRequest request, UUID idempotencyKey) { ... }  // status → typed exception
}
```

Rules:
- **Idempotent-only retries** — `GET`s, naturally idempotent `POST`s, or requests carrying an idempotency key.
- **Transient only:** timeouts, I/O, 5xx, 429 (honour `Retry-After`). **Never retry a 4xx.** Classify by
  status into typed exceptions.
- **CircuitBreaker outside Retry** so a retry sequence counts once and an open breaker fails fast. Assert the
  aspect order in a wiring test.
- **429 retries but doesn't trip the breaker.**
- **Latency bound = per-attempt timeout × max attempts**, not a `TimeLimiter`.
- **Distinct outcomes:** exhausted/open → 503 `DEPENDENCY_UNAVAILABLE`; definitive upstream 4xx → 502
  `UPSTREAM_REJECTED`. Never hang, never leak a 500.
- **Never log or return the upstream body.**
- **Cached service tokens self-heal:** a 401 mid-life invalidates and retries once; guard against null and
  refresh stampedes (single-flight).
- **Breakers stay out of readiness** (§13.1).
- **Metrics** via `resilience4j-micrometer`; alert on breaker-open.

Test at three levels: adapter unit tests, Spring-context wiring tests (aspects fire, routing, order), and a
WireMock-container integration test proving 5xx → 503 and 4xx → 502 with no body leak.

### 10.4 Non-HTTP dependencies

| Dependency | Mechanism |
|------------|-----------|
| Kafka producer | `enable.idempotence=true`, `acks=all`, `max.block.ms=10000`, `delivery.timeout.ms=30000` with `request.timeout.ms=10000` (delivery ≥ linger + request); failed sends propagate |
| Kafka consumer | At-least-once; idempotent handlers; bounded retries → DLQ |
| Postgres | Hikari timeouts + sizing; optimistic-lock retries |
| OIDC / JWKS | Own key source: keys cached 5 min and refreshed ahead, unknown `kid` refetched at most every 30 s, cached keys kept through a 1 h outage, 1 s/2 s timeouts; keys unavailable → 503 + `Retry-After`, rate-limited unknown `kid` → 401 only while the server holds usable keys (last successful fetch within the outage tolerance), otherwise 503; **lazy init** (no boot race with the IdP); readiness excludes Keycloak |
| Telemetry | Async, fail-open exporters |

### 10.5 Idempotency & dedupe
- Retryable creates carry an idempotency key or client id; store it with a unique constraint and return the
  original result on replay.
- Consumers dedupe on event/message id.
- Multi-step flows persist each step before the next, so retries resume instead of duplicating.

### 10.6 Retry vs fail fast
Retry (bounded): optimistic-lock conflicts, transient infrastructure, 5xx/429. Fail fast: validation,
invariants, 4xx, auth. Permanent failures are dead-lettered or surfaced — never retried forever.
