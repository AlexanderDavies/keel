---
name: schema-and-data
description: Use when designing tables, keys, column types, constraints, indexes, partitions, roles or retention in a Postgres component.
paths: ["db/**"]
---

# Postgres — schema and data

> Changing a live database: `keel-postgres:migrations`. Server queries (aggregates, projections, keyset paging,
> transactions, N+1, upserts): `keel-spring-boot:persistence`. Examples: [references/examples.md](references/examples.md).

## Before adding a table or column

1. **Reference identity by `sub`.** Users are the token `sub` (`owner_sub text NOT NULL`); never copy emails,
   names or other PII from the identity provider.
2. **Minimal cleartext metadata.** Each column of user-related data is justified in the change's spec; else ask.
3. **Retention per table.** Decide it with the table, the shortest that satisfies the feature, and record it in the
   component's `CLAUDE.md` schema overview. A server job enforces it, or a partition drop (below).
4. **No speculative columns or indexes.** Each is driven by a failing server test or a measured query.
5. **No payloads in logs.** Never `log_statement = 'all'`; no literals inlined in SQL (bind parameters), and
   outside local `log_parameter_max_length = 0` so slow-query logs carry no values.

## Identity

Primary keys are `bigint GENERATED ALWAYS AS IDENTITY`. When the id leaves the service (API paths and bodies,
events, another service, logs read by people) the key is `uuid DEFAULT uuidv7()` instead: it reveals no row counts,
invites no enumeration, and is time-ordered so inserts stay at the end of the index. `uuidv7()` is built into
Postgres 18. Never `serial`, never random v4 keys (`gen_random_uuid()`).

```sql
CREATE TABLE order_lines (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, …);
CREATE TABLE orders      (id uuid PRIMARY KEY DEFAULT uuidv7(), …);
```

## Types

| Data | Type | Not |
|------|------|-----|
| Instants | `timestamptz` | `timestamp` |
| Text | `text` with `CHECK (char_length(x) <= n)` | `varchar(n)`, `char(n)` |
| Money | `numeric(12,2)`, or `bigint` minor units, with a `currency` column beside it | `float`, `real`, `money` |
| Flags | `boolean` | integers holding 0/1 |
| Varying attributes | `jsonb` | `json`, `text` holding JSON |
| Closed set | `text` with `CHECK (x IN (…))` | `enum` types (below) |

Postgres 18 generated columns are virtual by default and cannot be indexed: write `STORED` to index one.

## Constraints

Columns are `NOT NULL` unless absence means something. Every invariant the database can hold is held there:
`CHECK`, `UNIQUE`, foreign keys, exclusion constraints. A check in code alone can be raced by two requests.

```sql
CREATE TABLE orders (
  id          uuid PRIMARY KEY DEFAULT uuidv7(),
  owner_sub   text NOT NULL CHECK (char_length(owner_sub) <= 255),
  status      text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'paid', 'cancelled')),
  total_minor bigint NOT NULL CHECK (total_minor >= 0),
  currency    text NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
  version     bigint NOT NULL DEFAULT 0,
  created_at  timestamptz NOT NULL DEFAULT now()
);
```

## Never: enum types

```sql
CREATE TYPE order_status AS ENUM ('open', 'paid');   -- never
```

Enum values cannot be removed or reordered, and adding one is a migration of its own. A closed set is `text` with
a `CHECK (status IN (…))`; changing the set is one constraint swap (`NOT VALID`, then `VALIDATE`). When the values
carry data (a label, a sort order) or change often, use a lookup table with a foreign key.

## Foreign keys

Postgres does not index the referencing column. Index every foreign key column unless it leads an existing index;
without it, deleting a parent row scans the child table and every join on it does too.

```sql
CREATE TABLE order_lines (
  id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id uuid NOT NULL REFERENCES orders (id),
  sku      text NOT NULL CHECK (char_length(sku) <= 64),
  quantity integer NOT NULL CHECK (quantity > 0)
);
CREATE INDEX order_lines_order_id_idx ON order_lines (order_id);
```

## Dynamic attributes: jsonb

Attributes that vary per row or have no fixed structure go in one `jsonb` column, never `json`. Attributes every
row has, and that queries filter or sort on, are columns. A queried nested property gets an index:

```sql
CREATE INDEX products_attributes_idx ON products USING gin (attributes jsonb_path_ops);  -- attributes @> '{"colour":"red"}'
CREATE INDEX products_brand_idx ON products ((attributes ->> 'brand'));                  -- attributes ->> 'brand' = $1
```

## Specialised indexes

Choose the index for the query that needs it, and cite that query:

| Kind | For | Example |
|------|-----|---------|
| Partial | A hot subset | `ON orders (created_at) WHERE status = 'open'` |
| Expression | A computed lookup | `ON accounts (lower(handle))` |
| Covering | Index-only reads | `ON orders (owner_sub, created_at) INCLUDE (status, total_minor)` |
| GIN | `jsonb`, arrays, full text | `USING gin (tags)` |
| BRIN | Very large append-only time columns | `ON events USING brin (created_at)` |
| GiST | Ranges, exclusion constraints | `EXCLUDE USING gist (room_id WITH =, during WITH &&)` |

A keyset-paged list needs an index matching its sort, e.g. `ON orders (owner_sub, created_at DESC, id DESC)`.
On a populated table every index is built `CONCURRENTLY` in a migration of its own (`keel-postgres:migrations`).

## Large tables: partition when created

Partition a table when it is created if it is expected to pass tens of millions of rows or drops old data by time;
converting a populated table later is a costly migration. Declarative `PARTITION BY RANGE` on time by default:

```sql
CREATE TABLE events (
  id         uuid NOT NULL DEFAULT uuidv7(),
  created_at timestamptz NOT NULL DEFAULT now(),
  payload    jsonb NOT NULL,
  PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);
CREATE TABLE events_2026_12 PARTITION OF events FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');
CREATE TABLE events_default PARTITION OF events DEFAULT;
```

The partition key is part of the primary key and of every unique constraint. A default partition catches rows
outside the created ranges. A scheduled server job (`keel-spring-boot:jobs-and-operations`) creates partitions
ahead and drops old ones for retention, never deleting rows. It runs as the app role, which has no DDL, so it calls
`SECURITY DEFINER` functions a migration creates as the owner: `search_path` pinned with `pg_temp` last, qualified
names, checked inputs, `EXECUTE` for the app role only (see the references).

## Least privilege

Two roles from `initdb/`: `<app>_owner` owns the schema and runs Flyway; `<app>_app` is the server's, with DML only.
Default privileges grant the app role DML on every table and sequence the owner creates in `public`, so migrations
need no `GRANT`. Never grant it `CREATE`, `ALL`, ownership or `TRUNCATE`; take rights away where the feature allows
(append-only: `REVOKE UPDATE, DELETE ON audit_log FROM <app>_app`). A new schema needs `GRANT USAGE` and its own
`ALTER DEFAULT PRIVILEGES`.

## Query visibility

Local Postgres loads `pg_stat_statements` and logs statements over 200 ms (`docker compose logs postgres`). Find
the costly queries, and justify an index or a rewrite with the measured plan before and after:

```sql
SELECT calls, round(mean_exec_time) AS mean_ms, query
  FROM pg_stat_statements ORDER BY total_exec_time DESC LIMIT 10;
EXPLAIN (ANALYZE, BUFFERS) SELECT id, status FROM orders WHERE owner_sub = 'sub-1' ORDER BY created_at DESC LIMIT 20;
```
