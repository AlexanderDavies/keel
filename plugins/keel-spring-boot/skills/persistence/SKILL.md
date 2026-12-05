---
name: persistence
description: Use when editing repositories, query adapters, SQL, transactions, schema migrations or data retention in the Spring Boot component.
paths: ["server/**"]
---

# Spring Boot server — persistence

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.
> This skill is the server side: how code writes and reads. The schema itself (ids, types, constraints, indexes,
> partitions, retention per table) is `keel-postgres:schema-and-data`; changing a live database is
> `keel-postgres:migrations`. Full examples: [references/examples.md](references/examples.md).

## 9. Persistence & schema

### 9.1 Flyway
- Migrations live in the Postgres component's `migrations/` (repo-level `db/migrations/` by default), named and
  written per `keel-postgres:migrations`; the server's Flyway reads them — never a second copy in the repo.
- **Forward-only, immutable once merged.** Fix forward; destructive changes follow
  **expand → migrate → contract** across releases (§20.3).
- Schema changes are driven by a failing integration test.
- A test asserts migrations ran (table exists in `public`) — a missing Boot 4 module makes Flyway silently
  skip (§19.2).

### 9.2 Writes: the whole aggregate, with its version
A use case that changes state loads the whole root through its repository port, changes it through the root
(§5) and saves it. It never updates a partial row around the root (`UPDATE orders SET status = ? WHERE id = ?`
from a use case or a "quick" adapter method): that skips the invariants and the version.

Every aggregate has a `version`. Save with `UPDATE … SET …, version = version + 1 WHERE id = ? AND version = ?`
(or JPA `@Version`); 0 rows → `OptimisticLockingFailure`. Retries match this domain exception (§10.1).
`OrderRepositoryPort` has `findById` and `save` and little else — no lists, search or counts (§2.1).

### 9.3 Reads: projections through a query port
A read that changes nothing (lists, search, reports, collection `GET`s) goes query use case → `OrderQueryPort` →
`PostgresOrderQueryAdapter` and returns projections (§2.1): `record`s of only the columns it shows.

- **Named columns, never `SELECT *`**, never an aggregate, never the repository port.
- **Keyset pagination**, newest first, with an index matching the sort (`(owner_sub, created_at DESC, id DESC)`,
  `keel-postgres:schema-and-data`):

```sql
SELECT id, status, total_minor, currency, created_at      -- OrderQueries.LIST_FOR_OWNER
FROM orders
WHERE owner_sub = :ownerSub
  AND (created_at, id) < (:lastCreatedAt, :lastId)        -- omitted on the first page
ORDER BY created_at DESC, id DESC
LIMIT :limit                                               -- fetch limit + 1 to know if there is a next page
```

- With `JdbcClient` (Keel's wiring), write that predicate; `.query(OrderSummary.class).list()` maps the record.
- With a Spring Data JPA repository, scroll by keyset instead of `Pageable` offsets:
  `Window<OrderSummaryView> findFirst20ByOwnerSubOrderByCreatedAtDescIdDesc(String ownerSub, ScrollPosition position)`,
  first page `ScrollPosition.keyset()`, next page `window.positionAt(window.size() - 1)` while `window.hasNext()`.
  The sort must end in a unique column (`id`); use an interface projection declaring the sort keys, then
  `window.map(...)` to the record (the references).
- `OFFSET` only for small, bounded pages (an admin list capped at a few pages); a large `OFFSET` reads and
  discards every skipped row, and rows shift under it as others are inserted.
- **The cursor is opaque:** the last row's `(created_at, id)`, encoded (base64url JSON), never an offset or a raw
  sequence. Ids that leave the service are `uuid` (UUIDv7), per `keel-postgres:schema-and-data`.
- **Settle window** for feeds a client follows to the end: `created_at` defaults to transaction *start*, so a
  long transaction can commit a row behind a cursor already returned. Withhold very recent rows
  (`AND created_at < now() - interval '3 seconds'`); clients pull again shortly after.
- Always scope to the caller from the JWT (`owner_sub = :ownerSub`), never a request parameter (§16.2).
- No domain rule in the query: no SQL `CASE` re-deciding what the aggregate decides (§5.8).

### 9.4 Short transactions
- **One use case, one transaction**, opened by the commit helper (§6.2) — not per adapter call, not across use
  cases. A query use case needs none unless several queries must agree (`@Transactional(readOnly = true)`, §10.2).
- **No network call inside a transaction** — no HTTP, Kafka or other service while a connection and row locks
  are held. Call out before the transaction or after commit; when the side effect must be atomic with the write,
  the outbox carries it (§11.4).
- `idle_in_transaction_session_timeout` (from the db's `stack.json`) kills a session that idles in a
  transaction; treat hitting it as a bug, not something to raise.

### 9.5 No N+1
Related rows come in one query — a join, or `WHERE order_id = ANY(:orderIds)` with an **array** parameter
(`UUID[]` or `Long[]`; a `List` is expanded into `?, ?, ?`, which `ANY` rejects) — never one query per parent row. Writes of
many rows are batched (`NamedParameterJdbcTemplate.batchUpdate`; pgjdbc `reWriteBatchedInserts=true`). With JPA,
`IDENTITY` ids turn off Hibernate's insert batching; fetch associations with a join, not lazy loads in a loop.
An integration test that asserts the statement count catches a regression.

### 9.6 Atomic claims

```sql
UPDATE pool SET claimed_at = now()
WHERE id = (SELECT id FROM pool WHERE owner_sub = :owner AND claimed_at IS NULL
            ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED)
RETURNING id, claimed_at;
```

Specify the exhausted-pool behaviour in the spec.

### 9.7 Upserts
Insert-or-update is one statement on a unique key, never read-then-insert (two requests both read "absent" and
one fails or duplicates):

```sql
INSERT INTO device_state (owner_sub, device_id, state, updated_at)
VALUES (:ownerSub, :deviceId, :state, now())
ON CONFLICT (owner_sub, device_id) DO UPDATE
  SET state = EXCLUDED.state, updated_at = EXCLUDED.updated_at;
```

`ON CONFLICT … DO NOTHING` records an idempotency key once; `RETURNING` then yields no row for a duplicate,
which tells the caller it already ran (§10.5). "Publish my current state" endpoints replace rather than append.

### 9.8 Data minimisation & retention
Reference users by `sub`; never copy emails or profile data. Every table has a retention rule (shortest that
satisfies the feature, recorded per `keel-postgres:schema-and-data`), enforced by a job (§12.4). Query logging is
off for tables with sensitive content.
