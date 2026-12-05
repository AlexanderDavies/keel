# Schema examples

Long examples for `keel-postgres:schema-and-data`.

## Partition upkeep from a server job

The table is created partitioned (see the skill). Partitions are created ahead of the data, and old ones dropped for
retention, by a scheduled job in the server (`keel-spring-boot:jobs-and-operations`); a plain Postgres image needs no
extension for it. The server only ever connects as the app role, which has no DDL. So a migration, run as the
owner, creates `SECURITY DEFINER` functions that do the DDL as the owner, and grants the app role nothing but
`EXECUTE` on them. Each function:

- pins `search_path` with `pg_temp` last (`SET search_path = pg_catalog, public, pg_temp`). Left out, `pg_temp` is
  searched *first*, so a caller's `CREATE TEMP TABLE pg_inherits (…)` would shadow the catalog inside the function;
- schema-qualifies every table and catalog it names (`public.events`, `pg_catalog.pg_inherits`,
  `pg_catalog.pg_class`), so even a wrong `search_path` cannot hand it a caller's object;
- checks its input, so the app role can create only near-future partitions and drop only past retention;
- builds DDL with `format()` and `%I` / `%L`, never string concatenation;
- sets its own short `lock_timeout`, and is idempotent so a failed run retries on the next schedule.

```sql
-- V15__create_events_partition_functions.sql
CREATE FUNCTION create_events_partition(month date) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
SET lock_timeout = '2s'
AS $$
DECLARE
  first_day date := date_trunc('month', month)::date;
  name      text := 'events_' || to_char(first_day, 'YYYY_MM');
BEGIN
  IF first_day < date_trunc('month', now())::date
     OR first_day > (date_trunc('month', now()) + interval '3 months')::date THEN
    RAISE EXCEPTION 'partition month % is outside the next three months', first_day;
  END IF;
  EXECUTE format('CREATE TABLE IF NOT EXISTS public.%I PARTITION OF public.events FOR VALUES FROM (%L) TO (%L)',
                 name, first_day, (first_day + interval '1 month')::date);
  RETURN name;
END $$;
REVOKE ALL ON FUNCTION create_events_partition(date) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION create_events_partition(date) TO order_hub_app;

CREATE FUNCTION drop_events_partitions_before(cutoff date) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
SET lock_timeout = '2s'
AS $$
DECLARE
  part    record;
  dropped integer := 0;
BEGIN
  IF cutoff > (now() - interval '30 days')::date THEN
    RAISE EXCEPTION 'cutoff % is inside the 30-day retention', cutoff;
  END IF;
  FOR part IN
    SELECT c.relname
      FROM pg_catalog.pg_inherits i JOIN pg_catalog.pg_class c ON c.oid = i.inhrelid
     WHERE i.inhparent = 'public.events'::regclass
       AND c.relname ~ '^events_[0-9]{4}_[0-9]{2}$'
       AND to_date(substr(c.relname, 8), 'YYYY_MM') + interval '1 month' <= cutoff
  LOOP
    EXECUTE format('ALTER TABLE public.events DETACH PARTITION public.%I', part.relname);
    EXECUTE format('DROP TABLE public.%I', part.relname);
    dropped := dropped + 1;
  END LOOP;
  RETURN dropped;
END $$;
REVOKE ALL ON FUNCTION drop_events_partitions_before(date) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION drop_events_partitions_before(date) TO order_hub_app;
```

`order_hub_app` is the project's app role, as named in `initdb/01-roles.sql`. The 30 days is the table's retention
from the component's `CLAUDE.md`. Partitions the function creates are owned by the owner role, so the default
privileges give the app role DML on them as on any table.

The job calls, as the app role, `SELECT create_events_partition((date_trunc('month', now()) + interval '1 month')::date);`
well before the month starts, while the default partition is still empty (creating a range scans the default
partition for rows that belong to it), and `SELECT drop_events_partitions_before(<today minus retention>);` for
retention. Dropping whole partitions is cheaper than `DELETE` and leaves no bloat.

`DETACH PARTITION … CONCURRENTLY` would avoid the brief `ACCESS EXCLUSIVE` lock on the parent, but Postgres refuses
it while the table has a default partition (and inside a function); with one, keep the plain detach behind the
short `lock_timeout`.

Rows in the default partition mean a partition was missing; the job alerts on `SELECT count(*) FROM events_default`
being above zero rather than leaving them there.

## A lookup table instead of a closed set

When the values carry data or change often, a table replaces the `CHECK (… IN …)`:

```sql
CREATE TABLE order_statuses (
  code       text PRIMARY KEY CHECK (char_length(code) <= 32),
  label      text NOT NULL CHECK (char_length(label) <= 100),
  sort_order integer NOT NULL UNIQUE
);
INSERT INTO order_statuses (code, label, sort_order)
VALUES ('open', 'Open', 1), ('paid', 'Paid', 2), ('cancelled', 'Cancelled', 3);

ALTER TABLE orders ADD CONSTRAINT orders_status_fkey FOREIGN KEY (status) REFERENCES order_statuses (code);
```

The foreign key leads no index on `orders`, so `orders (status)` gets one if statuses are ever deleted or joined
on a hot path; a partial index for the hot subset (`WHERE status = 'open'`) is often the better choice.

## An exclusion constraint

No two bookings of one room may overlap. Code that checks first and inserts second can be raced; the database
cannot. Equality on a plain column inside a GiST constraint needs `btree_gist`, a trusted extension the owner role
may create:

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE TABLE bookings (
  id      uuid PRIMARY KEY DEFAULT uuidv7(),
  room_id bigint NOT NULL REFERENCES rooms (id),
  during  tstzrange NOT NULL CHECK (NOT isempty(during)),
  EXCLUDE USING gist (room_id WITH =, during WITH &&)
);
```

The exclusion index also serves `room_id` lookups, so the foreign key needs no separate index.

## A covering index for a keyset-paged list

The query the server runs for "my orders, newest first":

```sql
SELECT id, status, total_minor, currency, created_at
  FROM orders
 WHERE owner_sub = $1 AND (created_at, id) < ($2, $3)
 ORDER BY created_at DESC, id DESC
 LIMIT 20;
```

An index matching the filter and the sort, carrying the other columns, answers it from the index alone:

```sql
CREATE INDEX CONCURRENTLY IF NOT EXISTS orders_owner_sub_created_at_idx
  ON orders (owner_sub, created_at DESC, id DESC) INCLUDE (status, total_minor, currency);
```

Check it with `EXPLAIN (ANALYZE, BUFFERS)`: the plan shows `Index Only Scan` and few heap fetches once the table has
been vacuumed.
