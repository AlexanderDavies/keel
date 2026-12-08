# keel-core

The Keel workflow on top of Superpowers. Depends on `superpowers@claude-plugins-official`.

Projects load it from their own `.claude/settings.json`; to create new projects, install it once at user level:

```
/plugin install keel-core --marketplace AlexanderDavies/keel
```

## Lanes

Every change runs in one lane, recorded per branch: `feature` (needs a written design), `small-change` (a small, clear
behaviour change, spec edited directly) or `no-behaviour-change` (refactor or fix to the spec as written). Moving up
is automatic; moving down is the user's `! keel lane set <lower lane>`. `keel gate` checks each lane's required steps
(see [the workflow guide](../../docs/guides/workflow.md#lanes)).

## Skills

| Skill | Use |
|-------|-----|
| `/keel-core:help` | Where the project is and what to do next (`keel state`) |
| `/keel-core:new-project` | Create a Keel project in an empty folder |
| `/keel-core:product-design` | Brainstorm or revise the product: invariants, components, roadmap |
| `/keel-core:add-component` | Enable a stack plugin, choose the component's folder, scaffold it, and ask whether to wire it to a partner ("Just the component" or "Wire to <partner>"), or, for a shared component (`obs`, `kafka`, `iam`), which components send it telemetry, events or sign-in, and whether `kafka` or `iam` reports to `obs` |
| `/keel-core:change-spec` | Write up a brainstormed feature: design, deltas, contracts |
| `/keel-core:plan-inputs` | Pins, scenario coverage and per-task stack skills for a plan |
| `/keel-core:small-change` | Small behaviour change without a written design |
| `/keel-core:definition-of-done` | Gates, coverage, archive, review, memory, then finish the branch |
| `/keel-core:checkpoint` | Record workflow state in `.keel/memory` |
| `/keel-core:upgrade` | Refresh Keel-owned blocks after a release |

## Agent

`keel-core:spec-reviewer` — reviews spec → plan, plan → code and spec → code for a feature or a small change. It runs
alongside `superpowers:requesting-code-review` (code quality) and the stack's reviewer, each as a fresh subagent with a
fixed brief (change, plan, base, head) so the implementer's reasoning can't steer it. Models are chosen by tier, per
Model Selection in `superpowers:subagent-driven-development`; Keel names no specific model.

## Hooks

| Event | Does |
|-------|------|
| SessionStart | Injects routing, project state and restored session memory |
| PreToolUse (Edit, Write, MultiEdit, NotebookEdit) | Blocks direct capability-spec edits while an active change has a delta for that capability |
| PostToolUse (Edit, Write, MultiEdit, NotebookEdit) | Counts edits for the checkpoint reminder |
| PreToolUse (Bash, Edit, Write, MultiEdit, NotebookEdit) | Workflow guard, a heuristic: denies Claude recording overrides, writing `.keel/overrides` or `.keel/evidence`, lowering a lane, and gated pushes, merges and PR creation without a passing `keel gate` (also when the gate cannot finish) |
| Stop | Blocks once on `keel-specs check` errors; asks for a checkpoint after 15 uncheckpointed edits |

## Tools (on PATH via `bin/`)

| Command | Does |
|---------|------|
| `keel new-project` · `add-component` · `enable-plugin` · `upgrade` | Scaffolding and Keel-owned block upgrades. `add-component --value NAME=VALUE` passes a stack's own input (the iOS bundle id); a stack's `project_files` are written outside its folder, only where missing |
| `keel suggest-component` · `keel wiring candidates\|record` | A free folder name for a stack; the partners a component can be wired to, and the recorded answer (one server to one database; for a shared component, `record <shared> --all\|--to\|--none`, recorded in `shared`; `record kafka --to obs` and `record obs --to kafka` both record `kafka` under `obs`, as do `iam` and `obs`; `--all` records only non-shared clients) |
| `keel state` · `keel checkpoint` | Project state and session memory |
| `keel lane set` · `keel review record` · `keel gate` | Record the lane and reviews; check the lane's steps (CI runs the same gate) |
| `keel preference get\|set isolation` | The project's worktree-or-branch choice, asked once and then remembered |
| `keel-specs check` · `pins` · `coverage` · `archive` | Spec gates |

## Components

Each component lives in a folder you name (default `server`, `db`, ...), and one project can hold several components
of the same stack. `.keel/project.json` records them under `components`, with `ports` allocated per component,
`stacks` facts and `wiring`. Stack rules are path-scoped under `.claude/rules/<folder>/`, and the session-start state
lists each component's folder and stack. A shared component (`obs`, `kafka`, `iam`) is recorded in `shared` as its folder and
its clients, and a shared component can be a client of another (`kafka` or `iam` of `obs`). `keel state` shows them as `clients:`.
An app (`stacks.<c>.role` is `app`) is not wired one-to-one: `project.json` `calls` records the one server it calls (`keel wiring record <app> --to <server>|--none`), and `add-component` asks about `iam` only after that. `keel upgrade` adds to each `stacks.<c>` the facts its stack has gained since it was
recorded (for example `wires.otel`, `roles.monitor`), never overwriting a recorded value. The definition of done
reviews every touched component's stack.

`dev.sh up` (written into the project, refreshed by `keel upgrade`) prints each component's `dev-hint.txt` after the
containers are up (an iOS app has no containers; the file says how to run it), copies a component's `.env.example` to `.env` when
`.env` is missing (it never overwrites one; a placeholder added to `.env.example` later is not copied into an
existing `.env`, and `up` fails pointing at `.env.example`), and prints the last 50 log lines of the containers
that exited with an error when a component fails to come up, so a failed one-shot (migrations, topics) says why. This
applies to every component.

Assets: `assets/project/` (what `new-project` writes), `assets/templates/` (design, delta, capability, plan header,
contract), `assets/routing.md` (the routing table).
