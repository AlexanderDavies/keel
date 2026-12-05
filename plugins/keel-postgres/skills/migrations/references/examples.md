# Migration examples

Long examples for `keel-postgres:migrations`. Every file name is the next free version in the project; the numbers
here are illustrative.

## Renaming a column: expand, migrate, contract

Renaming `orders.state` to `orders.status` in one `ALTER TABLE … RENAME` breaks every running server that still
reads `state`. Across three releases instead:

**Release 1 — expand.** Add the new column; the server keeps reading `state` and starts writing both.

```sql
-- V20__add_orders_status.sql
ALTER TABLE orders ADD COLUMN status text;
ALTER TABLE orders ADD CONSTRAINT orders_status_check
  CHECK (status IN ('open', 'paid', 'cancelled')) NOT VALID;
```

**Release 2 — migrate.** Backfill the old rows, enforce the constraints, and switch the server's reads to `status`
(it still writes both, so release 1 can keep running during the deploy).

```sql
-- V21__backfill_orders_status.sql
-- V21__backfill_orders_status.sql.conf contains one line: executeInTransaction=false
DO $$
DECLARE
  last_id bigint := 0;
  max_id  bigint;
BEGIN
  SELECT coalesce(max(id), 0) INTO max_id FROM orders;
  WHILE last_id < max_id LOOP
    UPDATE orders SET status = state
     WHERE id > last_id AND id <= last_id + 5000 AND status IS NULL;
    last_id := last_id + 5000;
    COMMIT;
  END LOOP;
END $$;
```

Each batch reads only its own key range, so the cost per batch stays flat; re-selecting
`WHERE status IS NULL ORDER BY id LIMIT 5000` instead rescans every finished row on each batch. With `uuid` keys
(UUIDv7, so ordered by time) step by keyset instead of arithmetic: take the batch's last key with
`SELECT max(id) FROM (SELECT id FROM orders WHERE id > last_id ORDER BY id LIMIT 5000) b`, update
`WHERE id > last_id AND id <= that key AND status IS NULL`, and stop when it is null.

```sql
-- V22__validate_orders_status.sql
ALTER TABLE orders VALIDATE CONSTRAINT orders_status_check;
ALTER TABLE orders ADD CONSTRAINT orders_status_not_null CHECK (status IS NOT NULL) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT orders_status_not_null;
ALTER TABLE orders ALTER COLUMN status SET NOT NULL;
ALTER TABLE orders DROP CONSTRAINT orders_status_not_null;
```

**Release 3 — contract.** Once no deployed server reads or writes `state`, stop writing it and drop it.

```sql
-- V23__drop_orders_state.sql
ALTER TABLE orders DROP COLUMN state;
```

Dropping a column is a catalog change, not a rewrite; it still needs the `ACCESS EXCLUSIVE` lock, so the 5s
`lock_timeout` protects it like any other `ALTER TABLE`.

## A column with a volatile default

`ADD COLUMN … DEFAULT uuidv7()` (or `clock_timestamp()`) rewrites the whole table under `ACCESS EXCLUSIVE`, because
every row gets a different value. Split it:

```sql
-- V30__add_orders_public_id.sql
ALTER TABLE orders ADD COLUMN public_id uuid;
ALTER TABLE orders ALTER COLUMN public_id SET DEFAULT uuidv7();   -- new rows only, no rewrite
```

Backfill `public_id` in batches as above, then `NOT NULL` through a validated check, and the unique index
concurrently:

```sql
-- V32__index_orders_public_id.sql   (alone in its file)
CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS orders_public_id_key ON orders (public_id);

-- V33__add_orders_public_id_unique.sql
ALTER TABLE orders ADD CONSTRAINT orders_public_id_key UNIQUE USING INDEX orders_public_id_key;
```

## When `CREATE INDEX CONCURRENTLY` fails

A failed concurrent build (lock timeout, duplicate values for a unique index, cancelled deploy) leaves the index
behind marked `INVALID` and a failed row in `flyway_schema_history`; the next `migrate` stops on it. `IF NOT EXISTS`
does not help: the invalid index exists. To recover:

1. Find the cause (`pg_stat_activity` for a long transaction; duplicates for a unique index) and fix it.
2. Drop the invalid index: `DROP INDEX CONCURRENTLY IF EXISTS orders_owner_sub_idx;`
3. `flyway repair` removes the failed history row (it does not touch applied, successful rows).
4. Re-run `flyway migrate`; the unchanged file builds the index again.

Locally, `docker compose down -v` and `docker compose run --rm flyway` does the same from scratch.

## Indexes on a populated partitioned table

`CREATE INDEX CONCURRENTLY` is not allowed on a partitioned table. Create the parent index without recursing, build
each partition's index concurrently, and attach them; the parent index becomes valid once every partition has one.

```sql
-- V40__index_events_owner_sub.sql
CREATE INDEX IF NOT EXISTS events_owner_sub_idx ON ONLY events (owner_sub);

-- V41__index_events_partitions_owner_sub.sql   (non-transactional: CONCURRENTLY; one statement per partition)
CREATE INDEX CONCURRENTLY IF NOT EXISTS events_2026_12_owner_sub_idx ON events_2026_12 (owner_sub);
CREATE INDEX CONCURRENTLY IF NOT EXISTS events_2027_01_owner_sub_idx ON events_2027_01 (owner_sub);
CREATE INDEX CONCURRENTLY IF NOT EXISTS events_default_owner_sub_idx ON events_default (owner_sub);

-- V42__attach_events_owner_sub_idx.sql
ALTER INDEX events_owner_sub_idx ATTACH PARTITION events_2026_12_owner_sub_idx;
ALTER INDEX events_owner_sub_idx ATTACH PARTITION events_2027_01_owner_sub_idx;
ALTER INDEX events_owner_sub_idx ATTACH PARTITION events_default_owner_sub_idx;
```

Partitions created after this get the index automatically from the parent.
