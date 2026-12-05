# Database (Postgres)

<!-- keel:begin postgres -->
Postgres 18 is the system of record, run locally in Docker with a Flyway sidecar that applies `migrations/` on start.
Root `CLAUDE.md` owns invariants, workflow and principles. Server-side persistence patterns (locking, projections,
keyset pagination, upserts, short transactions) live in `keel-spring-boot:persistence`.

## What lives here

| Path | Purpose |
|------|---------|
| `docker-compose.yml` | Postgres (pinned tag), the Flyway sidecar and `migrated`, which `dev.sh up` waits on |
| `initdb/` | First-start SQL: the app role, `pg_stat_statements`, default privileges |
| `migrations/` | **Single source of truth for the schema** |
| `README.md` | How to run the database locally |

The schema overview (tables, owner aggregate, retention) is project-owned: it sits below, outside this block.

## Guardrails

1. Migrations are forward-only and immutable once merged; fix forward. Destructive changes: expand, migrate, contract.
2. Reference identity by `sub`; no emails, names or other PII.
3. Retention per table, the shortest that satisfies the feature.
4. No sensitive data in logs; query logging never captures payloads.
5. No speculative columns or indexes; each is driven by a failing test or a measured query.
6. Owner role runs Flyway; app role has DML only. Timeouts come from `stack.json` (`.keel/project.json` `stacks`).

## Rules: loaded as skills

| Need | Skill |
|------|-------|
| Flyway, locking, non-blocking and expand/contract migrations | `keel-postgres:migrations` |
| Tables, types, keys, indexes, partitions, roles, retention | `keel-postgres:schema-and-data` |

## Commands

| Task | Command |
|------|---------|
| Run with the app | `../dev.sh up` |
| Database only | `docker compose up -d` |
<!-- keel:end postgres -->

## Schema overview

Keep this table current as tables are added.

| Table | Owner aggregate | Retention | Partitioned |
|-------|-----------------|-----------|-------------|
| | | | |

## Project notes

<!-- Project-owned: anything specific to this database (data classes, retention decisions, environments). -->
