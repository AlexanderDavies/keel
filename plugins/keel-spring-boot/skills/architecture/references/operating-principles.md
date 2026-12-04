## 0. Operating principles, applied to the server

Root `CLAUDE.md` §6 states the five principles and root §13 lists known AI failure modes. This section is how
they apply here. The project invariants in §0.6 rank above everything else.

### 0.1 Ask, never assume — server examples

Ask rather than guess:
- The request/response shape of an endpoint or WebSocket frame
- Topic name, key, partition count, ordering needs, retention
- Nullability, required-ness, immutability of a field
- Whether a state transition is reversible, and what reversal looks like
- The error code and HTTP status for a failure mode (§8.3)
- Soft vs hard delete; TTLs
- The authorization model for an endpoint or piece of data
- Whether an existing pattern in the codebase is canonical or a one-off

### 0.2 Validate every assumption — server smell list

If you think any of these, stop and check:
- "The pattern is probably the same as the other adapter."
- "It probably handles nulls."
- "The default config is probably fine."
- "This starter probably autoconfigures on Boot 4." (Many autoconfigs moved to separate modules — §19.2.)
- "The name tells me what that class does."
- "The test will catch it." (Only if it asserts on it.)

Verification means: run the test, hit the endpoint, inspect the row, read the log line, trigger the failure
path, and run `./gradlew check` — not just the test task you were iterating on.

### 0.3 README — what it must answer

1. What the service does — purpose, callers, dependencies
2. How to run it locally — one command against containers
3. How to run each test tier — one command each
4. Configuration — typed property records, required env vars, `.env.example`
5. Deployment — pipeline, environments, rollback (§20)
6. Architecture — this guide, specs, ADRs
7. Who to contact — on-call, support channel

Update it with every new endpoint, event, job, flag, dependency, env var, profile, container in the harness,
command change, version upgrade, or architecture deviation.

### 0.4 DRY · KISS · SOLID — mapped onto this architecture

- **DRY:** one `@ConfigurationProperties` record per concern (§17); one mapper per boundary (§6.4); one
  resilience config per dependency (§10); one set of singleton containers and one `WireMockContainer` per
  downstream (§18.5); one envelope type (§14.2). **Rule of three** before extracting shared code.
- **KISS / YAGNI:** blocking code on virtual threads (§3); no interface before a second implementation
  ("ports exist because adapters exist"); no flags or knobs for hypothetical needs; catch only with a named
  recovery.
- **SOLID:**
  - **S** — aggregate enforces invariants; use case orchestrates; adapter persists; mapper translates.
  - **O** — new side effect = new `DomainEventProcessor`; new infrastructure = new adapter.
  - **L** — adapters fully honour ports: `Optional` ports return empty, never null; no surprise exceptions.
  - **I** — per-concern ports: write-side `OrderRepositoryPort`, read-side `OrderQueryPort`.
  - **D** — domain depends on nothing; use cases on ports; adapters implement ports; every collaborator is
    injected (§4).

### 0.5 Runnable locally

`../dev.sh up && ./gradlew bootRun` brings the service up against local containers for every dependency. All
config is defaulted or in `.env.example`. A change that adds a cloud dependency, an unobtainable credential,
or a new external API adds a container or WireMock stand-in in the same change, and the README run section is
verified on a clean checkout before merge.

### 0.6 Applying this guide to <App>

<!-- TEMPLATE: Fill this in for the project, then delete this comment. -->

#### 0.6.1 Project invariants on the server

Translate each root §1 invariant into server rules. These rank above §0.1–§0.5:

- **<Invariant>** — <what the server must / must never do>.

#### 0.6.2 Generic → domain mapping

| Guide's example | <App> equivalent |
|-----------------|------------------|
| `Order` aggregate | `<Aggregate>`, … |
| `OrderId` | `<AggregateId>`, … |
| `PlaceOrderUseCase` | `<Verb><Aggregate>UseCase`, … |
| `OrderPlacedDomainEvent` | `<Aggregate><PastTense>DomainEvent`, … |
| `OrderRepositoryPort` | `<Aggregate>RepositoryPort`, … |
| Payments downstream (WireMock) | <real HTTP dependency> |
| `<app>.orders.events` | `<app>.<domain>.<event>` |

#### 0.6.3 Sensitive-data guardrails by section

If the product handles sensitive content, state the rule per section. The pattern that worked before:

- **§5:** the sensitive value is a value object whose `toString()` prints a size or redaction marker.
- **§6.4 / §11:** event payloads and mappers carry identifiers + status, never content.
- **§14:** errors and logs carry codes + ids, never the request payload; never echo a failed body.
- **§15:** log ids and status only; the `toString()` override is a backstop, not a licence.
- **§18:** assert the value was stored and forwarded **byte-for-byte unchanged** and appears in no log line,
  column, or event other than where it belongs.

```java
public record SensitivePayload(byte[] value) {
    public SensitivePayload { Objects.requireNonNull(value); }
    @Override public String toString() { return "SensitivePayload[" + value.length + " bytes]"; }
}
```
