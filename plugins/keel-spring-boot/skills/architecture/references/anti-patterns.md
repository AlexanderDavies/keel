## 21. Anti-pattern index

Details live in the referenced sections. When asked for any of these, push back with the in-pattern
alternative; if the user insists, ask why (root §6.1).

| Request | Instead | § |
|---------|---------|---|
| Setter on the aggregate | Business method enforcing the invariant | 1.2 |
| Business validation in the controller | Domain / domain service | 5.5, 7.3 |
| `Instant.now()` | `DomainClock` | 5.6 |
| Spring/Jackson/JDBC type in the domain | Keep the domain pure | 2.4 |
| Field injection / `new RestClient` in a class | Constructor-injected configured bean | 4 |
| `synchronized` | `ReentrantLock` | 3.3 |
| `CompletableFuture` from a port | Plain return types | 3.2, 7.1 |
| Publish before save | Commit helper; outbox for atomicity | 6.2, 11.4 |
| Catch and return null | `Optional.empty()` or propagate | 7.1 |
| `@Transactional` on a controller | Commit helper only | 10.2 |
| Retry logic in the domain | Application/adapter layer | 10.1 |
| Hand-rolled retry/breaker loop | Declarative Resilience4j + wiring test | 10.1, 10.3 |
| `TimeLimiter` for a deadline | Per-attempt timeouts × attempts | 10.3 |
| Retry everything / retry 4xx | Idempotent + transient only | 10.3 |
| Breaker in readiness | Exclude it | 13.1 |
| Trust `from`/`owner` in the body | Stamp from the JWT | 16.2 |
| Introspect the token per request | Local JWKS validation | 16.1 |
| `OFFSET` pagination / exposed sequence | Keyset + opaque cursor | 9.3 |
| Edit a merged migration | Fix forward; expand/contract | 9.1, 20.3 |
| Sentinel default in a mapper | Model the field or track it | 6.4 |
| One `try` around a fan-out loop | Per-recipient isolation | 7.5 |
| Unlocked `@Scheduled` job on many instances | ShedLock | 12.2 |
| Log the payload to debug | Ids and status only | 15.2 |
| User id as a metric label | Bounded labels | 15.4 |
| `@MockBean` a port | Container | 18.7 |
| `@DirtiesContext` | Fix the leaking state | 18.6 |
| Breaking change inside `/v1` | Additive only; new version | 8.1 |
| Extract a helper "in case" | Rule of three | 0.4 |
| Flag "so we can switch later" | YAGNI | 17.2 |
