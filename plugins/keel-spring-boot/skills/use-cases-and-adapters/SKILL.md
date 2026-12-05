---
name: use-cases-and-adapters
description: Use when editing use cases, handlers, mappers, ports, controllers or outbound HTTP and WebSocket adapters in the Spring Boot component.
paths: ["server/**"]
---

# Spring Boot server — use cases and adapters

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.

## 6. Application layer (use cases)

### 6.1 Load → mutate → commit

### 6.2 The commit helper — non-negotiable

Events publish only if the commit succeeds; publishing stays outside the transaction so a slow downstream
can't hold row locks. Use the outbox (§11.4) when publish must be atomic with the write.

### 6.3 Inbound event handlers

### 6.4 Mappers at every boundary
REST DTO → command; aggregate → row; event → outbound payload. External models never reach the domain.
**No sentinel values** for fields not yet modelled — model them, make them nullable, or track the gap.

## 7. Ports & adapters

### 7.1 Output ports

Domain-meaningful names. Repository ports take and return domain types only; query ports return projections
(`keel-spring-boot:architecture` §2.1, `keel-spring-boot:persistence` §9.3). `Stream<T>` only for large lazy reads
(closed by the caller).

### 7.2 Adapter responsibilities
- Translate domain ↔ infrastructure; map concurrency errors to `OptimisticLockingFailure` (§9.2).
- Translate framework exceptions at **one** boundary per adapter — none escape.
- Keep SQL in a `*Queries` holder.

### 7.3 Controllers

Shape validation, mapping, delegation — no business logic. Actor from the JWT (§16.2).

### 7.4 Outbound HTTP clients
A thin proxied **`*Client`** holds the resilience annotations (§10.3) and makes the raw call on an injected
`RestClient` (§4.2). The **`*Adapter`** orchestrates (token caching, multi-step lookups) and translates
failures. Test with WireMock / `MockRestServiceServer`, never by mocking the client class.

### 7.5 WebSocket adapters (when there's a real-time channel)
- **Authenticate at the handshake** with the same JWT validation as REST; re-validate on refresh. Guard the
  principal cast.
- **Frames never carry identity** — the server stamps the sender from the session principal.
- **Registry hygiene:** a `sub → sessions` map removes empty entries atomically
  (`computeIfPresent(..) → null`).
- **Delivery isolation:** each session send has its own try/catch; one dead socket must not abort the rest or
  fail the upstream record.
- **Invalid frames:** log ids only, increment a metric, drop.
- **Transport-agnostic:** delivery logic sits in a use case shared by WebSocket and any fallback (long-poll).
- Multiple instances: see §13.3.


## More detail

- Full text with code examples: [references/examples.md](references/examples.md)
