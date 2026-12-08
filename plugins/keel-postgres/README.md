# keel-postgres

Keel stack plugin for a local Postgres 18 database in `db/` (or another folder you choose), with a Flyway sidecar that
applies `migrations/`, the single source of truth for the schema. It depends on `keel-core`.

## What it provides

| Kind | Name | Purpose |
|------|------|---------|
| Assets | `assets/component/` | What `keel add-component` writes: `docker-compose.yml`, `initdb/01-roles.sql`, empty `migrations/`, `CLAUDE.md`, rules, CI job, `dev.sh` entry |
| Skill | `migrations` | Flyway naming and immutability, lock timeouts, non-blocking changes, batched backfills, expand/migrate/contract |
| Skill | `schema-and-data` | Keys, types, constraints, no `enum` types, `jsonb`, indexes, partitioning, roles, retention, query visibility |
| Skill | `scaffold` | User-run (`/keel-postgres:scaffold <folder>`): adds a Postgres component, commits and checkpoints |
| Skill | `refresh` | Run by `/keel-core:upgrade`: refreshes each Postgres component's Keel blocks |
| Agent | `reviewer` | Stack review of a Postgres component and the database access of a wired server |

## What the assets set up

- Postgres 18 pinned to an exact patch tag, Flyway pinned to an exact tag, host port allocated per folder (5432, then 5433, ...).
- Three roles: `<app_name_sql>_owner` (owns the schema, used by Flyway), `<app_name_sql>_app` (DML only, used by the
  server) and `<app_name_sql>_monitor` (`pg_monitor` only, scraped by the `keel-otel` Collector; password
  `local-only-monitor`), where `<app_name_sql>` is the app name with `-` replaced by `_`. Local-only passwords. A
  development volume created before the monitor role existed must be recreated (`dev.sh down`, remove the volume),
  or given the role by hand (the component README has the SQL).
- `pg_stat_statements` loaded, statements over 200 ms logged, `lock_timeout` set for migrations, and Flyway's lock
  held per session so `CREATE INDEX CONCURRENTLY` migrations work.
- A CI job that runs `flyway migrate` then `flyway validate` against a throwaway Postgres service container.
- Facts (image tags, roles, timeouts, port) recorded in `.keel/project.json` under `stacks` for wiring.
- `dev.sh up` waits on the idle `migrated` service, which starts only after Flyway succeeds.
- A Spring Boot component is wired to it with `keel-spring-boot:wire-postgres`.

To install it by hand:

```
/plugin install keel-postgres --marketplace AlexanderDavies/keel
```
