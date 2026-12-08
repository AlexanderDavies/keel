---
name: data-and-sync
description: Use when changing how the iOS app stores or syncs data, such as repositories, the GRDB store, migrations, queries, retention and logout wipes, the persisted outbox, backlog sync cursors or one-shot operations.
paths: ["app/**"]
---

Carries guide §6, §8.

# iOS app — data & sync

> § numbers are sections of the iOS architecture guide, carried here whole; the plugin README maps each section
> to its skill. `<App>` is the app's name.

## 6. Data layer

### 6.1 Repository protocols

```swift
protocol OrderRepository: Sendable {
    func localOrders() async -> [Order]                       // instant, from the store
    func updates() async -> AsyncStream<[Order]>              // live, via store observation
    func sync() async throws                                   // reconcile with the server (§8.3)
    func place(_ draft: OrderDraft) async throws -> OrderId   // persist → outbox → send (§8.1)
}
```

### 6.2 Local store — GRDB
One database opened in `<App>FoundationStorage`; repositories use it. Encrypted with SQLCipher when it holds
sensitive data (§16.2).

### 6.3 Schema & migrations

```swift
var migrator = DatabaseMigrator()
migrator.registerMigration("v1.orders") { db in
    try db.create(table: "order") { t in
        t.column("id", .text).primaryKey()                   // client-generated (§8.1)
        t.column("title", .text).notNull()
        t.column("placedAt", .datetime).notNull().indexed()
        t.column("status", .text).notNull()
    }
}
```

Append-only migrations (never edit a shipped one); `Codable` records; mappers keep GRDB types below the
repository; tests run migrations on an in-memory database.

### 6.4 Queries
Keyset pagination, joins over N+1, FTS5 for local search. Sort by the timestamp users care about with a stable
tiebreaker.

### 6.5 Offline-first
The store is the single source of truth: render from it before any network call, then reconcile. An in-memory
cache may front hot reads; never a second persistent source. Out-of-order arrivals are inserted by sort key.

> **Keel note (not guide text):** a screen showing the user's data keeps the stored data on screen, with an
> error affordance (banner or inline retry), when a refresh fails. The skeleton's Home replaces a stale server
> status with the error state only because it is a health probe — a stale "server is up" would mislead.

### 6.6 Local retention & deletion
Every table has a retention rule. Logout and account deletion wipe user data (store, Keychain items, caches)
— tested.

### 6.7 Refuse
GRDB types above the repository; a second source of truth; `OFFSET` on large tables; sensitive data outside
the encrypted store.

> **In this project:** `<App>FoundationStorage` opens the one database (`AppDatabase`) and owns
> `KeyStorage`; `<App>DataHome` registers `HomeMigrations` (append-only, a retention comment per table) and
> maps store failures to `StatusStoreError` in `GRDBStatusRepository`, whose `wipeUserData()` empties its table on
> sign-out (§6.6, called from the composition root once the app signs in); `ClientID` (in
> `<App>FoundationUtilities`) is the client id §8.1 asks for.

## 8. Offline & sync

### 8.1 Persisted outbox — never lose a write
1. Generate a **client id** for the operation.
2. **Persist** the item with status `sending` (and its outbound payload in the outbox) **before** any network
   call.
3. Send when connected; mark `sent` on success; `failed` with a retry affordance on permanent failure.
4. Replay the outbox in order on reconnect and on launch.
5. **At launch, items still `sending` from a killed process** are replayed or marked `failed` — never left
   showing "Sending…".

The server dedupes on the client id, so replays are safe.

### 8.2 Persist before publish
Flows that create local secrets or state and then publish part of it (registration, enrolment) persist
everything local first, then publish, and are idempotent/resumable — a crash resumes instead of regenerating
and orphaning what the server already has.

### 8.3 Backlog sync & high-water mark
- The client stores its own opaque cursor in the local store.
- Each page: dedupe on id → process → persist → **advance the cursor only after persisting**.
- **Transient local failure** (DB write, dedupe read): stop, retry later, don't advance.
- **Permanent failure** (malformed, or a one-shot operation already consumed): **skip, count, tell the user**,
  advance. Holding the cursor on a permanent failure wedges every later item.
- If the server applies a settle window, pull again a few seconds after the first pull.
- Trigger sync on launch, on foreground (§11.1), on reconnect, and on silent push (§11.3).

### 8.4 One-shot operations
For destructive or consume-once operations (decrypt-once, single-use tokens): persist the result immediately
— retrying can't succeed. If the write fails, retry it in place and keep the result visible for the session
with an error.

### 8.5 Refuse
Dropping a write on a transient error; advancing a cursor before persisting; holding it on a permanent
failure; stuck "Sending…"; trusting server order over client ids + sort keys.
