# Slice 3, part 1: component foundation and keel-postgres — Design

- **Date:** 2026-12-05
- **Status:** Built
- **Builds on:** Keel 0.1.1 (`main`) and the unreleased 0.1.2 hook fixes, `docs/design/2026-11-02-keel-framework-design.md` (Slice 3 row)
- **Source material:** the author's Templates repo (`db/CLAUDE.md`, `dev.sh`), reshaped the way the server's was

## Why

The roadmap's next stop is the reference-app proof, which needs iOS (Slice 2) as well as the data and infrastructure
stacks. Building the infrastructure plugins first gets the Spring Boot server working against real Postgres, Kafka,
Keycloak and OpenTelemetry sooner, while iOS waits. Slice 3 is four plugins; this design covers the foundation they
share and the first of them, `keel-postgres`, which proves the foundation on something real. Kafka, Keycloak and
OpenTelemetry follow as shorter designs that reuse it.

## Goals

1. **Folder names are the user's.** Every component, the server included, is added under a folder name the user
   chooses, with a default (`server`, `db`, `queue`, `iam`, `obs`). All guidance follows the chosen name.
2. **Wiring is the user's choice.** When a component is added and the project has something it can be wired to,
   Keel asks whether they want just the component or the server wired up too, and does what they pick. Order does
   not matter: whichever arrives second triggers the question.
3. **`keel-postgres`** adds a local Postgres with Flyway migrations as the schema's single source of truth, and the
   Spring Boot server can be wired to it, proven by a test that runs the migrations on a real Postgres.
4. **Several components of one stack.** A project can have more than one database or more than one service (for
   example `orders-db/` and `billing-db/`, `api/` and `worker/`). The reference app has one of each today, but may
   not tomorrow, so nothing in the foundation assumes one per stack.
5. **Nothing changes for existing projects** beyond what `keel upgrade` refreshes: a project with `server/` keeps
   working.

## Non-goals

- Kafka, Keycloak and OpenTelemetry plugins (Slice 3 parts 2 to 4, their own designs).
- Several servers sharing one database: each database is wired to at most one server (§3).
- Renaming a component's folder after it is added.
- Production database setup (managed Postgres, backups, credentials from a secret manager).

## Anti-goals

| Failure | Guardrail |
|---------|-----------|
| Guidance silently missing because the folder was renamed | An eval runs the stack's trigger cases against a project whose server folder is not `server/` |
| Keel rewriting a project-owned file the user changed | Wiring is done by Claude through a skill, as a reviewed change; no CLI patches `build.gradle` or `application.yml` |
| Wiring the user didn't ask for | Wiring only after the user picks it; "just the component" never touches the server |
| Two sources of truth for the schema | The server's Flyway reads `<db folder>/migrations`; no DDL is copied into the server |

## Decisions — yours

| Decision | Choice |
|----------|--------|
| Build order | Infrastructure plugins before iOS; one plugin at a time, Postgres first |
| Folder names | Chosen by the user when the component is added, with defaults; applies to every component, the server included |
| Wiring | A question when the component is added (or when the second of a wireable pair arrives): **Just the component** or **Component and server wiring**; Keel follows the answer |
| Several per stack | Supported: a project may have several databases and several services |
| What wiring means for Postgres | Database settings, the server's Flyway reading the db folder's migrations, and tests on a real Postgres container from the same image tag |
| Linking a custom folder to its stack | **Approach A** (below): the project's rules file carries the folder path and names the stack skills to load |
| Postgres practices | Identity: `bigint` identity by default, UUIDv7 when the id is exposed; JSONB, never JSON, for dynamic attributes; partition large tables; specialised indexes where a query needs them; writes load and save the whole aggregate root, reads that change nothing use projections of only the needed columns, paged by keyset, not large `OFFSET`; `statement_timeout` and `lock_timeout` always set. Accepted from my suggestions: indexed foreign keys, correct types, constraints in the database, no `enum` types, non-blocking migrations, short transactions with an idle-in-transaction timeout, least-privilege roles, no N+1, query visibility, upserts. Detail in §4. Row-level security and vacuum tuning are later |

## Decisions — my calls (check these)

| Decision | Choice | Why |
|----------|--------|-----|
| Database per service | A server is wired to at most one database, and a database to at most one server | Each service owning its data is the usual rule for several services; sharing a schema couples their releases. Lifting it later only relaxes a check |
| Local ports are allocated | `add-component` gives each component the stack's default port, or the next free one, and records it | Two databases (or a server and Keycloak, both 8081 in the Templates) would otherwise collide on `dev.sh up` |
| Wiring is done by Claude, not the CLI | A server stack's `wire-<kind>` skill, test-first, reviewed like any change | `build.gradle` and `application.yml` are project-owned after creation; a CLI patch would fight user edits |
| The answer to the wiring question is recorded | `project.json` `wiring`; "just the component" is not asked again; the user can ask for wiring later | No nagging, and `keel state` can show what is wired |
| Migrations reach the server through its build | Gradle copies the db folder's migrations onto the classpath | Tests, `bootRun` and the packaged image run the same scripts with no second copy |
| Infrastructure stacks ship a reviewer, not an implementer | `keel-postgres:reviewer`; db tasks go to the server implementer when wired | Schema changes are driven by server tests; a reviewer still checks migration rules |
| One `stack` verdict for many stacks | Approve only when every touched component's reviewer approves | Keeps the gate and evidence format unchanged |
| Where each Postgres practice lives | Schema rules in `keel-postgres`; query rules in `keel-spring-boot:persistence`; timeouts in `stack.json` and applied by the wiring | The schema is written in the db folder, but queries are written in the server; each rule goes where the code it governs is edited |
| Timeout defaults | App connections: `statement_timeout` 5s, `lock_timeout` 2s, `idle_in_transaction_session_timeout` 10s. Migrations: `lock_timeout` 5s and no statement timeout | Fails a runaway OLTP query fast; an abandoned transaction cannot hold locks; a migration waiting on a lock gives up instead of queueing every request behind it, but a long backfill may run. All in `stack.json`, overridable per environment; a known long job raises its own with `SET LOCAL` |
| When to partition | Decided when the table is created: partition when it is expected to pass tens of millions of rows or drops old data by time (retention); range on time by default | Converting a populated table later is a costly migration; dropping a partition is the cheapest retention |
| Postgres 18 | The pinned image is 18.x | `uuidv7()` is built in from 18, so no extension or app-side generator |
| Spike before the skill changes | Check how path-scoped plugin skills and project rules load today | The approach rests on that behaviour; it is cheap to check and expensive to get wrong |

## Approaches considered (linking a folder to its stack)

Plugin skills declare their paths in the plugin (`paths: ["server/**"]`), fixed for every project. A project's
`.claude/rules/` files are written per project and can carry any folder name.

| Approach | How | Trade-off |
|----------|-----|-----------|
| **A. Rules file links (chosen)** | `add-component` writes the stack's rules file with `paths: ["<folder>/**"]`; it holds the digest and names the skills to load. The digest hook looks the folder up in `.keel/project.json`. Agents keep preloading skills | In the main session skills load because a rule says so, not automatically; evals cannot see the rules files (spike finding (c), §7), so they rely on the session-start Components lines |
| B. Copy skills into each project | `.claude/skills/` copies with rendered paths | Auto-loading kept, but guidance is duplicated per project, `keel upgrade` must keep copies current, and Claude sees each skill twice |
| C. Fixed names plus an alias list | Plugins list `server`, `api`, `backend`, … | Does not give the user the choice; dropped |

The user picked A: guidance stays in one place, upgrades stay simple, and it extends a mechanism Keel already has.

## Design

### 1. Components and their folders

- `.keel/project.json` `components` already maps folder → plugin id. It becomes the single record of which folder
  belongs to which stack: `{"server": "keel-spring-boot@keel", "db": "keel-postgres@keel"}`.
- `stack.json` (each stack's `assets/component/stack.json`) keeps `component` as the **default folder name** and gains
  `kind` (`spring-boot`, `postgres`, …) so Keel can find wiring partners regardless of folder name. Several
  folders may share a plugin.
- `keel add-component <folder> --plugin <id> --assets <dir>` accepts any valid folder name. Valid: one path segment,
  lowercase letters, digits and `-`, not already present, and not a reserved name (`docs`, `scripts`, `.keel`,
  `.claude`, `.github`). The `add-component` skill offers the stack's default name; when that folder exists, it
  suggests `<default>-2` style alternatives and the user can type their own.
- **Ports.** A stack's `stack.json` names the ports it listens on locally (Postgres 5432; the server 8080; later
  Keycloak, Kafka, OpenTelemetry). `add-component` takes the default, or the next number up that no other component
  uses, records it in `project.json` (`"ports": {"orders-db": {"postgres": 5433}}`), and renders it into the
  component's compose file and README. Wiring reads it from there.
- Every asset that names the folder renders `{{component}}`: the component `CLAUDE.md`, the rules file (path and
  text), the `dev.sh` entry, the CI job (job id and `working-directory`), the `product.md` row, and the compose
  project name (so two databases' containers and volumes do not clash).
- Everything in keel-core that assumes `server/` or `app/` reads the components map instead: `keel-specs coverage`'s
  default source folders (`DEFAULT_SOURCE_DIRS`), the routing line that sends tasks to the stack implementer, and the
  `add-component` skill's table.

### 2. How a renamed folder gets its guidance (approach A)

- The stack's rules file (`.claude/rules/<folder>/<stack>.md`, `paths: ["<folder>/**"]`) keeps today's digest and adds
  a short "load before editing" list mapping kinds of work to skills, for example "schema, repositories, queries:
  `keel-spring-boot:persistence`".
- Stack skills' descriptions name the stack, not the folder ("…in the Spring Boot component"). Their `paths:` stay the
  default folder (spike: a path-scoped plugin skill can be invoked by name anywhere).
- The digest hook matches every `Edit`/`Write` and decides in the script: the file is inside a folder whose plugin is
  this stack (from the components map). Once per session, as today.
- Stack agents (implementer, reviewer) already preload their skills; their descriptions say "a plan task that touches
  the Spring Boot component", and routing names the folder from the components map.

### 3. The wiring question

- `stack.json` of a server stack lists what it can wire: `"wires": {"postgres": "keel-spring-boot:wire-postgres"}`.
  An infrastructure stack's `stack.json` publishes the facts the wiring needs (§4).
- After `keel add-component`, the `add-component` skill looks for candidates: for a new database, the servers whose
  `wires` names its kind and that have no database yet; for a new server, the unwired components of a kind it
  `wires`. With candidates, it asks with `AskUserQuestion`: **Just the component**, or wire to a named partner (one
  option per candidate, for example **Wire to api**). With more candidates than the question can list, the user
  types the folder. The answer is recorded in `project.json` (`"wiring": {"orders-db": "api"}`, or
  `{"orders-db": null}` for just the component), so the question is not asked again and `keel state` can show it.
- Wiring a partner runs the server stack's wiring skill next, on the same branch. Scaffold and wiring are two
  commits: the scaffold skill commits the component first, then the wiring is committed on its own
  (`feat: wire <db> to <server>`).
  **Just the component** stops after the component; the user can ask for wiring later, which runs the same skill.
- Wiring is an ordinary change: during feature 0 it lands on feature 0's branch (as components do today); later it
  belongs to the lane of the change that needs it, with that lane's tests and reviews.

### 4. keel-postgres

Assets (`plugins/keel-postgres/assets/component/`), default folder `db`:

| File | Content |
|------|---------|
| `skeleton/docker-compose.yml` | Postgres (exact pinned tag) and a Flyway sidecar that applies `migrations/` on start; port, database, user and local-only password from `stack.json` |
| `skeleton/migrations/` | Empty (`.gitkeep`); the single source of truth for the schema |
| `skeleton/README.md` | Running it locally: `../dev.sh up`, or `docker compose up -d` here |
| `CLAUDE.md` | From Templates `db/CLAUDE.md`, shortened: what lives here, guardrails (Keel block); the schema overview table sits below the block, project-owned; detail moves to skills |
| `rules/postgres.md` | `paths: ["{{component}}/**"]`, digest and skills to load |
| `dev-entry.sh`, `ci-job.yml`, `product-row.md` | Same shape as the server's; the CI job validates migrations against a throwaway Postgres (`flyway validate`/`migrate` on a service container) |
| `stack.json` | `{"component": "db", "kind": "postgres", "source_dir": "db", "image": "postgres:<tag>", "port": 5432, "database": "{{app_name}}", "user": "{{app_name}}", "migrations": "migrations"}` |

Skills: `migrations` (Flyway conventions, expand → migrate → contract, constraints with the column, immutability,
`lock_timeout` on DDL), `schema-and-data` (references identity by `sub`, minimal cleartext metadata, retention per
table, no speculative columns, the practices below), `scaffold` (user-run, as the server's). The server-side
persistence patterns stay in `keel-spring-boot:persistence`; the Postgres skills say so.

Practices (the reviewer checks each one; the Templates' "no speculative indexes" still holds: an index is added for a
query that needs it):

| Practice | Rule | Taught in |
|----------|------|-----------|
| Identity | Primary keys are `bigint GENERATED ALWAYS AS IDENTITY`. When the id leaves the service (API paths and bodies, events, another service, logs read by people), it is `uuid DEFAULT uuidv7()` instead: it does not reveal row counts or invite enumeration, and it is time-ordered so inserts stay at the end of the index. Never `serial` or random UUIDv4 keys | `schema-and-data` |
| Dynamic attributes | Unstructured or per-row-varying attributes go in a `jsonb` column, never `json`; a nested property that is queried gets a GIN index (`jsonb_path_ops` for containment) or an expression index. Attributes every row has and that are queried are columns, not JSON | `schema-and-data` |
| Large tables | Partitioned when created (see my calls); declarative `PARTITION BY RANGE` on time by default; the partition key is part of the primary key; retention drops partitions rather than deleting rows; a default partition catches rows outside the created ranges | `schema-and-data` |
| Specialised indexes | Chosen for the query: partial (`WHERE`) for a hot subset, expression for a computed lookup, covering (`INCLUDE`) for index-only reads, GIN for `jsonb` and arrays, BRIN for very large append-only time columns, GiST for ranges and exclusion constraints. Created `CONCURRENTLY` on a populated table, in a migration of its own (Flyway runs it outside a transaction) | `schema-and-data`, `migrations` |
| Writes and reads | A use case that changes state loads the whole aggregate root, changes it through the root and saves it with its version check; it never updates a partial row around the root. A read that changes nothing (lists, search, reports, collection GETs) uses a projection: only the columns it shows, no `SELECT *`, never an aggregate; paginate by keyset (`WHERE (created_at, id) < (:last_created_at, :last_id) ORDER BY created_at DESC, id DESC LIMIT :n`), with an index matching the sort; `OFFSET` only for small, bounded pages | `keel-spring-boot:persistence` (with Spring Data, `Window`/`ScrollPosition.keyset()`, not `Pageable` offsets) |
| Timeouts | `statement_timeout`, `lock_timeout` and `idle_in_transaction_session_timeout` are set on every application connection and `lock_timeout` on every migration, from `stack.json` (see my calls) | `migrations`; applied by `wire-postgres` |
| Foreign keys | Every foreign key column is indexed (Postgres does not do it), unless it leads an existing index | `schema-and-data` |
| Types | `timestamptz`, never `timestamp`; `text` with a `CHECK` on length, not `varchar(n)`; money as `numeric(p,s)` or `bigint` minor units with the currency beside it, never `float`/`real`/`money`; `boolean`, not flags in integers | `schema-and-data` |
| Constraints | Columns are `NOT NULL` unless absence means something; invariants the database can hold are held there (`CHECK`, `UNIQUE`, foreign keys, exclusion), because a check in code alone can be raced | `schema-and-data` |
| No `enum` types | A closed set is `text` with a `CHECK (status IN (…))`, or a lookup table when it carries data or changes often; Postgres enum values cannot be removed or reordered | `schema-and-data` |
| Non-blocking migrations | Constraints and foreign keys added `NOT VALID`, then `VALIDATE CONSTRAINT` in a later migration; `NOT NULL` on a populated column via a validated `CHECK (col IS NOT NULL)` first; backfills in batches, not one `UPDATE`; no change that rewrites a large table (type changes, volatile defaults) in one step: expand → migrate → contract instead | `migrations` |
| Short transactions | A transaction holds no network call (HTTP, messaging, another service): the outbox carries side effects; one use case, one transaction | `keel-spring-boot:persistence` |
| Least privilege | Two roles: the migration role owns the schema; the application role has `SELECT/INSERT/UPDATE/DELETE` on its tables and no DDL. Local `docker-compose` creates both; wiring connects the app as the application role and Flyway as the owner | `schema-and-data`; created by the skeleton, used by `wire-postgres` |
| No N+1 | Related rows are fetched in one query (join or `WHERE id = ANY(:ids)`) or in batches, not one query per row; writes of many rows are batched | `keel-spring-boot:persistence` |
| Query visibility | `pg_stat_statements` is loaded and slow statements are logged (`log_min_duration_statement`) in the local Postgres; an index or rewrite cites the measured query (`EXPLAIN (ANALYZE, BUFFERS)`) | skeleton config; `schema-and-data` |
| Upserts | Insert-or-update is `INSERT … ON CONFLICT … DO UPDATE/NOTHING` on a unique key, never read-then-insert | `keel-spring-boot:persistence` |

`stack.json` gains `"timeouts": {"statement": "5s", "lock": "2s", "idle_in_transaction": "10s", "migration_lock":
"5s"}` and `"roles": {"owner": "{{app_name}}_owner", "app": "{{app_name}}_app"}`; the Flyway sidecar runs
`SET lock_timeout` as its init SQL. `keel-spring-boot:persistence` gains the write/read split, short transactions,
no N+1 and upserts; `domain-model` points to it for loading and saving aggregates.

The write/read split is the usual DDD reading (Vernon's use-case optimal queries; CQRS in its light form: one
database, the same tables, no separate read store, no eventual consistency). Aggregates are consistency boundaries
for change, not shapes for display. Three guardrails keep it from eroding the model, and the stack reviewer checks
them:

1. **Projections are not domain objects.** They are records with no behaviour, outside `domain/`, returned by the
   query side to the inbound adapter.
2. **No domain rule in a query.** When a read needs a decision the domain makes ("can this order be cancelled"), the
   aggregate stores the outcome as a column, or the read loads the aggregate; a `CASE` in SQL never re-implements it.
3. **Reads have their own port.** `OrderRepositoryPort` loads and saves aggregates only; a read goes through an
   output port such as `OrderQueryPort`, implemented by `PostgresOrderQueryAdapter`, returning projections, and is
   called by a query use case. A command never uses a query port, and a query never uses the repository.

`architecture` gains the query port, its naming and its place in the layout; `persistence` the read rules;
`domain-model` guardrail 2.

Spring Boot wiring (`keel-spring-boot:wire-postgres`), done test-first:

1. A failing test: on a Testcontainers Postgres from `stack.json`'s image tag, Flyway has run (`flyway_schema_history`
   exists) and a first migration's table exists in `public`.
2. Dependencies (`spring-boot-starter-jdbc`, Flyway with the Boot 4 module, Postgres driver, Testcontainers Postgres).
3. `application.yml`: datasource from `stack.json` facts with environment overrides (`SPRING_DATASOURCE_*`), with
   the application role and the timeouts as connection options (`-c statement_timeout=… -c lock_timeout=… -c
   idle_in_transaction_session_timeout=…`), Flyway connecting as the owner role, and Flyway's init SQL setting the
   migration lock timeout; the failing test from step 1 also asserts `SHOW statement_timeout` on an app
   connection and that the app role cannot `CREATE TABLE`. The
   server's build copies `../<db folder>/migrations` onto the classpath (`db/migration`) in `processResources`, so
   `bootRun`, tests and the packaged jar (the Dockerfile copies the built jar) all run the same migrations without a
   second copy in the repository. After wiring, the server needs Postgres to start locally (`../dev.sh up`).
4. `IntegrationTestBase` starts the Postgres container once per test run.
5. `./gradlew check` passes; the server `CLAUDE.md` notes that tests now need Docker.

### 5. Agents and the stack review

- `keel-postgres` ships a small `reviewer` agent that preloads its two skills, and no implementer. A plan task that
  touches the db folder goes to the server stack's implementer when the server is wired (schema changes are driven
  by the server's failing tests); otherwise to the default implementer, with the `keel-postgres` skills named in
  the brief.
- `/keel-core:definition-of-done` dispatches the stack reviewer of every component the change touches (found through
  the components map). The gate still records one `stack` verdict: it is `approve` only when every dispatched stack
  reviewer approves.

### 6. Existing projects

`keel upgrade` refreshes the server's rules file and `CLAUDE.md` blocks with the new skill-loading lines; the folder
stays `server/` and the components map already records it. No question is asked of existing projects until they add
a wireable component. `keel add-component` records the missing `stacks` and `ports` facts of every existing component
first (facts only, no file rendered), so a project that has not run `keel upgrade` still gets the wiring question and
a free port.

### 7. Spike first

The spike ran on 2026-12-05 and is recorded in
[docs/history/2026-12-05-slice-3-spike.md](../history/2026-12-05-slice-3-spike.md). It checked: (a) a plugin skill
whose `paths:` do not match can be invoked by name with the `Skill` tool (yes, so stack skills keep `paths:`, §2); (b)
a project rules file with `paths:` loads when a file in that folder is read or edited, in the main session and in a
subagent (yes).

It also found (c): a project under `/private/tmp`, where `claude plugin eval` builds its projects, loads no project
`CLAUDE.md` or rules at all. Evals therefore cannot see approach A's rules files. The session-start state, which
plugins deliver, adds the components (which folder is which stack), so evals and real sessions both see them.

## Testing

- Unit: folder-name validation (valid, reserved, clash); every asset renders the chosen name (no literal `server` or
  `db` left); port allocation (default, next free, recorded); `keel-specs coverage` reads source folders from the
  components map; the wiring record and its one-to-one rule; the candidates offered for a new database and a new
  server.
- Scaffold end to end: a project with two services (`api/`, `worker/`) and two databases (`orders-db/`,
  `billing-db/`), each pair wired, starts both databases side by side on `dev.sh up`; each server's `./gradlew
  check` passes against its own real Postgres (Docker required, skipped with a clear message when Docker is absent, as the
  skeleton test does for Java).
- Hooks: the digest fires for an edit in `api/` and not in `docs/`.
- Evals: the Spring Boot trigger and implementer cases rerun on a fixture whose server folder is `api/`; new cases for
  the wiring question (asked when the second of a pair arrives; "just the component" leaves the server untouched)
  and for a Postgres migration edit loading `keel-postgres:migrations`; a schema case ("add a table for orders with
  customer-defined attributes, exposed in the API") checks the migration uses `uuid DEFAULT uuidv7()` and `jsonb`,
  and no `serial`, `json` or random UUID; a read case ("list a customer's orders, newest first") checks keyset
  pagination and a projection, not an aggregate; the read goes through a query port, not the repository, and its projection lives outside `domain/`;
  a change case ("cancel an order") checks the root is loaded whole
  and saved with its version; a migration case ("make `customer_ref` required on a populated table") checks the
  `NOT VALID` → `VALIDATE` path.
- Unit: the rendered Flyway sidecar and `stack.json` carry the timeouts and roles; the compose file creates both roles
  and loads `pg_stat_statements`; the Postgres image tag is 18.x.

## Builder's discretion

- Exact Postgres and Flyway image tags (latest stable at build time, pinned exactly).
- Skill boundaries within `keel-postgres` within the 150-line `SKILL.md` budget.
- Wording of the question and of the rules files' skill lists.
- Whether the CI job uses a service container or Docker Compose.
- How future partitions are created (a scheduled job in the server, following `jobs-and-operations`, is preferred
  over an extension that needs a non-standard image).
