---
paths: ["{{component}}/**"]
---

<!-- keel:begin postgres-rules -->
# Postgres rules digest

- `{{component}}/migrations/` is the only source of the schema: Flyway, `V<n>__<verb>_<thing>.sql`, forward-only, immutable once merged.
- Migrations run under Flyway's `lock_timeout` (never raise or clear it); constraints and foreign keys go in `NOT VALID` then `VALIDATE`; backfill in batches; indexes on populated tables `CONCURRENTLY` in their own migration.
- Destructive changes follow expand, migrate, contract.
- Keys are `bigint GENERATED ALWAYS AS IDENTITY`, or `uuid DEFAULT uuidv7()` when the id leaves the service.
- `timestamptz`, `text` + `CHECK`, `numeric` or minor-unit `bigint` for money, `jsonb` never `json`, no `enum` types.
- `NOT NULL` and constraints in the database, in the same migration as the column; index every foreign key.
- Large tables are partitioned when created; retention drops partitions.
- Two roles: owner (Flyway, DDL) and app (DML only). The server never connects as the owner.
- Reference users by token `sub` only; no PII, no speculative columns or indexes.
- Run the migrations against a clean container and inspect the result before reporting done.

Load before editing (Skill tool, `keel-postgres:<skill>`):

- Migrations, Flyway, locking, expand/contract: `keel-postgres:migrations`
- Tables, types, indexes, partitions, roles, retention: `keel-postgres:schema-and-data`

Full rules: the keel-postgres skills (listed in {{component}}/CLAUDE.md).
<!-- keel:end postgres-rules -->
