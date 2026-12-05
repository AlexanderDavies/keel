---
name: migrations
description: Use when writing, ordering or fixing Flyway migrations in a Postgres component, including lock timeouts, backfills, new constraints and expand-migrate-contract changes.
paths: ["db/**"]
---

# Postgres — migrations

> The shape of the data (keys, types, constraints, indexes, partitions, roles): `keel-postgres:schema-and-data`.
> Queries the server runs: `keel-spring-boot:persistence`. Long examples: [references/examples.md](references/examples.md).

## Files

- `<folder>/migrations/` is the only source of the schema. A wired server's build copies it onto its classpath;
  never write DDL anywhere else.
- Versioned files are `V<n>__<verb>_<thing>.sql`: the next integer, a verb, the object.
  `V3__create_orders.sql`, `V4__add_orders_region.sql`, `V5__index_orders_created_at.sql`,
  `V6__validate_order_lines_order_fk.sql`. Repeatable `R__<name>.sql` only for views and functions.
- One concern per file. A file that creates a table carries that table's constraints and first indexes.
- **Never edit a migration once it is merged or applied anywhere but your own container.** Flyway checksums every
  file and `flyway validate` fails in CI. Fix forward with a new file. Never `flyway repair` to hide an edit.
  An unmerged file applied only locally may change: reset with `docker compose down -v`.
- Do not rename Flyway's table (`flyway_schema_history`) or change its default schema: an event trigger from
  `initdb/` revokes the app role's access to that table by name. Migrations run as `<app>_owner`; no `SET ROLE`.

## Locks and timeouts

Flyway runs every migration with `SET lock_timeout = '5s'` (its init SQL, `migration_lock` in `stack.json`) and no
statement timeout. Most `ALTER TABLE` forms take an `ACCESS EXCLUSIVE` lock; queued behind a long query it would
block every read and write after it. With the timeout it fails instead, Postgres rolls the migration back, and you
re-run it.

- Never raise or clear `lock_timeout` to make a migration pass; find the long transaction
  (`pg_stat_activity`) or run it at a quieter time.
- Flyway takes a session-level lock (`FLYWAY_POSTGRESQL_TRANSACTIONAL_LOCK=false` in `docker-compose.yml` and CI);
  keep it wherever Flyway runs, or `CREATE INDEX CONCURRENTLY` waits on Flyway's own open transaction.

## Constraints with the column

A new column arrives with its `NOT NULL`, default, `CHECK`, `UNIQUE` or foreign key in the same migration. A
constant default is a catalog change, not a rewrite. On a large populated table a `CHECK` or foreign key added with
the column still scans every row under the exclusive lock: add it `NOT VALID` in that migration, validate it later.

```sql
-- New or small table: inline
ALTER TABLE orders ADD COLUMN channel text NOT NULL DEFAULT 'web' CHECK (channel IN ('web', 'app', 'phone'));

-- Populated table: the same column, its check NOT VALID; VALIDATE CONSTRAINT in a later migration
ALTER TABLE orders ADD COLUMN channel text NOT NULL DEFAULT 'web';
ALTER TABLE orders ADD CONSTRAINT orders_channel_check CHECK (channel IN ('web', 'app', 'phone')) NOT VALID;
```

## Non-blocking changes on a populated table

| Change | Do it as |
|--------|----------|
| Foreign key or `CHECK` | `ADD CONSTRAINT … NOT VALID`; `VALIDATE CONSTRAINT` in a later migration |
| `NOT NULL` on an existing column | Validated `CHECK (col IS NOT NULL)`; `SET NOT NULL` (no scan); drop the check. Postgres 18 also takes `ADD CONSTRAINT … NOT NULL col NOT VALID` + `VALIDATE`; the check route is the one taught here |
| Index | `CREATE INDEX CONCURRENTLY`, with no transactional statement in its file |
| `UNIQUE` | Unique index `CONCURRENTLY`; `ADD CONSTRAINT … UNIQUE USING INDEX` |
| Column with a volatile default (`uuidv7()`, `clock_timestamp()`) | Add it nullable; `SET DEFAULT` for new rows; backfill; `NOT NULL` as above |
| Type change, rename, split, drop | Expand, migrate, contract (below) |
| Filling a new column | Batched backfill (below), never one `UPDATE` over a large table |

`NOT VALID` checks new rows at once and skips the scan; `VALIDATE` scans under a lock that lets reads and writes go
on.

```sql
-- V7__add_order_lines_order_fk.sql
ALTER TABLE order_lines ADD CONSTRAINT order_lines_order_id_fkey
  FOREIGN KEY (order_id) REFERENCES orders (id) NOT VALID;

-- V8__validate_order_lines_order_fk.sql
ALTER TABLE order_lines VALIDATE CONSTRAINT order_lines_order_id_fkey;
```

```sql
-- V9__check_orders_region_not_null.sql
ALTER TABLE orders ADD CONSTRAINT orders_region_not_null CHECK (region IS NOT NULL) NOT VALID;

-- V10__set_orders_region_not_null.sql
ALTER TABLE orders VALIDATE CONSTRAINT orders_region_not_null;
ALTER TABLE orders ALTER COLUMN region SET NOT NULL;
ALTER TABLE orders DROP CONSTRAINT orders_region_not_null;
```

## Indexes on populated tables

```sql
-- V11__index_orders_owner_sub.sql   (only CONCURRENTLY statements in this file)
CREATE INDEX CONCURRENTLY IF NOT EXISTS orders_owner_sub_idx ON orders (owner_sub);
```

Flyway sees `CONCURRENTLY` and runs the file outside a transaction; several concurrent builds may share the file,
but a transactional statement beside them makes Flyway refuse it. The 5s `lock_timeout` also bounds the build's wait
for older transactions, so a long-running transaction makes it fail. A failed build leaves an `INVALID` index that
`IF NOT EXISTS` then skips: after the migration, check
`SELECT indexrelid::regclass FROM pg_index WHERE NOT indisvalid;` is empty; an invalid index is dropped
`CONCURRENTLY` and rebuilt (recovery and partitioned tables: the references). A table created in the same migration
needs no `CONCURRENTLY`.

## Batched backfills

A few thousand rows: one `UPDATE` in the migration. More: commit between batches so locks and the transaction stay
short. Mark the file non-transactional with a sibling `V<n>__<verb>_<thing>.sql.conf` holding
`executeInTransaction=false`. Step through key ranges (a loop that re-selects `WHERE region IS NULL … LIMIT` rescans
the finished rows on every batch), and keep the `IS NULL` so a re-run skips what is done. Rows inserted after
`max_id` is read already get the new value from the default or from the server. This steps a `bigint` key; for
`uuid` (UUIDv7) keys step by keyset instead (the references).

```sql
-- V12__backfill_orders_region.sql   (+ V12__backfill_orders_region.sql.conf: executeInTransaction=false)
DO $$
DECLARE
  last_id bigint := 0;
  max_id  bigint;
BEGIN
  SELECT coalesce(max(id), 0) INTO max_id FROM orders;
  WHILE last_id < max_id LOOP
    UPDATE orders SET region = 'eu'
     WHERE id > last_id AND id <= last_id + 5000 AND region IS NULL;
    last_id := last_id + 5000;
    COMMIT;
  END LOOP;
END $$;
```

A backfill that must run for long beside live traffic, or that needs domain logic, is a server job
(`keel-spring-boot:jobs-and-operations`) between the expand and contract releases, not a migration.

## Expand, migrate, contract

A change that a running server version would trip over (rename, type change, split, drop, new `NOT NULL` without a
default) ships across releases, each step its own migration:

1. **Expand:** add the new shape beside the old (new column or table, nullable, no reader yet).
2. **Migrate:** the server writes both and reads the new; backfill the old rows; add and validate constraints.
3. **Contract:** once no released server reads the old shape, drop it.

Destructive changes carry a written plan in the change's design. Full rename example: the references.

## Verify before done

From the component folder, apply everything to an empty database and look at the result:

```sh
docker compose down -v && docker compose run --rm flyway
docker compose exec postgres psql -U postgres -d <database> -c '\d+ orders'
```

For a change to a populated table, insert representative rows first and re-run the new migration on them.
