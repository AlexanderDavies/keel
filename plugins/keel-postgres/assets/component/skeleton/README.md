# {{component}}

Local Postgres 18 for {{AppName}} with a Flyway sidecar, scaffolded by Keel (`keel-postgres`). See `CLAUDE.md` for the
rules and the skills that carry them.

| Task | Command |
|------|---------|
| Start with the rest of the app | `../dev.sh up` (from the repo root) |
| Database only | `docker compose up -d` here |
| Re-apply migrations | `docker compose run --rm flyway` |
| Reset (drops all data) | `docker compose down -v` |

Postgres listens on `localhost:{{port_postgres}}`, database `{{app_name_sql}}`. Local-only passwords:

| Role | Password | Used by |
|------|----------|---------|
| `postgres` | `local-only-postgres` | Bootstrap superuser: runs `initdb/` once; not used by the app or Flyway |
| `{{app_name_sql}}_owner` | `local-only-owner` | Flyway; owns the database and `public`; not a superuser |
| `{{app_name_sql}}_app` | `local-only-app` | The server; DML only, no DDL, no access to `flyway_schema_history` |
| `{{app_name_sql}}_monitor` | `local-only-monitor` | The telemetry Collector; member of `pg_monitor` only, no other grants |

The roles are created once per volume. A development volume made before the monitor role existed is recreated:
`../dev.sh down`, then remove the volume (`docker compose down -v` here). To keep its data instead, add the role by
hand once, with the database running:

```bash
docker compose exec -T postgres psql -U postgres -d {{app_name_sql}} <<'SQL'
CREATE ROLE {{app_name_sql}}_monitor LOGIN PASSWORD 'local-only-monitor';
GRANT pg_monitor TO {{app_name_sql}}_monitor;
SQL
```

The Flyway container exits once migrations are applied; that is expected. The idle `migrated` service starts only
after Flyway succeeds, so `../dev.sh up` waits for the migrations and fails when one fails: its exit 0 is the signal
that the migrations applied. A running `migrated` only means they succeeded at some point; `docker compose ps --all`
shows Flyway's exit code for the latest run. `migrations/` is the single source of truth for the schema. Slow
statements (over 200 ms) are logged and `pg_stat_statements` is loaded.
