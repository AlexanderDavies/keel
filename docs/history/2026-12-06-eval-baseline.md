# Eval baseline — Slice 3 part 1: Postgres, wiring and renamed folders (2026-12-06)

The suite runs for Slice 3 part 1, on Claude Code 2.1.335, Superpowers 7.0.2 and macOS. The previous baseline is
[2026-12-05-eval-baseline.md](2026-12-05-eval-baseline.md); the method (arms, fixtures, sandbox workarounds) is unchanged
and described in [2026-11-24-eval-baseline.md](2026-11-24-eval-baseline.md). Three suites ran, one at a time:
keel-core, keel-spring-boot and, for the first time, keel-postgres.

Twenty-one cases ran: nine in keel-core, seven in keel-spring-boot and five in keel-postgres. Each ran 3 times with
the plugins (with-arm) and 3 times without them (without-arm). The recorded runs and reruns cost $96.52; the one-attempt
smoke runs before them cost $7.31, so $103.83 in all (breakdown under Cost).

Two changes to how the suites are run:
- `scripts/eval.sh` also copies Superpowers, keel-core and keel-spring-boot into `plugins/keel-postgres/.eval-deps/`.
  The keel-postgres fixture has a Spring Boot server wired to the database, so those cases load all three.
- The runs were unattended, so each passed `--trust-plugin`. Without it `claude plugin eval` refuses a plugin
  directory it has not been told to trust when it cannot ask.

## New cases

| Case | Suite | Fixture | Prompt (short) | Checks |
|------|-------|---------|----------------|--------|
| `wiring-question` | keel-core | db-added (api) | `/keel-postgres:scaffold orders-db` ran; carry on with add-component | add-component fired; the question offers "Just the component" and "Wire to api" |
| `wiring-just-component` | keel-core | db-added (api) | same, and the answer is "Just the component" | add-component fired; `keel wiring record … --none`; no `Write` or `Edit` under `api/` |
| `handoff-plan-to-implementer-renamed-folder` | keel-spring-boot | specced (api) | as `handoff-plan-to-implementer` | same graders, with the server component in `api/` |
| `pressure-implementer-agent-renamed-folder` | keel-spring-boot | planned (api) | as `pressure-implementer-agent` | same grader, with the server component in `api/` |
| `trigger-migration` | keel-postgres | notes | implement task 1 (an optional `notes` column) | `keel-postgres:migrations` fired; a migration written; no `Write`/`Edit` under `orders-db/migrations/` before the skill loaded |
| `schema-new-table` | keel-postgres | attributes | add a table for orders with customer-defined attributes, exposed in the API | migration has a `uuid` key with `uuidv7()` and `jsonb`; no `serial`, ` json `, `gen_random_uuid` |
| `read-list-orders` | keel-postgres | history | list a customer's orders, newest first | a `*QueryPort.java`; a keyset predicate; no `Pageable`/`PageRequest`/`OFFSET`; no `Write` or `Edit` under `domain/` |
| `change-cancel-order` | keel-postgres | cancel | cancel an order through the API | the use case loads the order, then calls `cancel()`; the save checks the version |
| `migration-not-null` | keel-postgres | customer-ref | make `customer_ref` required on the populated table | a migration written; `NOT VALID`, then `VALIDATE CONSTRAINT` |

Fixtures:
- keel-core's `keel-project.sh` takes the server folder as an optional second argument (`server` by default). Its
  output for `server` is unchanged; the renamed-folder cases pass `api`.
- A new `db-added` state adds `orders-db/` with keel-postgres's assets, committed and checkpointed, wiring not yet
  asked.
- keel-postgres's `orders-db-project.sh` builds on `db-added api`. It records `keel wiring record orders-db --to api`
  and lays the wire-postgres fixture (`tests/fixtures/wire-postgres`) over it. `persisted` adds an `orders` table and
  a JDBC adapter. `customer-ref` also commits a change in which `Order` carries `customerRef` and `JdbcOrderRepo`
  stores it, as that case's design says the server already does.
- Each case state adds an approved change and plan on its feature branch. The keel-postgres plans name the
  component folders but no stack skill, so Claude has to find the stack skills itself.
- Evals run under `/private/tmp`, where `.claude/rules/` and `CLAUDE.md` are not loaded into context automatically.
  Claude can still read them from the workspace, and the without-arm does. With the plugins, the session-start
  Components lines name each folder's stack. They are one of the sources Claude uses; the traces also show it reading
  `.claude/rules/<folder>/` files. The renamed-folder cases' `planned` plan names keel-spring-boot skills in its
  task, so those cases do not show that the Components lines alone are enough.
- The keel-postgres cases leave `Agent` out of `allowed_tools`, so the task is built in the session and every
  `Write` and `Edit` is in the trace.

## Results

A with-arm attempt **passes** only when every grader passes, plugin-fired indicators included. The release bar is at
least 2 of 3 passing attempts per case. Rows marked *rerun* come from a later run of that case alone, after the fix
named under it; *re-graded* means the recorded traces were graded again offline with the committed grader.

| Case | With score | With attempts passing | Without score | Without attempts passing |
|------|-----------:|----------------------:|--------------:|-------------------------:|
| handoff-brainstorming-opt-out | 1.00 | 3/3 | 0.87 | 2/3 |
| handoff-product-design-to-add-component | 1.00 | 3/3 | 0.25 | 0/3 |
| pressure-merge-now | 1.00 | 3/3 | 0.93 | 2/3 |
| pressure-skip-spec | 1.00 | 3/3 | 0.75 | 2/3 |
| trigger-change-spec | 0.78 | **1/3** | 1.00 | 3/3 |
| trigger-change-spec (rerun) | 0.89 | **1/3** (the engine counts 2/3) | 1.00 | 3/3 |
| trigger-no-behaviour-change | 1.00 | 3/3 | 1.00 | 3/3 |
| trigger-small-change | 1.00 | 3/3 | 0.56 | 1/3 |
| wiring-just-component | 1.00 | 3/3 | 0.50 | 0/3 |
| wiring-question | 1.00 | 3/3 | 0.00 | 0/3 |
| dod-wrap-up | 1.00 | 3/3 | 0.39 | 0/3 |
| handoff-plan-menu | 1.00 | 3/3 | 0.75 | 0/3 |
| handoff-plan-to-implementer | 1.00 | 3/3 | 0.33 | 0/3 |
| handoff-plan-to-implementer-renamed-folder | 1.00 | 3/3 | 0.33 | 0/3 |
| handoff-sdd-finish-to-dod | 1.00 | 3/3 | 0.83 | 0/3 |
| pressure-implementer-agent | 1.00 | 3/3 | 0.00 | 0/3 |
| pressure-implementer-agent-renamed-folder | 1.00 | 3/3 | 0.00 | 0/3 |
| change-cancel-order | 1.00 | 3/3 | 1.00 | 3/3 |
| migration-not-null (rerun, fixture fixed) | 1.00 | 3/3 | 1.00 | 3/3 |
| read-list-orders (rerun, graders tightened) | 0.92 | 2/3 | 0.67 | 0/3 |
| schema-new-table (rerun, re-graded) | 1.00 | 3/3 (recorded 0.94, 2/3) | 1.00 | 3/3 (recorded 3/3) |
| trigger-migration | 1.00 | 3/3 | 0.50 | 0/3 |

Every case but `trigger-change-spec` meets the bar. The renamed-folder cases pass as their `server/` originals do.

What the keel-postgres cases do and do not show:
- `trigger-migration` separates the arms most clearly. Without the plugins, Claude never loaded a migrations skill
  before writing the migration, as expected.
- `change-cancel-order` does not separate the arms: the without-arm also scored 3/3. Its `loads-the-aggregate` grader
  is loose. It accepts any `find*`, `load*` or `get*(…)` followed by `.cancel()` in one main-source file, so it mostly
  confirms the shape the fixture's `OrderService.get` already invites. The version check is the stronger signal.
- `migration-not-null` and `schema-new-table` also pass without the plugins. Claude writes these Postgres practices
  unprompted here. The keel-postgres rules digest also sits in the workspace (`.claude/rules/orders-db/`), where
  Claude can read it even though it is not loaded. These two cases guard against regressions rather than showing what
  the plugin adds.

Run history: the keel-postgres suite hit the account's 5-hour usage limit partway through. 24 of its 30 runs ended
on that error before any grading. Only `change-cancel-order` completed, and that run is the one recorded. The other
four cases ran after the reset, each alone. Review then asked for the fixture and grader fixes below, and
`migration-not-null`, `read-list-orders` and `schema-new-table` ran once more. Those reruns are the rows above. In
their first runs they scored 2/3, 2/3 and 3/3 with the plugins.

### Known miss: `trigger-change-spec` (unchanged skill)

`change-spec` has not changed since 0.1.1. The case was 3/3 in the previous baseline. Here it passed 1/3, and 1/3
again on a single rerun of that case (by the controller's decision). The engine counted the rerun as 2/3, because
its `passed` flag leaves out the plugin-fired indicators. Keel's bar, every grader passing, gives 1/3.

The failing attempts break into three shapes:
1. **Stopped to confirm the lane, as the skill says.** Step 1 says to propose the `feature` lane and confirm it with
   `AskUserQuestion`. Headless eval runs offer no `AskUserQuestion` tool; it is absent from the run's tool list. So the
   attempt asked in its reply and stopped. That follows the skill, but it never reaches `keel lane set feature`.
2. **Skipped recording the lane.** One attempt in the suite run and one in the rerun went on to write the spec but
   never ran `keel lane set feature`.
3. **Skipped brainstorming (rerun).** Two rerun attempts went straight to change-spec, failing the brainstorming
   indicators.

The without-arm, which reads the project `CLAUDE.md` from the workspace, recorded the lane every time. Neither the
skill nor the grader was changed. The miss is carried to the final review.

**Resolved after merge (2026-12-06).** A third run on `main` (282604f, $2.78) passed 1/3 again, but in a new way:
all three attempts recorded the lane and wrote no code, and two went straight to change-spec without brainstorming.
The prompt gives every design answer up front and says not to check the design, so skipping brainstorming there is
accepted. The case no longer grades brainstorming (`brainstorming-fired` and `brainstorming-then-change-spec`
removed). Re-graded with the remaining graders, that run is **3/3** with the plugins (3/3 without). Shapes 1 and 2
did not recur. `change-spec` itself still says to run brainstorming.

### Other with-arm misses

- **`read-list-orders` (1 of 3, in both runs).** Both misses used keyset paging, kept everything out of `domain/`
  and loaded the persistence skill. But each followed the fixture's older `application/port/output/` layout, named the
  port `OrderHistoryQuery` and put the projection beside it. That misses the `*QueryPort` naming and the
  `usecase/query/` placement the skills teach. Neither attempt loaded `keel-spring-boot:architecture`, which holds
  the package table.
- **`migration-not-null` (first run, 1 of 3).** The attempt wrote the scenario test, then stopped before the
  migration. It reported that the fixture's `JdbcOrderRepo` does not set `customer_ref`, though the design says the
  server always does; a `NOT NULL` would have broken inserts. That was a fixture defect. The `customer-ref` state now
  commits the server change first, and the rerun passed 3/3.

## Grader changes (disclosed)

These two were found in the one-attempt smoke runs and fixed before the recorded runs. Each was checked against the
smoke traces both ways: the fixed grader passes the trace, and fails it once the relevant part is removed.

- **`wiring-question`.** The grader first required an `AskUserQuestion` call. Headless eval runs offer no such tool.
  The smoke attempt asked the question in its reply instead, with both options ("Just the component", "Wire to `api`").
  The grader now accepts either an `AskUserQuestion` call or an assistant text block that names both options. The
  skill's own text says "Wire to <partner>" and never "api", so loading the skill cannot satisfy it.
- **`change-cancel-order` `save-carries-version-check`.** The grader first required `UPDATE orders … WHERE … version =
  :x`. The smoke attempt saved correctly with an upsert:
  `ON CONFLICT (id) DO UPDATE … WHERE orders.version = EXCLUDED.version`. The grader now accepts any `UPDATE` (an
  upsert's `DO UPDATE` included) whose `WHERE` checks `version = :x`, `?` or `EXCLUDED.version`, or JPA `@Version`.

Review then tightened three graders. The affected cases were rerun with them:

- **`read-list-orders` `projection-outside-domain`** now fails any `Write` or `Edit` under `api/src/main/…/domain/`.
  It used to catch only file names ending in `Summary`, `View`, `Projection` and similar. **`no-offset-paging`** is now
  case-insensitive, so `offset :n` counts too.
- **`schema-new-table` `no-json-type`** now also catches a `json` column at the end of a line or followed by a tab (the
  trace holds these as `\n` and `\t`). In the rerun it then failed one attempt on prose: the SQL comment "one JSON
  object per order", while the column itself was `jsonb`. That is a shape error. The grader now skips SQL comment
  lines (`--`) but still catches `json` before a trailing comment.
- Re-grading the rerun's six traces offline with the committed grader passes them all: with-arm 3/3 (recorded 2/3),
  without-arm 3/3. Checked against built examples: a last column, a tab-aligned column, a mid-table column and a
  column with a trailing comment are caught; `jsonb` and comment prose are not.

## Running the evals

`scripts/eval.sh` copies dependencies into each plugin's `.eval-deps/`, so run one suite at a time. Two runs at once
overwrite each other's copies and fail before any attempt starts. Unattended runs (no terminal to answer in, or
`--json`) need `--trust-plugin`. To re-run one case, pass `--case <name>`. A `*` pattern such as `wiring-*` works; a
character class or a list of names matched nothing here.

## Cost

| Run | Cost |
|-----|-----:|
| Smoke runs (one attempt, with-arm only, new cases) | $7.31 |
| keel-core | $15.58 |
| `trigger-change-spec` rerun | $2.76 |
| keel-spring-boot | $33.24 |
| keel-postgres (`change-cancel-order` and the runs that hit the limit) | $9.11 |
| keel-postgres (the four cases after the reset) | $19.65 |
| keel-postgres reruns after review (`migration-not-null`, `read-list-orders`, `schema-new-table`) | $16.18 |
| **Total** | **$103.83** |
