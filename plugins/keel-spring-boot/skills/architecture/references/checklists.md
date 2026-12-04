## 22. New-service bootstrap checklist (walking skeleton)

Planned through the root §3 flow like any feature. At each step, ask when unsure and verify before moving on.

1. **Confirm with the user:** purpose, throughput, latency budget, callers, dependencies, data ownership,
   retention, sensitive-data rules. Fill in §0.6 and the README.
2. **Scaffold:** Spring Boot 4 / Java 25; `integrationTest` + `componentTest` source sets; Lombok,
   Testcontainers, WireMock, Karate, AssertJ, ArchUnit, Resilience4j, Micrometer/OTel, ShedLock; the Boot 4
   split modules (§19.2). Pin versions.
3. **Quality gates:** Spotless, Checkstyle, JaCoCo ≥ 90% in `check`, ArchUnit test. Dependency and secret checks
   are not scaffolded; add them to CI if wanted.
4. **Virtual threads** in every profile; pinned-thread tracing in tests; one test proving it.
5. **Harness:** `IntegrationTestBase` with singleton Postgres/Kafka/Keycloak/WireMock; Flyway on
   `db/migrations`; a test proving migrations ran.
6. **Contracts:** the skeleton's contract files come from its approved change spec; add their fixtures in
   `docs/contracts/fixtures/`.
7. **Core aggregate:** factory, value-object id, version, one inner behaviour class; unit-TDD.
8. **Port + adapter** with optimistic-lock translation.
9. **First endpoint** end-to-end with a real Keycloak token: response, row, event.
10. **Commit helper** (persist then publish).
11. **Error envelope:** `WrappedResponse`, advice, 401/403 handlers, status table (§8.3).
12. **Observability:** correlation filter, OTLP logs/metrics/traces, `@Observed`, `obs/` in `dev.sh`, privacy
    test, fail-open check.
13. **Resilience:** client beans with timeouts, `@Retry` + `@CircuitBreaker` per HTTP dependency, idempotent
    producer, resilient JWKS decoder, wiring tests.
14. **Operations:** liveness/readiness groups, graceful shutdown, ShedLock table.
15. **Karate harness:** runner, profile, utilities, mock servers; first use-case and journey features.
16. **Packaging:** Dockerfile, image build in CI.
17. **README:** run, test, config, deploy, architecture links, pinned versions.
18. **Smoke script** against `dev.sh`.

## 23. New-feature checklist

1. **Approved change spec** (design + deltas + contracts) and a plan that pins them (root §3); fixtures for any
   contract (§8).
2. **Failing integration test** at the outermost boundary — red.
3. **Domain behaviour** unit-TDD'd (§5).
4. **Port + adapter** (§7), migration if needed (§9.1, expand/contract).
5. **Use case** via the commit helper (§6).
6. **Failure paths:** validation, not-found, conflict, downstream down/rejecting, duplicate delivery — each
   tested (§10).
7. **Observability:** business metric, `@Observed`, log lines with ids; nothing sensitive (§15).
8. **Security:** actor from JWT, ownership scoping, rate limit if user-facing lookup (§16, §13.4).
9. **Karate** use-case feature (and journey if it's a new flow) (§18.11).
10. **README + plan** updated; `./gradlew check` green; `specs.py coverage <change>` passes and
    `specs.py archive <change>` has run; root §4 Definition of Done.

## 24. When in doubt

- **Where does this go?** Business rule → domain. I/O orchestration → use case. Translation → mapper.
  Infrastructure → adapter.
- **Add an abstraction?** Only when the second concrete case exists.
- **Sync or async?** Sync. Fan out with virtual threads and plain return values.
- **What if this dependency is down?** Decide now: timeout, retry, breaker, status code, metric.
- **What if this arrives twice?** Make it idempotent.
- **What if two instances run this?** Lock it or make it per-instance-safe.
- **Mock or containerise?** Containerise.
- **Is it verified?** `./gradlew check` and the failure path. If you can't verify it, ask.
