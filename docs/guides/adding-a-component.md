# Adding a component

Components are added when the product design calls for them, through `/keel-core:add-component`. A project can hold
several components of one stack (two databases, two servers), each in its own folder.

| Stack | Default folder | Plugin | Scaffold skill |
|-------|----------------|--------|----------------|
| Spring Boot | `server` | `keel-spring-boot@keel` | `/keel-spring-boot:scaffold` |
| Postgres | `db` | `keel-postgres@keel` | `/keel-postgres:scaffold` |

## Steps

1. The component is listed in `docs/specs/product.md`.
2. `keel enable-plugin <plugin>` writes it into `.claude/settings.json` (e.g. `keel-postgres@keel`).
3. You run `/reload-plugins` so the stack's skills, agents and hooks load.
4. Claude asks for the folder. `keel suggest-component --plugin <plugin>` proposes the default folder, or
   `<default>-2`, `<default>-3`, … when it is taken; you accept it or type another name. A folder name is one
   lowercase kebab-case segment, not `docs`, `scripts`, `specs`, `.keel`, `.claude` or `.github`, and not already in
   use (a file, a git-ignored folder such as `build/`, or another component).
5. You run the stack's scaffold skill with the folder (`/keel-postgres:scaffold db`), which runs
   `keel add-component <folder> --plugin <plugin> --assets <the plugin's assets/component>`, the component's gate,
   and commits the component.
6. Claude asks about the wiring. `keel wiring candidates <folder>` lists the components this one can be wired to (a
   database to a server that has no database yet, or the reverse); you choose **Just the component** or
   **Wire to `<partner>`**. Wiring is one-to-one: a server has at most one database, a database at most one server.
   Wiring a database to a server runs `keel-spring-boot:wire-postgres` on the server, test-first (an integration
   test against a Postgres container, the JDBC and Flyway dependencies, `application.yml` with the app and owner
   roles and the timeouts), and commits it as its own commit.

## Ports

Each component records its host ports in `.keel/project.json` under `ports`. The first Spring Boot component gets
`http` 8080 and the first Postgres `postgres` 5432; each further one takes the next port no component has recorded
(8081, 5433, …). Edit a recorded port to move a component; later allocations skip it.

## What gets written

Spring Boot, in `<folder>` (default `server`):

| Path | Owner after creation |
|------|----------------------|
| `<folder>/` build skeleton (Gradle, Checkstyle, JaCoCo, `ArchitectureBoundaryTest`, envelope, `/v1/ping`, OpenTelemetry over OTLP, Dockerfile) | Project |
| `<folder>/CLAUDE.md` | Keel block `server` + project-owned "Project notes" |
| `.claude/rules/<folder>/server.md` | Keel block `server-rules`: loads on `<folder>/**` and lists the stack skills to load before editing |

Postgres, in `<folder>` (default `db`):

| Path | Owner after creation |
|------|----------------------|
| `<folder>/docker-compose.yml` (Postgres 18 pinned, a Flyway sidecar that applies `migrations/`), `initdb/01-roles.sql` (owner and app roles), empty `migrations/`, `README.md` | Project |
| `<folder>/CLAUDE.md` | Keel block `postgres` + project-owned "Schema overview" and "Project notes" |
| `.claude/rules/<folder>/postgres.md` | Keel block `postgres-rules`: loads on `<folder>/**` and lists the `keel-postgres` skills to load |

Both stacks also add:

| Path | Owner after creation |
|------|----------------------|
| `dev.sh` component entry, CI job in `.github/workflows/keel.yml`, row in `product.md`'s component table | Added once; never overwritten by upgrades |
| `.keel/project.json` → `components`, `stacks` (facts used for wiring), `ports`, `wiring` | Keel |
| `.claude/settings.json` → `enabledPlugins` | Project |

`keel add-component` refuses to write if the folder already exists.

## Existing projects

A project made before components could be renamed keeps `server/`, and nothing asks it anything. When it adds a
component, Keel first records the existing components' stack facts and ports (no file changes), so the wiring
question and port allocation see the server.

## Customising

- Edit anything outside `keel:begin` / `keel:end` markers freely — upgrades never touch it.
- Content inside markers is refreshed by `/keel-core:upgrade` (via each stack's `refresh` skill, e.g.
  `/keel-spring-boot:refresh`, `/keel-postgres:refresh`). To diverge on purpose, delete the whole block; upgrades then
  report it as missing instead of re-adding it.
