---
name: persistence
description: Use when editing schema migrations, repositories, queries or data retention in server/.
paths: ["server/**"]
---

# Spring Boot server — persistence

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.

## 9. Persistence & schema

### 9.1 Flyway
- `db/migrations/V{n}__{snake_case}.sql`; repeatables `R__{name}.sql`; the server's Flyway points there.
- **Forward-only, immutable once merged.** Fix forward.
- Destructive changes ship with a migration plan and follow **expand → migrate → contract** across releases
  (§20.3).
- Constraints (`NOT NULL`, `UNIQUE`, FKs) go in the same migration as the column.
- Schema changes are driven by a failing integration test.
- A test asserts migrations ran (table exists in `public`) — a missing Boot 4 module makes Flyway silently
  skip (§19.2).

### 9.2 Optimistic locking
Every aggregate has a `version`. Save with `UPDATE … WHERE id = ? AND version = ?` (or JPA `@Version`);
0 rows → `OptimisticLockingFailure`. Retries match this domain exception (§10.1).

### 9.3 Keyset pagination with an opaque cursor

```sql
SELECT … FROM order_event
WHERE customer_id = :customer
  AND (created_at, id) > (:cursorCreatedAt, :cursorId)
  AND created_at < now() - interval '3 seconds'      -- settle window
ORDER BY created_at, id
LIMIT :limit
```

- `(timestamp, id)` gives a total order; the cursor is opaque (encoded), never a raw sequence.
- **Settle window:** `created_at` defaults to transaction *start*, so a long transaction can commit a row
  behind a cursor already returned. Withhold very recent rows; clients pull again shortly after.
- Always scope to the caller from the JWT.

### 9.4 Atomic claims

```sql
UPDATE pool SET claimed_at = now()
WHERE id = (SELECT id FROM pool WHERE owner = :owner AND claimed_at IS NULL
            ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED)
RETURNING *;
```

Specify the exhausted-pool behaviour in the spec.

### 9.5 Idempotent upserts
"Publish my current state" endpoints replace rather than append. With JPA, `flush()` between a delete and the
insert that replaces it.

### 9.6 Data minimisation & retention
Reference users by `sub`; never copy emails or profile data. Every table has a retention rule (shortest that
satisfies the feature), enforced by a job (§12.4). Query logging is off for tables with sensitive content.
