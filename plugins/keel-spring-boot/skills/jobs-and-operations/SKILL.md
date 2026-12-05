---
name: jobs-and-operations
description: Use when editing scheduled jobs, health checks, shutdown, rate limiting or multi-instance behaviour in the Spring Boot component.
paths: ["server/**"]
---

# Spring Boot server — jobs and operations

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.

## 12. Scheduled & background jobs

### 12.1 Shape
A `*Job` is a driving adapter: it calls a use case and contains no business logic.

```java
@Component
@RequiredArgsConstructor
class ExpireOrdersJob {
    private final ExpireOrdersUseCase expireOrdersUseCase;

    @Scheduled(fixedDelayString = "${app.jobs.expire-orders.delay}")
    @SchedulerLock(name = "expire-orders", lockAtMostFor = "PT5M")
    void run() {
        var expired = expireOrdersUseCase.expireBatch(500);
        log.info("Finished processing ExpireOrders [count:{}]", expired);
    }
}
```

### 12.2 Rules
- **Single execution across instances** with ShedLock (or equivalent) backed by Postgres.
- **Bounded batches**; loop until empty or a time budget is hit.
- **Idempotent and restartable** — a crash mid-batch must be safe to re-run.
- `fixedDelay` over `fixedRate` so runs never overlap on one instance.
- Each job emits a run counter, duration timer, and items-processed count; alert on "hasn't succeeded in N".
- Use `DomainClock`, never `Instant.now()`, so tests can drive time.

### 12.3 Testing
Integration-test the use case directly with a mutable clock; one test proves the job is wired and locked.

### 12.4 Standard jobs
Outbox poller (§11.4), retention cleanup per table (§9.6), expired-token/claim cleanup.

## 13. Running in production

### 13.1 Health and readiness
- Expose Actuator `liveness` and `readiness` groups only (plus `info`); everything else stays internal.
- **Liveness** = the JVM is responsive. Never include dependencies.
- **Readiness** = can serve traffic: DB reachable, migrations applied. **Exclude** circuit breakers and
  optional downstreams so a dependency outage doesn't pull every instance out.

### 13.2 Graceful shutdown

```yaml
server:
  shutdown: graceful
spring:
  lifecycle:
    timeout-per-shutdown-phase: 20s
```

On shutdown: stop accepting requests, finish in-flight ones, close WebSocket sessions with a "going away"
code (clients reconnect elsewhere), stop Kafka consumers after committing offsets, flush telemetry.

### 13.3 Multiple instances
- HTTP is stateless; any instance serves any request.
- **WebSocket sessions live on one instance.** Decide delivery in the spec:
  - every instance consumes the delivery topic with its **own consumer group** and delivers only to local
    sessions (simple, fan-out cost grows with instances); or
  - a shared routing table (`sub → instance`) and targeted delivery (scales further, more moving parts).
- Scheduled jobs use locks (§12.2). In-memory caches must tolerate being per-instance.

### 13.4 Rate limiting
Per-`sub` limits on authenticated endpoints; per-IP on unauthenticated ones and on lookups. Return 429 +
`Retry-After` with the envelope. Prefer the gateway/ingress when available; Bucket4j in-app otherwise.

### 13.5 Capacity
Size Hikari for the database's connection budget across all instances; set container memory limits and
`-XX:MaxRAMPercentage`; load-test the hot paths before launch.
