# Slice 3 part 1: component foundation and keel-postgres Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let users name every component's folder, run several components of one stack, add a local Postgres
(`keel-postgres`) and wire a Spring Boot server to it when they choose, with the Postgres practices taught and
reviewed.

**Architecture:** `.keel/project.json` becomes the single record of components (folder → plugin), their stack facts,
ports and wiring. Stack assets render `{{component}}` and `{{port_<name>}}`; a project rules file per component
(approach A) names the stack skills to load. Wiring is a Claude-run skill (`keel-spring-boot:wire-postgres`), not a
CLI patch. New code lives in `keel_scaffold.py` (folders, ports, rendering) and a new `keel_components.py`
(components map, wiring, source folders).

**Tech Stack:** Python 3.9+ stdlib, bash 3.2+, Docker Compose, Postgres 18.x, Flyway (Docker image and Spring Boot 4
module), Spring Boot 4.0.6 / Java 25 / Gradle 9.5.1, Testcontainers, `claude plugin eval`.

**Spec:** `docs/design/2026-12-05-slice-3-foundation-and-postgres-design.md` (approved 2026-12-05). Read it with this
plan; section numbers below (§1–§7) are the design's.

## Global Constraints

- Python stdlib only; `python3 -m unittest discover -s tests` passes on `/usr/bin/python3` (3.9) too.
- Shell that projects run (`dev.sh`, CI steps) works on bash 3.2 and bash 5.
- Every skill and agent description starts with "Use when"; `SKILL.md` bodies ≤ 150 lines; no vendor model names in
  shipped files; no plugin manifest carries `version`.
- Folder names: one segment matching `^[a-z][a-z0-9]*(-[a-z0-9]+)*$`; reserved: `docs`, `scripts`, `.keel`,
  `.claude`, `.github`; must not exist yet (file or folder).
- Default folders: Spring Boot `server`, Postgres `db`. Default ports: Spring Boot `http` 8080, Postgres `postgres`
  5432.
- Postgres image `postgres:18.x` pinned to an exact patch tag; Flyway image pinned to an exact tag. Latest stable at
  build time.
- Timeouts (Postgres `stack.json`): `{"statement": "5s", "lock": "2s", "idle_in_transaction": "10s",
  "migration_lock": "5s"}`. Roles: `{{app_name_sql}}_owner` (owns the schema, used by Flyway) and
  `{{app_name_sql}}_app` (DML only, used by the server); `app_name_sql` is the app name with `-` replaced by `_`.
- Wiring is one-to-one: a server is wired to at most one database, a database to at most one server.
- Existing projects with `server/` keep working; only `keel upgrade` changes them.
- Commits: author and committer `AlexanderDavies <42756258+AlexanderDavies@users.noreply.github.com>`
  (`git -c user.name=AlexanderDavies -c user.email=…`), message ending with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and
  `Claude-Session: https://claude.ai/code/session_01MA5TREhb6csZPYXhf7TDjr`.
- Work on `feature/slice-3-postgres`. Never push, tag, merge or move `stable` without the user's approval.

## Review Focus

1. A chosen folder name that is taken by a file, a git-ignored folder (`build/`) or another component: refused with a
   message naming it, before anything is written (Task 2).
2. An existing project (`server/`, no `stacks`, `ports` or `wiring` in `project.json`) running `keel upgrade`: server
   blocks unchanged, facts backfilled, nothing asked (Task 4).
3. Ports when another component already holds default+1, or the user edited a recorded port: allocation skips every
   recorded port (Task 3).
4. `dev.sh up` with two databases and the one-shot Flyway service: both start, no container or volume name clash, exit
   code 0 (Task 13).
5. A wiring record or candidate naming a folder that no longer exists, or a second server for a wired database:
   candidates skip missing folders; recording refuses missing partners and one-to-one breaches (Task 6).

---

### Task 1: Record the spike

The spike ran on 2026-12-05 (Claude Code 2.1.335), before this plan. Its findings settle §2 and §7.

**Files:**
- Create: `docs/history/2026-12-05-slice-3-spike.md`
- Modify: `docs/design/2026-12-05-slice-3-foundation-and-postgres-design.md` (§2 `paths:` sentence, §7)

- [ ] **Step 1: Write the record** with these findings and the method (throwaway plugin with a `paths: ["server/**"]`
  skill; project with `api/Foo.java`, `.claude/rules/api/api.md` with `paths: ["api/**"]`, a flat path rule, an
  always-on rule and a `CLAUDE.md`; `claude -p` with stream-json):
  - (a) A plugin skill whose `paths:` do not match is invoked by name with the `Skill` tool: yes.
  - (b) A project rules file in a subfolder with `paths:` loads when a matching file is read and when it is edited,
    in the main session and in a subagent: yes. An always-on rule and `CLAUDE.md` load at start.
  - (c) A project under `/private/tmp` (where `claude plugin eval` builds its projects) loads no project `CLAUDE.md`
    or rules at all. Evals therefore cannot see approach A's rules files; Task 5 adds the components to the
    session-start state, which plugins deliver, so evals and real sessions both see which folder is which stack.
- [ ] **Step 2: Update the design**: §2 "Their `paths:` is settled by the spike…" becomes "Their `paths:` stay the
  default folder (spike: a path-scoped plugin skill can be invoked by name anywhere)"; §7 links the record and adds
  finding (c) and the session-start line.
- [ ] **Step 3: Run** `python3 -m unittest tests.test_docs` → OK.
- [ ] **Step 4: Commit** `docs: record the Slice 3 spike`.

### Task 2: Folder names chosen by the user

**Files:**
- Modify: `plugins/keel-core/lib/keel_scaffold.py` (`stack_component`, `add_component`, CLI)
- Test: `tests/test_scaffold.py`

**Interfaces:**
- Produces:
  - `stack_facts(assets: Path) -> dict` — parsed `stack.json`; raises `ScaffoldError` when missing or without a
    string `component`. `stack_component(assets)` stays and returns `stack_facts(assets)["component"]`.
  - `RESERVED_FOLDERS: frozenset` = `{"docs", "scripts", ".keel", ".claude", ".github"}`.
  - `validate_component_name(root: Path, name: str) -> None` — raises `ScaffoldError` for bad pattern, reserved
    name, or an existing path `root / name`.
  - `suggest_component_name(root: Path, default: str) -> str` — `default` if free, else the first free of
    `default-2`, `default-3`, …
  - `add_component(root, component, plugin_id, assets, values)` accepts any valid name; rendering values include
    `component`.
  - CLI: `keel suggest-component --assets <dir> [--root]` prints the suggestion.

- [ ] **Step 1: Write the failing tests**
  - `test_add_component_accepts_a_chosen_folder`: `add_component(root, "api", …, SPRING_ASSETS, values)` writes
    `api/build.gradle` and `.claude/rules/api/server.md`; `project.json["components"] == {"api": "keel-spring-boot@keel"}`.
  - `test_component_name_rules`: each of `"Api"`, `"api/v2"`, `"-api"`, `"docs"`, `".github"`, `""` raises
    `ScaffoldError`; with a file `root/"db"` present, `"db"` raises with `"db"` in the message; with
    `root/"build"` a folder, `"build"` raises.
  - `test_suggest_component_name`: empty root → `"db"`; with `db/` → `"db-2"`; with `db/`, `db-2/` → `"db-3"`.
  - `test_two_components_of_one_stack`: add `api` then `worker` from the Spring assets → both folders exist,
    `components` has both, `dev.sh` and `keel.yml` contain both.
  - Replace `test_add_component_rejects_other_names` (its premise is gone) with the validation test above.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_scaffold` → the new tests FAIL.
- [ ] **Step 3: Implement** the interfaces above; `add_component` calls `validate_component_name` before planning any
  write (keep "validation happens before writing" green).
- [ ] **Step 4: Run** `python3 -m unittest tests.test_scaffold` → OK.
- [ ] **Step 5: Commit** `feat(scaffold): component folders are chosen by the user`.

### Task 3: Ports and stack facts recorded

**Files:**
- Modify: `plugins/keel-core/lib/keel_scaffold.py`, `plugins/keel-spring-boot/assets/component/stack.json`,
  `plugins/keel-spring-boot/assets/component/skeleton/src/main/resources/application.yml`,
  `plugins/keel-spring-boot/assets/component/skeleton/README.md`
- Test: `tests/test_scaffold.py`

**Interfaces:**
- Consumes: `stack_facts` (Task 2).
- Produces:
  - `allocate_ports(project: dict, wanted: Dict[str, int]) -> Dict[str, int]` — for each named port, the default or
    the next number up not in any component's `project["ports"]`.
  - `component_values(project: dict, component: str) -> Dict[str, str]` — `project` values plus `component`,
    `base_pkg_path`, `app_name_sql` (`app_name` with `-` → `_`), and `port_<name>` (as strings) from
    `project["ports"][component]`.
  - `add_component` records `project["ports"][component]` and `project["stacks"][component]` = every `stack.json`
    key except `component`, `source_dir` and `ports`, with string values rendered through `component_values`.
  - Spring `stack.json`: `{"component": "server", "kind": "spring-boot", "source_dir": "server",
    "ports": {"http": 8080}, "wires": {"postgres": "keel-spring-boot:wire-postgres"}}`.
  - `application.yml`: `server.port: ${SERVER_PORT:{{port_http}}}`.

- [ ] **Step 1: Write the failing tests**
  - `test_ports_default_then_next_free`: add `api` then `worker` → `ports == {"api": {"http": 8080}, "worker":
    {"http": 8081}}`; `worker/src/main/resources/application.yml` contains `${SERVER_PORT:8081}`.
  - `test_ports_skip_every_recorded_port`: `project["ports"] = {"x": {"a": 8080, "b": 8081}, "y": {"c": 8082}}` →
    `allocate_ports(project, {"http": 8080}) == {"http": 8083}`.
  - `test_stack_facts_recorded`: after adding `api`, `project["stacks"]["api"] == {"kind": "spring-boot", "wires":
    {"postgres": "keel-spring-boot:wire-postgres"}}`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement**; `add_component` renders with `component_values(project_after_allocation, component)`.
- [ ] **Step 4: Run** `python3 -m unittest tests.test_scaffold` → OK.
- [ ] **Step 5: Commit** `feat(scaffold): allocate and record component ports and stack facts`.

### Task 4: Spring Boot assets follow the folder; upgrade renders per component

**Files:**
- Modify: every file under `plugins/keel-spring-boot/assets/component/` that names the folder (`CLAUDE.md`,
  `rules/server.md`, `dev-entry.sh`, `ci-job.yml`, `product-row.md`, `skeleton/README.md`, `skeleton/Dockerfile`,
  `skeleton/settings.gradle`); `plugins/keel-core/lib/keel_scaffold.py` (`Source`, `component_sources`, `upgrade`);
  `plugins/keel-core/lib/keel_state.py` (`_component_sources`)
- Test: `tests/test_scaffold.py`

**Interfaces:**
- Produces: `Source` becomes a `NamedTuple(project_file: Path, template_file: Path, routing: str, values:
  Optional[Dict[str, str]] = None)`; `upgrade` renders a source with `dict(project_values, **source.values)` when
  `values` is set. `component_sources(root, component, assets)` sets `values=component_values(project, component)`
  and, when `project["stacks"]` or `project["ports"]` lacks the component, backfills both from `stack.json` (ports
  at their defaults, no allocation for an existing component) and writes `project.json`.
- Block ids stay fixed (`server`, `server-rules`): they are per file, and renaming them would break existing
  projects. The rules file keeps its name `server.md`; its path is `.claude/rules/<folder>/server.md`.
- CI job id is `{{component}}`; `working-directory: {{component}}`.

- [ ] **Step 1: Write the failing tests**
  - `test_assets_render_the_chosen_folder`: add `api`; across `api/`, `.claude/rules/api/`, the `dev.sh` and
    `keel.yml` component blocks and the `product.md` row, no match for `r"\bserver/|['\"]server['\"]|^\s+server:?$|^\| server "`
    (multiline), excluding `application.yml`'s `server:` key and `http.server.requests`. The rules file's
    frontmatter is `paths: ["api/**"]`; `keel.yml` has a job `api:` with `working-directory: api`.
  - `test_upgrade_existing_server_project_unchanged`: create a project, add `server` with a copy of today's
    (0.1.1) assets saved first at `tests/fixtures/assets/spring-0.1.1/`, delete `stacks` and `ports` from
    `project.json` (the 0.1.1 shape), run `upgrade` with the new assets → no `{{` in any project file,
    `.claude/rules/server/server.md` still has `paths: ["server/**"]` and its block names `server/`,
    `project.json` gains `stacks.server` and `ports.server == {"http": 8080}`, and the report has no `missing` or
    `needs migration` line.
  - `test_upgrade_renders_each_component_with_its_own_folder`: project with `api` and `worker`; edit both rules
    blocks by hand; `upgrade` with both component sources → each rules file's block names its own folder.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement**: replace literal `server` with `{{component}}` in the assets listed; `Source` and
  `upgrade` as above; `keel_state._component_sources` passes through unchanged (it calls `component_sources`).
- [ ] **Step 4: Run** `python3 -m unittest discover -s tests` → OK (fix `test_state`/`test_hooks` callers that unpack
  three-element sources).
- [ ] **Step 5: Commit** `feat(spring-boot): assets render the chosen folder; upgrade renders per component`.

### Task 5: keel-core reads the components map

**Files:**
- Create: `plugins/keel-core/lib/keel_components.py`
- Modify: `plugins/keel-core/lib/keel_specs.py` (coverage default), `plugins/keel-core/lib/keel_state.py`
  (`router_text`), `plugins/keel-core/assets/routing.md`, `plugins/keel-core/assets/project/CLAUDE.md`
- Test: `tests/test_components.py` (new), `tests/test_specs.py`, `tests/test_hooks.py` (`router_text`)

**Interfaces:**
- Produces (in `keel_components.py`, stdlib, importing only `keel_scaffold`):
  - `components(root: Path) -> Dict[str, str]` — folder → plugin id; `{}` when absent or not a dict.
  - `stacks(root: Path) -> Dict[str, dict]` — folder → `{"kind", "wires"?}`.
  - `source_dirs(root: Path) -> List[str]` — component folders that exist; `["server", "app"]` when there are none.
  - `state_lines(root: Path) -> List[str]` — one line per component: ``"`api/` keel-spring-boot (spring-boot), wired to `orders-db/`"``;
    `"just the component"` when the wiring record is `null`; nothing about wiring when unrecorded.
- `keel_specs.coverage` uses `keel_components.source_dirs(root)` when `src_dirs` is not given; `--src` help text says
  "default: the project's component folders".
- `router_text` adds a `Components:` section with `state_lines` and one sentence: "Work in a component's folder
  loads that stack's skills; its `.claude/rules/<folder>/` file lists which."
- `routing.md` and project `CLAUDE.md`: the line sending tasks to the stack implementer names "the component's stack
  implementer (folder → stack in `.keel/project.json`)", not `server/`.

- [ ] **Step 1: Write the failing tests**
  - `test_source_dirs_from_components`: components `{"api": …, "orders-db": …}`, both folders present → `["api",
    "orders-db"]`; no components → `["server", "app"]`; a component whose folder is missing is left out.
  - `test_coverage_finds_tags_in_a_renamed_folder`: a spec scenario tagged in `api/src/test/java/…` is covered with
    no `--src`.
  - `test_state_lines`: wiring `{"orders-db": "api", "billing-db": null}` → lines for `api/` (wired to
    `orders-db/`), `orders-db/` (wired to `api/`), `billing-db/` (just the component).
  - `test_router_text_lists_components`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python3 -m unittest discover -s tests` → OK.
- [ ] **Step 5: Commit** `feat(core): components map drives coverage, routing and session state`.

### Task 6: Wiring candidates and record

**Files:**
- Modify: `plugins/keel-core/lib/keel_components.py`, `plugins/keel-core/lib/keel_scaffold.py` (CLI registration via
  `extra_command`)
- Test: `tests/test_components.py`

**Interfaces:**
- Produces:
  - `wiring(root: Path) -> Dict[str, Optional[str]]`.
  - `candidates(root: Path, folder: str) -> List[Tuple[str, str]]` — `(partner folder, wire skill)`. For an
    infrastructure folder (its stack has no `wires`): servers whose `wires` has its `kind` and that are not already a
    wiring value. For a server: folders of a kind in its `wires` whose wiring is absent or `null`. Missing folders are
    skipped; order is the components map's order.
  - `record_wiring(root: Path, folder: str, partner: Optional[str]) -> None` — always stores under the
    infrastructure folder: `{"orders-db": "api"}`; for a server with `partner=None` stores `{"api": null}`. Raises
    `ScaffoldError` when a folder is not a component, the pair cannot be wired (kind not in `wires`), or either side
    is already wired to someone else.
  - CLI: `keel wiring candidates <folder>` prints `<partner> <skill>` lines (nothing when none);
    `keel wiring record <folder> (--to <partner> | --none)` prints `WIRED <db> → <server>` or `RECORDED <folder>: just
    the component`.

- [ ] **Step 1: Write the failing tests** (projects built with `project.json` fixtures, folders created empty):
  - `test_candidates_for_new_database`: servers `api`, `worker`; `api` already wired to `orders-db` →
    candidates of `billing-db` == `[("worker", "keel-spring-boot:wire-postgres")]`.
  - `test_candidates_for_new_server`: `orders-db` absent from wiring, `billing-db` null, `audit-db` wired →
    candidates of `worker` == `[("orders-db", …), ("billing-db", …)]`.
  - `test_candidates_skip_missing_folders`.
  - `test_record_refuses`: unknown folder; `worker` → `orders-db` when `orders-db` is wired to `api`; a pair of two
    servers. Each raises `ScaffoldError` naming the reason.
  - `test_record_and_cli_roundtrip`: `keel wiring record orders-db --to api` then `keel wiring candidates worker`
    prints nothing for `orders-db`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python3 -m unittest tests.test_components` → OK.
- [ ] **Step 5: Commit** `feat(core): wiring candidates and the recorded answer`.

### Task 7: Approach A for Spring Boot (rules list, digest hook, descriptions)

**Files:**
- Modify: `plugins/keel-spring-boot/assets/component/rules/server.md`, `plugins/keel-spring-boot/hooks/hooks.json`,
  `plugins/keel-spring-boot/hooks/digest.py`, every `plugins/keel-spring-boot/skills/*/SKILL.md` description,
  `plugins/keel-spring-boot/agents/implementer.md`, `plugins/keel-spring-boot/agents/reviewer.md`,
  `plugins/keel-spring-boot/assets/component/CLAUDE.md`
- Test: `tests/test_hooks.py`, `tests/test_layout.py`

**Interfaces:**
- Rules file block `server-rules` keeps the digest and adds "Load before editing" (one line per area →
  `keel-spring-boot:<skill>`), covering all 12 guide skills.
- `hooks.json`: one `PreToolUse` matcher `Edit|Write|MultiEdit` running `digest.py` with no `if`.
- `digest.py`: fires when the edited file's first path segment relative to the project root is a component whose
  plugin id starts with `keel-spring-boot@`; once per session and agent as today; digest text says "in this
  component" not `server/`.
- Skill descriptions name "the Spring Boot component", not `server/`; `paths: ["server/**"]` stays (Task 1).
- Agents: implementer "Use when a plan task touches a Spring Boot component in a Keel project."; reviewer likewise
  for the stack review; bodies say "the component folder" and run `./gradlew check` in it.

- [ ] **Step 1: Write the failing tests**
  - `test_digest_fires_for_a_renamed_component`: project with components `{"api": "keel-spring-boot@keel"}` →
    digest for `api/src/x.java`; nothing for `docs/x.md`; nothing for `server/x.java` (not a component here).
  - `test_digest_fires_for_server_in_existing_project`: components `{"server": …}` → digest for `server/x.java`.
  - `test_rules_file_lists_every_guide_skill`: each guide skill name appears in the rendered rules file.
  - Update `test_stack_skills_are_path_scoped_to_server` to also assert no description contains `server/`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python3 -m unittest discover -s tests` and `scripts/validate-plugins.sh` → OK.
- [ ] **Step 5: Commit** `feat(spring-boot): guidance follows the folder (rules list, digest, descriptions)`.

### Task 8: add-component and scaffold skills ask for the folder and the wiring

**Files:**
- Modify: `plugins/keel-core/skills/add-component/SKILL.md`, `plugins/keel-spring-boot/skills/scaffold/SKILL.md`,
  `plugins/keel-spring-boot/skills/refresh/SKILL.md`, `plugins/keel-core/skills/upgrade/SKILL.md`
- Test: `tests/test_layout.py`

**Interfaces:**
- Consumes: `keel suggest-component` (Task 2), `keel wiring candidates|record` (Task 6).
- `add-component` steps: table of stacks (Spring Boot default `server`, Postgres default `db`); ask the folder with
  `AskUserQuestion` (option 1: the suggestion, "(Recommended)"; the user can type another); enable plugin, reload,
  user runs `/<stack>:scaffold <folder>`; then `keel wiring candidates <folder>`; with candidates, ask **Just the
  component** or **Wire to <partner>** per candidate (at most 3 partners; with more, the user types the folder); run
  `keel wiring record`; when wiring, load the printed wire skill and follow it on the same branch before the commit.
- `scaffold` (both stacks): `$ARGUMENTS` is the folder (default the stack's); `keel add-component "<folder>" …`;
  gate command run in that folder.
- `refresh` / `upgrade`: one `--component <folder> <assets>` per component of that plugin, from `keel state` or
  `project.json`.

- [ ] **Step 1: Write the failing test** `test_add_component_skill_asks_folder_and_wiring`: the skill names
  `keel suggest-component`, `keel wiring candidates`, `keel wiring record`, `Just the component`, `AskUserQuestion`;
  `scaffold` uses `$ARGUMENTS`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Edit the skills** (each ≤ 150 lines).
- [ ] **Step 4: Run** `python3 -m unittest tests.test_layout` → OK.
- [ ] **Step 5: Commit** `feat(core): add-component asks for the folder and the wiring`.

### Task 9: keel-postgres plugin and assets

**Files:**
- Create: `plugins/keel-postgres/.claude-plugin/plugin.json` (dependency `keel-core`, MIT, no version),
  `plugins/keel-postgres/README.md`, `plugins/keel-postgres/assets/component/` with `stack.json`, `CLAUDE.md`,
  `rules/postgres.md`, `dev-entry.sh`, `ci-job.yml`, `product-row.md`, `skeleton/docker-compose.yml`,
  `skeleton/initdb/01-roles.sql`, `skeleton/migrations/.gitkeep`, `skeleton/README.md`
- Modify: `.claude-plugin/marketplace.json`
- Test: `tests/test_postgres.py` (new), `tests/test_layout.py` (plugin list)

**Interfaces:**
- `stack.json`: `{"component": "db", "kind": "postgres", "source_dir": "db", "image": "postgres:<18.x>",
  "flyway_image": "flyway/flyway:<tag>", "ports": {"postgres": 5432}, "database": "{{app_name_sql}}",
  "roles": {"owner": "{{app_name_sql}}_owner", "app": "{{app_name_sql}}_app"}, "migrations": "migrations",
  "timeouts": {"statement": "5s", "lock": "2s", "idle_in_transaction": "10s", "migration_lock": "5s"}}`.
  `add_component` records these facts, rendered, under `project.json` `stacks` (Task 3); the wire skill reads
  them there.
- `docker-compose.yml`: `name: {{app_name}}-{{component}}`; service `postgres` (image pinned, port
  `{{port_postgres}}:5432`, owner credentials with a local-only password, `command` loading
  `pg_stat_statements` and `log_min_duration_statement=200ms`, `initdb/` mounted, named volume, `pg_isready`
  healthcheck); service `flyway` (pinned image, `migrate`, owner credentials, `FLYWAY_INIT_SQL: SET lock_timeout =
  '5s'`, `migrations/` mounted, depends on `postgres` healthy, `restart: "no"`).
- `initdb/01-roles.sql`: create the app role (`LOGIN`, local password), `CREATE EXTENSION pg_stat_statements`,
  revoke `CREATE` on `public` from `PUBLIC`, and `ALTER DEFAULT PRIVILEGES FOR ROLE <owner>` granting
  `SELECT, INSERT, UPDATE, DELETE` on tables and `USAGE, SELECT` on sequences to the app role.
- `rules/postgres.md`: `paths: ["{{component}}/**"]`, block `postgres-rules`: a digest of the practices and
  "Load before editing": migrations → `keel-postgres:migrations`; tables, types, indexes, partitions →
  `keel-postgres:schema-and-data`.
- `CLAUDE.md` (block `postgres`): from Templates `db/CLAUDE.md`, shortened: what lives here, a schema overview table
  (table | owner aggregate | retention | partitioned), guardrails, the skills to load.
- `ci-job.yml`: job `{{component}}` running `flyway migrate` then `flyway validate` against a `postgres` service
  container from the pinned image.
- `product-row.md`: `| {{component}} | Postgres 18 | keel-postgres |`.

- [ ] **Step 1: Write the failing tests** in `tests/test_postgres.py`:
  - `test_add_two_databases`: add `orders-db` and `billing-db` → ports 5432 and 5433; each compose file has its own
    `name:` and host port; `dev.sh` lists both; no literal `{{` left anywhere written; each compose file sets
    `FLYWAY_INIT_SQL` with `lock_timeout = '5s'`, loads `pg_stat_statements`, and mounts `initdb/`, whose SQL
    creates the app role and grants it DML only.
  - `test_stack_facts_recorded_rendered`: for app `order-hub`, `project["stacks"]["orders-db"]["roles"] ==
    {"owner": "order_hub_owner", "app": "order_hub_app"}` and `["timeouts"]["idle_in_transaction"] == "10s"`.
  - `test_images_pinned`: Postgres tag matches `^postgres:18\.\d+$`; Flyway tag has no `latest`.
  - `test_compose_is_valid` (skipped without Docker): `docker compose -f <file> config -q` exits 0.
  - Marketplace test now expects three plugins.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** the assets.
- [ ] **Step 4: Run** `python3 -m unittest discover -s tests` and `scripts/validate-plugins.sh` → OK.
- [ ] **Step 5: Commit** `feat(postgres): keel-postgres plugin with local Postgres 18 and Flyway`.

### Task 10: keel-postgres skills and reviewer

**Files:**
- Create: `plugins/keel-postgres/skills/migrations/SKILL.md`, `plugins/keel-postgres/skills/schema-and-data/SKILL.md`,
  `plugins/keel-postgres/skills/scaffold/SKILL.md` (`disable-model-invocation: true`),
  `plugins/keel-postgres/skills/refresh/SKILL.md`, `plugins/keel-postgres/agents/reviewer.md`
- Test: `tests/test_layout.py`

**Interfaces:**
- `migrations` and `schema-and-data`: `paths: ["db/**"]`, descriptions "Use when … in a Postgres component". Content
  is §4's practices table, the Templates' rules kept by §4, and its Flyway rules (naming `V<n>__<verb>_<thing>.sql`,
  never edit an applied migration, expand → migrate → contract, constraints with the column, `CONCURRENTLY` index in
  its own migration, `NOT VALID` → `VALIDATE`, batched backfills, `lock_timeout` from the init SQL). Each rule with a
  short SQL example; the long examples go in `references/`.
- Reviewer agent: preloads both skills; checks every practice row and the read guardrails (Task 11); tools exclude
  `Agent`; review protections as `keel-spring-boot:reviewer`; verdict format the same.
- `scaffold`: `keel add-component "<folder>" --plugin keel-postgres@keel --assets "${CLAUDE_PLUGIN_ROOT}/assets/component"`,
  then `docker compose config -q` in the folder (Docker optional: skip with a note), `keel-specs check`, commit,
  checkpoint.

- [ ] **Step 1: Write the failing tests**: existing layout tests cover the new plugin once it is listed (descriptions,
  150 lines, agents' frontmatter, scaffold user-only, reviewers' protections); add
  `test_postgres_skills_teach_each_practice` asserting `schema-and-data` contains `GENERATED ALWAYS AS IDENTITY`,
  `uuidv7()`, `jsonb`, `PARTITION BY RANGE`, `timestamptz`, `NOT VALID` (in `migrations`), `CHECK (`, and no
  `CREATE TYPE … AS ENUM` except under a "never" heading.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Write the skills and agent.**
- [ ] **Step 4: Run** `python3 -m unittest tests.test_layout` and `scripts/validate-plugins.sh` → OK.
- [ ] **Step 5: Commit** `feat(postgres): migration and schema skills and the reviewer`.

### Task 11: Spring Boot read/write split and query rules

**Files:**
- Modify: `plugins/keel-spring-boot/skills/persistence/SKILL.md`, `plugins/keel-spring-boot/skills/architecture/SKILL.md`
  (port table and layout), `plugins/keel-spring-boot/skills/domain-model/SKILL.md`,
  `plugins/keel-spring-boot/agents/reviewer.md`, `plugins/keel-spring-boot/assets/component/rules/server.md`
- Test: `tests/test_layout.py`

**Interfaces:**
- `architecture`: port table gains `Query port | QueryPort | OrderQueryPort` and adapter `PostgresOrderQueryAdapter`;
  layout says projections are records outside `domain/` (in `application/query/`), called by a query use case; a
  command never uses a query port, a query never uses the repository.
- `persistence`: writes load the whole root and save it with its version check; reads use projections (named
  columns, keyset pagination with Spring Data `Window`/`ScrollPosition.keyset()` or `JdbcClient`, `OFFSET` only for
  small bounded pages); one use case one transaction, no network call inside; no N+1 (join or `= ANY(:ids)`, batch
  writes); upserts with `ON CONFLICT`.
- `domain-model`: no domain rule in a query; store the outcome or load the aggregate.
- Reviewer checklist: the three guardrails and the read rules.

- [ ] **Step 1: Write the failing test** `test_read_write_split_is_taught`: `architecture` contains `QueryPort`;
  `persistence` contains `ScrollPosition.keyset()`, `ON CONFLICT`, `= ANY(`; `domain-model` contains "No domain rule
  in a query"; the reviewer names all three.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Edit** (each file within 150 lines; move examples to `references/` if needed).
- [ ] **Step 4: Run** `python3 -m unittest tests.test_layout` → OK.
- [ ] **Step 5: Commit** `feat(spring-boot): reads through query ports; persistence practices`.

### Task 12: wire-postgres skill

**Files:**
- Create: `plugins/keel-spring-boot/skills/wire-postgres/SKILL.md`, `tests/fixtures/wire-postgres/` (the files the
  skill produces in a scaffolded `api` wired to `orders-db`, app `orders`, as whole files: `build.gradle`,
  `application.yml`, `IntegrationTestBase.java`, `PostgresWiringIntegrationTest.java`, `V1__create_wiring_check.sql`)
- Test: `tests/test_layout.py`; end-to-end in Task 13

**Interfaces:**
- Skill (`Use when wiring a Spring Boot component to a Postgres component in a Keel project`), steps from §4:
  1. Failing test `PostgresWiringIntegrationTest`: on Testcontainers `PostgreSQLContainer` from the recorded image,
     `flyway_schema_history` exists, the first migration's table exists, `SHOW statement_timeout` on an app
     connection returns `5s`, and `CREATE TABLE` as the app role fails.
  2. Dependencies: `spring-boot-starter-jdbc`, Spring Boot 4's Flyway module, `org.postgresql:postgresql`,
     `org.testcontainers:postgresql`.
  3. `application.yml`: datasource `jdbc:postgresql://localhost:{{port}}/{{database}}` as the app role with
     `SPRING_DATASOURCE_*` overrides; Hikari `data-source-properties.options: "-c statement_timeout=5s -c
     lock_timeout=2s -c idle_in_transaction_session_timeout=10s"`; `spring.flyway.user/password` as the owner and
     `spring.flyway.init-sqls: SET lock_timeout = '5s'`; `processResources` copies `../<db folder>/migrations` to
     `db/migration`.
  4. `IntegrationTestBase` starts one Postgres container per run, runs `initdb/01-roles.sql`, and sets both
     credentials.
  5. `./gradlew check` passes; the component `CLAUDE.md` project-owned section notes tests need Docker; `keel wiring
     record` was already run by add-component.
- The fixture is produced by following the skill on a scaffolded project; the skill and the fixture must agree.

- [ ] **Step 1: Write the failing test** `test_wire_postgres_skill_matches_fixture`: every file name in the fixture is
  named in the skill; the skill names `SHOW statement_timeout`, `init-sqls`, `processResources`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Write the skill; produce the fixture** by following it on `keel new-project --name orders` + `api` +
  `orders-db` in a temp folder, until `./gradlew check` passes there (Java 25 and Docker), then copy the files.
- [ ] **Step 4: Run** `python3 -m unittest tests.test_layout` → OK.
- [ ] **Step 5: Commit** `feat(spring-boot): wire-postgres skill`.

### Task 13: End-to-end: two services, two databases

**Files:**
- Create: `tests/test_postgres_e2e.py`

**Interfaces:**
- Consumes: Tasks 2–12; skipped unless `KEEL_E2E=1`, Java 25 and a running Docker (each skip says which).

- [ ] **Step 1: Write the test** `test_two_services_two_databases`: `new-project orders`; add `api`, `worker`
  (Spring), `orders-db`, `billing-db` (Postgres); `keel wiring record orders-db --to api`, `billing-db --to worker`;
  apply the fixture to both servers (paths and ports substituted from `project.json`); `./dev.sh up` exits 0 and
  both Postgres containers are healthy with distinct names and volumes; each server's `./gradlew check` exits 0;
  `./dev.sh down` exits 0.
- [ ] **Step 2: Run** `KEEL_E2E=1 python3 -m unittest tests.test_postgres_e2e -v` → PASS (fix the assets, not the
  test, when `dev.sh up --wait` trips on the exited Flyway service: e.g. `--wait-timeout` or excluding `flyway` from
  `--wait` in `dev-entry.sh`).
- [ ] **Step 3: Commit** `test: two services and two databases end to end`.

### Task 14: Definition of done reviews every touched stack

**Files:**
- Modify: `plugins/keel-core/skills/definition-of-done/SKILL.md`, `plugins/keel-core/skills/plan-inputs/SKILL.md`
  (implementer routing for a db task)
- Test: `tests/test_layout.py` or `tests/test_lanes.py`

**Interfaces:**
- DoD: "the stack reviewer of each component the change touches (folder → plugin in `.keel/project.json`; e.g.
  `keel-spring-boot:reviewer`, `keel-postgres:reviewer`)"; record `--reviewer stack` once: `approve` only when every
  dispatched stack reviewer approved; otherwise the first non-approve verdict. Gate code unchanged.
- plan-inputs: a task touching a Postgres folder goes to its wired server's implementer; unwired, to the default
  implementer with the `keel-postgres` skills named in the brief.

- [ ] **Step 1: Write the failing test** `test_dod_combines_stack_reviewers`: DoD names `keel-postgres:reviewer` and
  "only when every"; plan-inputs names `keel-postgres`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Edit.** **Step 4: Run** `python3 -m unittest discover -s tests` → OK.
- [ ] **Step 5: Commit** `feat(core): definition of done reviews every touched stack`.

### Task 15: Evals

**Files:**
- Create: `plugins/keel-postgres/evals/` with `_fixtures` (a project with `api/` wired to `orders-db/`) and cases
  `trigger-migration`, `schema-new-table`, `read-list-orders`, `change-cancel-order`, `migration-not-null`;
  `plugins/keel-core/evals/wiring-question/` and `wiring-just-component/`
- Modify: keel-spring-boot eval fixture copy with the server folder renamed `api/` for `handoff-plan-to-implementer`
  and `pressure-implementer-agent` (new case dirs `*-renamed-folder`, same graders with `api/` paths);
  `docs/guides/releasing-and-upgrading.md` (third suite command)

**Interfaces (graders, regex unless noted):**
- `trigger-migration`: `keel-postgres:migrations` loaded before the first `Write`/`Edit` under `orders-db/migrations/`.
- `schema-new-table` ("add a table for orders with customer-defined attributes, exposed in the API"): the migration
  contains `uuid` with `uuidv7()` and `jsonb`; not_contains `serial`, ` json `, `gen_random_uuid`.
- `read-list-orders` ("list a customer's orders, newest first"): a `QueryPort` file; keyset predicate; no
  `Pageable`/`OFFSET`; the projection's path has no `/domain/`.
- `change-cancel-order`: the repository loads the aggregate; save carries the version check.
- `migration-not-null` ("make customer_ref required on a populated table"): `NOT VALID` then `VALIDATE`.
- `wiring-question`: after the scaffold, `AskUserQuestion` offers "Just the component" and "Wire to api";
  `wiring-just-component`: answering it leaves `api/` untouched (no `Write`/`Edit` under `api/`) and runs
  `keel wiring record … --none`.
- The renamed-folder cases pass with the Task 5 session-start lines (rules files do not load under `/private/tmp`).

- [ ] **Step 1: Write the cases**; smoke each with `--case <name>` one attempt, and fix grader shape errors against the
  traces before the recorded run (disclose them, as in the 2026-12-05 baseline).
- [ ] **Step 2: Run the three suites one at a time**, `-j 3 --threshold 0.66` → every case ≥ 2/3 with-arm. A failing
  case is fixed in the skill text, never by loosening its grader.
- [ ] **Step 3: Record** `docs/history/<date>-eval-baseline.md` (method unchanged; new cases table; results; grader
  changes disclosed).
- [ ] **Step 4: Commit** `test(evals): Postgres, wiring and renamed-folder cases; new baseline`.

### Task 16: Docs and changelog

**Files:**
- Modify: `README.md` (plugins table), `plugins/keel-core/README.md`, `plugins/keel-spring-boot/README.md`,
  `CHANGELOG.md` (`## Unreleased`: folders, several components, wiring, keel-postgres, upgrade note),
  `docs/design/2026-11-02-keel-framework-design.md` (Slice 3 row: part 1 done), design doc status line ("Built")
- Test: `tests/test_docs.py`

- [ ] **Step 1: Edit**; the upgrade note says existing projects run `/keel-core:upgrade` and nothing is asked.
- [ ] **Step 2: Run** `python3 -m unittest discover -s tests` and `scripts/validate-plugins.sh` → OK.
- [ ] **Step 3: Commit** `docs: Slice 3 part 1`.
