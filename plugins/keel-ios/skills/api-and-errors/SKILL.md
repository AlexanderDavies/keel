---
name: api-and-errors
description: Use when the iOS app calls the server or handles a failure, such as API clients, the data-errors-traceId envelope, decoding, retries, idempotency keys, real-time transport, contract fixtures, typed errors or how errors reach the screen.
paths: ["app/**"]
---

Carries guide §7, §14.

# iOS app — API & errors

> § numbers are sections of the iOS architecture guide, carried here whole; the plugin README maps each section
> to its skill. `<App>` is the app's name.

## 7. Networking

### 7.1 `*Client` — the HTTP seam

```swift
protocol OrdersClient: Sendable {
    func fetchOrders(after cursor: Cursor?) async throws -> Page<OrderEnvelope>
    func place(_ request: PlaceOrderRequest, idempotencyKey: UUID) async throws -> OrderEnvelope
}
```

The concrete wraps an injected `URLSession` with explicit timeouts, attaches a valid bearer from
`AuthService`, sends `X-App-Version`, and decodes the envelope.

### 7.2 The server envelope

```swift
struct WrappedResponse<T: Decodable>: Decodable {
    let data: T?
    let errors: [APIError]?
    let traceId: String
}
struct APIError: Decodable, Equatable { let code: String; let message: String; let field: String? }
```

Decoded once in Foundation. Codes map to typed errors (§14.1); the `traceId` stays on the error for logging
(§15.4); server messages aren't shown verbatim unless designed as user copy.

### 7.3 Tolerant decoding & versioning
Ignore unknown fields; map unknown enum values to an `unknown` case; treat missing optional fields as absent.
A `426 UPGRADE_REQUIRED` routes to the forced-upgrade screen (§17.3).

### 7.4 Retries
Retry idempotent requests on transient failures (timeouts, connection loss, 5xx, 429 with `Retry-After`) with
exponential backoff + jitter and a bound. Never retry 4xx (except one refresh on 401 — §9.2). Writes carry an
idempotency key or client id before they're ever retried.

### 7.5 Real-time transport (when needed)

```swift
protocol UpdatesTransport: Sendable {
    func connect(accessToken: String) async throws
    func send(_ frame: OutboundFrame) async throws       // throws .notConnected — never silently drops
    func inbound() async -> AsyncStream<InboundFrame>
    func disconnect() async
}
```

- An actor owns the socket, attaches the bearer at the handshake, runs the receive loop.
- Reconnect with backoff + jitter; re-subscribe idempotently; publish a `ConnectionState`.
- Undecodable frames are logged (ids only) and skipped.
- Filter inbound frames to the expected scope before applying.
- A fallback transport (long-poll) sits behind the same protocol; every flow behaves identically on both.
- Live delivery and backlog sync overlap — dedupe on id (§8.3).

### 7.6 Contract fixtures
Wire types mirror `docs/contracts/`; fixtures copied from there drive decode tests and fakes (§18.4).

### 7.7 Refuse
Features importing concrete clients; retrying non-idempotent requests without a key; strict decoding that
breaks on new fields; one-transport-only flows.

> **In this project:** `<App>FoundationNetwork` decodes `WrappedResponse` once (its error entries are
> `APIErrorItem`: `code`, `message`, `field`); `APIError` is the typed failure every transport error maps to —
> `offline`, `timeout`, `unauthorized`, `upgradeRequired`, `rateLimited(retryAfter:traceId:)`, `cancelled`
> (never shown or logged as a failure), `server`, `decoding` — with `isTransient` and `traceId`. `RetryPolicy`
> retries idempotent methods only (3 attempts, backoff + jitter from 250 ms, `Retry-After` up to 30 s);
> `URLRequest.prepared(appVersion:)` sets `X-App-Version` and the 15 s timeout. Contracts and fixtures live in
> the project's `docs/contracts/` (project `CLAUDE.md` §7). Only a call that needs sign-in attaches the bearer
> (`AuthorizedTransport`); one that needs no sign-in goes out on the plain transport, so an identity-server outage
> cannot hide it (`keel-ios:wire-keycloak`).

## 14. Error handling

### 14.1 Typed errors per boundary

```swift
enum PlaceOrderError: Error, Equatable {
    case offline                                   // transient — queued (§8.1)
    case unauthorized                              // refresh once, then logged out (§9.2)
    case upgradeRequired                           // forced upgrade (§17.3)
    case rejected(code: String, traceId: String)   // permanent — mark failed, surface
}
```

Map at boundaries so GRDB, URL, and SDK errors never reach a view.

### 14.2 Surfacing
Actionable state on the view model: offline banner, per-item failed badge with retry, recoverable error
screen. Never a raw error description.

> **Keel note (not guide text):** a screen showing the user's data keeps the stored data on screen, with an
> error affordance (banner or inline retry), when a refresh fails. The skeleton's Home replaces a stale server
> status with the error state only because it is a health probe — a stale "server is up" would mislead.

### 14.3 Operation status lifecycle

```swift
enum OrderStatus: String, Codable { case sending, sent, confirmed, failed, unknown }
```

Set each transition where the truth is; the view renders status from the display model. Decide in the spec
which items show which status.

### 14.4 Retry vs fail fast
Retry transient I/O (outbox and sync own it). Fail fast on programmer errors and unfixable auth. Skip and
report permanent failures (§8.3). Never silently drop user work.

### 14.5 Refuse
`try?` swallowing errors; force-unwrapping remote data; raw errors in UI; catch-all-and-continue.

> **In this project:** Data maps `APIError` to a feature's own cases (`HomeFailure`) and store errors to
> `StatusStoreError`, so no URL or GRDB error reaches a view.
