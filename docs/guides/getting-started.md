# Getting started

A step-by-step walk from an empty folder to a product with a server, one finished feature and one small change.
Each step says what to type and what you should see.

## 0. Prerequisites (once per machine)

1. Claude Code installed and signed in.
2. Superpowers available: `claude plugin marketplace add anthropics/claude-plugins-official` if it isn't already
   (`claude plugin marketplace list` shows `claude-plugins-official`).
3. Java 25 for Spring Boot servers; Docker once a component uses Testcontainers.

## 1. Make Keel available for creating projects (once per machine)

```bash
claude plugin marketplace add AlexanderDavies/keel
claude plugin install keel-core@keel
```

Expected: `✔ Successfully installed plugin: keel-core@keel`. This user-level install is only needed for
`/keel-core:new-project`; projects themselves load Keel from their own settings.

## 2. Create the project

```bash
mkdir orders && cd orders && git init -b main
claude
```

In the session: `/keel-core:new-project`. Give the app name (`orders`) and base package.

Expected: `CREATED … files`, a commit "chore: new Keel project", and the files `CLAUDE.md`, `.claude/settings.json`,
`docs/specs/…`, `docs/plans/…`, `docs/contracts/…`, `.keel/memory/`, `.github/workflows/keel.yml`.

Create the GitHub repository and push now, while `main` holds only the scaffold, e.g.
`! gh repo create <name> --private --source . --push`. Keel's push check lets a scaffold-only first push through;
once code is on `main`, the first push has nothing to compare against and only you can make it.

Exit and restart `claude` in the folder, trusting it when asked: the project's settings now load Keel and Superpowers.
The session starts with Keel's state and routing (ask `/keel-core:help` to see it). If `/keel-core:help` is unknown,
Keel didn't load: Claude Code starts without a plugin it can't fetch and says nothing. Check
`claude plugin marketplace list` shows `keel`, then restart.

## 3. Design the product

`/keel-core:product-design`. Claude brainstorms with you (via Superpowers) and writes the summary and invariants in
`CLAUDE.md`, `docs/specs/product.md`, and the roadmap of features in `docs/specs/roadmap.md`.

Expected: an approved product design committed, and Claude moving straight on to adding components. On a new project
the design is committed on feature 0's branch (`feature/<date>-walking-skeleton`, lane `feature`), not on `main`: the
design, the components and the walking skeleton reach `main` together, reviewed, through feature 0.

## 4. Add the server

Claude runs `/keel-core:add-component` for the server. It enables `keel-spring-boot@keel` and asks you to:

1. run `/reload-plugins`;
2. choose the folder: `server` is offered as the recommended answer, or type another name (e.g. `api`);
3. run `/keel-spring-boot:scaffold <folder>`;
4. answer the wiring question when there is a database to wire to (a first component has none, so it is just the
   component).

Expected: `server/` with a Gradle build, `server/CLAUDE.md`, `.claude/rules/server/server.md`, a CI job, and
`./gradlew check` → `BUILD SUCCESSFUL`. Add a database the same way (`keel-postgres@keel`, folder `db`) and wire it to
the server; see [Adding a component](adding-a-component.md).

## 5. Build the first feature

Keel works in three lanes: `feature` (this step), `small-change` (step 6) and `no-behaviour-change` (refactors and fixes to the
spec as written). Claude proposes one and you confirm it. See the [workflow guide](workflow.md#lanes).

1. Start the walking-skeleton or first roadmap feature: describe it; Claude uses `superpowers:brainstorming`. On the
   project's first change, Claude asks whether to use worktrees or plain branches and remembers your answer.
2. The write-up goes through `/keel-core:change-spec`: `docs/specs/changes/<date>-<feature>/design.md`, a delta per
   capability with WHEN/THEN scenarios, and any contracts. `keel-specs check` → `OK`. You approve it.
3. The plan: `superpowers:writing-plans` with `/keel-core:plan-inputs` → `docs/plans/<change>.md` with pinned inputs
   and a scenario → test table.
4. Execution: `superpowers:subagent-driven-development`; server tasks go to `keel-spring-boot:implementer`, which
   loads the server rules and works test-first.
5. Review: three fresh subagents given only the change, plan and commit range —
   `superpowers:requesting-code-review` (code quality), `keel-core:spec-reviewer` (spec ↔ plan ↔ code) and
   `keel-spring-boot:reviewer` (server rules).
6. `/keel-core:definition-of-done`: gates, `keel-specs coverage <change>`, `keel-specs archive <change>`, then
   `superpowers:finishing-a-development-branch`.

Expected: the feature's capability spec now lives in `docs/specs/capabilities/`, the roadmap row is ✅, and memory's
next step is the next feature.

## 6. Make a small change

Ask for a small behaviour change, e.g. "reject orders with zero quantity". Claude uses `/keel-core:small-change`:
edits `docs/specs/capabilities/<capability>/spec.md` directly, writes the failing tagged test, implements, runs
`keel-specs coverage --since <base>`, reviews, checkpoints.

For a refactor or a fix that changes no specified behaviour, use the `no-behaviour-change` lane: test first, review, and
`keel gate` checks that no spec or contract changed.

## 7. Protect the default branch (once per repository)

On GitHub, protect the default branch and require the `keel` check on pull requests. A push to the default branch that
is a merged PR's merge commit relies on that check as its gate, so without protection a PR merged with a failing check
is trusted. If you squash-merge with branch auto-delete, keep the branch until CI on the default branch passes (or merge
locally through `/keel-core:definition-of-done`). Details are in the [workflow guide](workflow.md#branch-protection-and-merging).

## 8. Stop and resume any time

End the session whenever you like. The next session restores the branch's snapshot from `.keel/memory/current/` and recent log entries
automatically, so Claude knows the phase, step and next step. `/keel-core:checkpoint` records state on demand.

## Adopting an existing project

A repository that already has code comes into Keel with `/keel-core:adopt` (Keel available at user level, as in step
1). It runs as one `feature`-lane branch, `feature/<date>-adopt-keel`, reviewed and gated like any feature:

1. **Mode.** *Merge* keeps every file the project has: Keel's blocks are appended to Markdown that lacks them
   (`MERGED`), a file Keel would write that has no blocks is left alone (`KEPT`), and a script or YAML file without
   Keel's blocks (`dev.sh`, `keel.yml`) is a `CONFLICT` that writes nothing until you choose `--replace <path>` or
   add the blocks by hand. *Overwrite* (`keel adopt --overwrite`) takes Keel's version of every file Keel writes.
   `.claude/settings.json` is merged in both modes.
2. **Components.** `keel suggest-component --adopt` names each folder's stack; you confirm. Each folder is recorded
   with `keel add-component <folder> --plugin <plugin> --assets <assets> --adopt`: Keel's component `CLAUDE.md`,
   rules, CI job, `dev.sh` entry and stack record are written, the skeleton never is. Skeleton files the folder lacks
   are listed `ABSENT`; `--take <path>` writes one, `--port <name>=<port>` records the ports it already uses, and
   `--overwrite` replaces its `CLAUDE.md` and rules (and lets `--take` replace a file).
3. **Wiring as it is** is recorded with `keel wiring record`; no wire skill runs.
4. **Product design** is written from the existing docs; product-specific guidance moves into the project-owned parts
   of `CLAUDE.md`; old guides that a Keel skill now carries are deleted.
5. **History.** Each past design becomes a change folder and plan, archived in date order with `keel-specs archive`,
   so `docs/specs/capabilities/` holds the current behaviour. Existing tests get `spec:` tags.
6. **Audit.** Each stack reviewer reads its whole folder. Contained fixes follow as `no-behaviour-change` PRs;
   restructures become roadmap rows.
