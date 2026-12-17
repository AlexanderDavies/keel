---
name: tooling-and-release
description: Use when editing the build, concurrency, CI quality gates, packaging or release setup of the Spring Boot component.
paths: ["server/**"]
---

# Spring Boot server — tooling and release

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.

## 3. Concurrency — Web MVC on virtual threads

Locked to **Spring Web MVC on virtual threads**. No WebFlux. Write straight-line blocking code.

### 3.1 Enable

```yaml
spring:
  threads:
    virtual:
      enabled: true
```

Requests, `@Async`, `@Scheduled`, and `@KafkaListener` then run on virtual threads. Verify once by logging
`Thread.currentThread()` → `VirtualThread[...]`.

### 3.2 Choices that fit

| Concern | Choice |
|---------|--------|
| Return types | `T`, `Optional<T>`, `List<T>`, `Stream<T>` — never `Mono`/`Flux`/`CompletableFuture` in public signatures |
| HTTP client | `RestClient`, configured once as a bean (§4.2) |
| Locks / primitives | `ReentrantLock`, `Semaphore`, `BlockingQueue`, `StructuredTaskScope` |
| Parallel fan-out | `Executors.newVirtualThreadPerTaskExecutor()` + `Future.get()`, or `StructuredTaskScope` |
| Context propagation | MDC via Micrometer Context Propagation |
| Test HTTP client | `RestTestClient` (Boot 4) or `MockMvc` |

### 3.3 Pitfalls — refuse them
- **`synchronized` around blocking calls** pins the carrier. Use `ReentrantLock`.
- **Connection pools** become the bottleneck. Size Hikari deliberately; bound the wait before the pool.
- **`ThreadLocal`** is wasteful per virtual thread — pass per-request state explicitly.
- **`CompletableFuture` chains** reintroduce reactive in disguise.
- **Native code pins.** Run tests with `-Djdk.tracePinnedThreads=full`.
- Don't share `RestClient` request specs across threads.

The domain never knows about any of this.

## 19. Tooling, CI & quality gates

### 19.1 Gates
`./gradlew check` = Spotless/google-java-format + Checkstyle (Google) + unit/ArchUnit + integration +
component + **JaCoCo ≥ 90%** (generated Avro and config excluded; `jacocoTestReport` wired into `check`). The component's CI job runs `./gradlew check`, so a failing check fails CI (it blocks merge when branch protection requires the check). Keel's CI
template does not add dependency or secret checks (§16.5); add them to the project's CI if wanted. A nightly soak re-runs chaos
scenarios and parses pinned-thread traces.

### 19.2 Toolchain gotchas — verify on every major upgrade
- **Boot 4 split autoconfiguration into modules:** without `spring-boot-flyway` migrations silently don't run;
  without `spring-boot-starter-kafka` (or the `spring-boot-kafka` module) Kafka isn't configured; OTel needs its
  own modules (§15.5). Test each.
- `TestRestTemplate` is gone — `RestTestClient`.
- Boot 4 uses **Jackson 3** (`tools.jackson`); don't add a Jackson 2 `ObjectMapper` bean.
- **JaCoCo** must read your JDK's class files (Java 25 → ≥ 0.8.13). Formatter versions must support the JDK.
- **Gradle 9:** property assignment (`url = uri(...)`); no `afterEvaluate` in JaCoCo blocks.
- BOM-managed versions that conflict (e.g. Testcontainers) are pinned explicitly with the reason in the README.
- Third-party Spring starters may target an older Boot line — prove autoconfig + aspects with a wiring test.
- Record every reconciliation in the living plan and the README.

## 20. Release & deployment

<!-- TEMPLATE: fill in the platform specifics; keep the rules. -->

### 20.1 Packaging
- Multi-stage `Dockerfile` (the skeleton's): `./gradlew bootJar` packs the classes `check` tested; stage one splits
  it with `java -Djarmode=tools -jar application.jar extract --layers`; stage two copies each layer, least changed
  first, onto a JRE base image pinned by version and digest, and runs as a non-root user (`USER 1001`).
  `.dockerignore` lets in only `build/libs/*.jar`. CI builds the image and checks the user after `check`.
- JVM flags for containers: `-XX:MaxRAMPercentage=75`, `-XX:+ExitOnOutOfMemoryError`.
- Image tagged with the git SHA; `latest` is never deployed.

### 20.2 Pipeline
`check` → image build → vulnerability scan → push → deploy to <dev> → smoke (`scripts/smoke.sh`) → promote to
<staging> → <prod>. The same image moves through every environment; only configuration changes.

### 20.3 Database changes in a rolling deploy
Old and new versions run side by side during a rollout, so every migration is backward compatible:
**expand** (add nullable column / new table) → deploy code that writes both → backfill → deploy code that reads
the new shape → **contract** (drop the old) in a later release. Flyway runs <at boot / as a pre-deploy job>.

### 20.4 Rollout & rollback
Readiness gates traffic (§13.1); graceful shutdown drains (§13.2). Rollback = redeploy the previous image;
because migrations are expand/contract, the previous version still works against the new schema.

### 20.5 Configuration per environment
Environment config comes from the platform (env vars / config maps) bound to typed properties; secrets from
the secret manager.
