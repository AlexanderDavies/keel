# The Keel workflow

## Two levels

- **Product level** (evolving): `/keel-core:product-design` records the summary, invariants, components,
  architecture and the roadmap of features. It's revisited whenever the product's shape changes; the change that
  causes the revision edits `product.md` / `roadmap.md` in the same PR.
- **Feature level** (repeated): brainstorm → change spec + contracts → plan → subagent implementation under TDD →
  review (including spec vs code) → Definition of Done → merge.

## Routing

Every session starts with Keel's routing table, the project state and restored memory (from the session-start
hook), and root `CLAUDE.md` repeats the table so subagents have it too.

| Situation | Skill / agent |
|-----------|---------------|
| New product or the product's shape changes | `/keel-core:product-design` |
| Existing repository moves to Keel | `/keel-core:adopt` (`keel adopt`, then `keel add-component --adopt` per folder) |
| Design adds a component | `/keel-core:add-component` → the stack's scaffold (`/keel-spring-boot:scaffold`, `/keel-postgres:scaffold`), then the wiring question |
| Starting a feature | `superpowers:brainstorming` → `/keel-core:change-spec` |
| Approved spec | `superpowers:writing-plans` + `/keel-core:plan-inputs` |
| Implementing | `superpowers:subagent-driven-development` with the stack implementer of each component folder (`keel-spring-boot:implementer` for a Spring Boot folder; a Postgres folder goes to its wired server's implementer); its final whole-branch review is skipped, because `/keel-core:definition-of-done` reviews the whole branch |
| Small behaviour change | `/keel-core:small-change` |
| No behaviour change | `/keel-core:no-behaviour-change` (TDD, then code and stack review) |
| Review | `superpowers:requesting-code-review` (code quality) + `keel-core:spec-reviewer` (spec ↔ plan ↔ code) + the stack reviewer of each touched component (`keel-spring-boot:reviewer`, `keel-postgres:reviewer`, `keel-otel:reviewer`, `keel-kafka:reviewer`, `keel-keycloak:reviewer`, `keel-ios:reviewer`) and of each shared component a touched folder is a recorded client of, when the change touches its part (Kafka producers, consumers, listeners or configuration; spans, metrics, logs or propagation; security configuration, token validation or the realm file) — each a fresh subagent with a fixed brief |
| Finishing | `/keel-core:definition-of-done` → `superpowers:finishing-a-development-branch` |
| Checkpoint | `/keel-core:checkpoint` |
| Upgrade notice | `/keel-core:upgrade` |

**Choosing the lane:** Claude proposes a lane at the start and you confirm it. See [Lanes](#lanes).

## Lanes

Every change runs in one of three lanes. The lane is recorded per branch in `.keel/evidence/<branch-slug>.json`, and
`keel gate` checks the steps that lane requires. Moving up a lane (for example small-change to feature) is automatic. Moving
down skips steps, so only you can do it: type `! keel lane set <lower lane>` yourself, on its own line, not chained
after a checkout. The order is `feature` > `small-change` > `no-behaviour-change`.

### feature

**When to use**: anything that needs a written design: new capabilities, changes to several capabilities or contracts.
A new feature (a requirement the capability spec does not have yet) always goes in the feature lane, however small it looks.

**Steps**:

1. `brainstorm` - `superpowers:brainstorming`, ending at the written design.
2. `spec` - `/keel-core:change-spec`: design, a delta per capability, contracts. Run `keel-specs check`.
3. `plan` - `superpowers:writing-plans` with `/keel-core:plan-inputs`; commit the plan.
4. `build` - `superpowers:subagent-driven-development`, test-first, per-task review.
5. `review` - `/keel-core:definition-of-done`: checks, then the code, spec and stack reviewers.
6. `fix` - fix findings test-first; every reviewer re-reviews and records again.
7. `dod` - copy rulings into the plan and commit the review evidence.
8. `archive` - `keel-specs archive <change>`, then commit.
9. `finish` - run `keel gate`, then `superpowers:finishing-a-development-branch`.

**Gates**: `keel gate` checks `spec` (a change folder exists in the branch), `plan` (a plan names the change and its pins
hold), `coverage` (every new or changed scenario has a tagged test), `review` (the code, spec and stack reviewers
approved a commit on this branch), `archive` (the change is archived, not deleted) and `post-review` (after the reviewed
commit only specs, plans, memory, evidence and overrides changed, or files that came unchanged from the default branch).

**How to override**: to skip one step you consciously waive, type `! keel override <step> "<reason>"` yourself.

### small-change

**When to use**: a small, clear behaviour change that needs no written design: an existing requirement changes (a
message, a limit, a field) and there is nothing to decide. It edits the capability spec directly.

**Steps**:

1. `lane` - propose and confirm the lane, then `keel lane set small-change`.
2. `spec` - edit `docs/specs/capabilities/<capability>/spec.md` (and any contract) directly.
3. `test-first` - write the failing test, tagged `spec:<capability>/<slug>`, and watch it fail.
4. `build` - make it pass.
5. `gate` - run the component's full check and `keel-specs coverage --since <base>`.
6. `commit` - checkpoint, then commit.
7. `review` - code, spec and stack reviewers; record each verdict.
8. `fix` - fix findings test-first; every reviewer re-reviews and records again.
9. `dod` - `/keel-core:definition-of-done`: checks, review evidence and the memory snapshot.
10. `finish` - run `keel gate`, then `superpowers:finishing-a-development-branch`.

**Gates**: `keel gate` checks `spec` (`keel-specs check` passes), `coverage` (every scenario changed since the base has a
tagged test), `review` (code, spec and stack reviewers approved) and `post-review` (as for a feature).

**How to override**: type `! keel override <step> "<reason>"` yourself. If the change turns out to need a design, move up
to the feature lane.

### no-behaviour-change

**When to use**: a refactor or a fix that makes the code match the spec as written. No specified behaviour changes.

**Steps**:

1. `lane` - propose and confirm the lane, then `keel lane set no-behaviour-change`.
2. `test-first` - a failing regression test for a bug; for a refactor, the suite green before you start.
3. `build` - make the change.
4. `gate` - run the component's full check.
5. `commit` - checkpoint, then commit.
6. `review` - code and stack reviewers only; record each verdict.
7. `fix` - fix findings test-first; every reviewer re-reviews and records again.
8. `finish` - drop the memory snapshot, run `keel gate`, then `superpowers:finishing-a-development-branch`.

**Gates**: `keel gate` checks `no-spec-change` (the diff touches nothing under `docs/specs/capabilities/` or
`docs/contracts/`), `review` (code and stack reviewers approved) and `post-review` (as for a feature).

**How to override**: type `! keel override <step> "<reason>"` yourself. If the change alters behaviour, move up to the
small-change or feature lane.

### Overrides

Only you record an override, by typing `! keel override <step> "<reason>"`. It is written to
`.keel/overrides/<branch-slug>.md` as `time · lane · step · reason`, so every one shows in the PR diff. An override can
be recorded after a review, for example to skip a step you consciously waive. Claude is told never to run it, and the
local hook denies it if it tries.

Overriding `review` when nothing was reviewed also settles `post-review`, since there is no reviewed commit to compare
against. If any reviewer did approve a commit, `post-review` is still checked against it.

An override needs a lane: a branch with no lane recorded has no steps to waive. Start the change with a lane instead
(`keel lane set <lane>`); `evidence` is never a step you can override.

## What is enforced

Three things enforce the workflow, and they differ in strength:

- **`keel gate`** recomputes its facts from git and the checked-out tree. CI runs it on pull requests and on pushes, except the cases listed under branch protection below (a merged PR's merge commit, a default branch's first push).
  This is the enforcement.
- **The local hook** (`workflow_guard`) is a heuristic backstop. It denies Claude recording overrides, writing
  `.keel/overrides` or `.keel/evidence`, pushes to the default branch, merges on it and PR creation without a passing
  `keel gate`, gated commands chained after ref-moving git commands, and lowering a lane. A command hidden in a
  variable or a script is out of its reach. CI re-runs `keel gate`, so it is the second line for gates. It is not a
  second line for who recorded an override: only you do, by typing `! keel override ...` yourself.
- **Skills and reviewers** are instructions to Claude and fresh review subagents. Nothing checks that a skill step was
  followed except where a row below names `keel gate`.

Not enforced anywhere: that a human reviewed the PR, `/code-review` or `/security-review` ran, coverage thresholds
outside what the component build checks, and any dependency or secret checks. Add those to your own CI if you want them.

The Enforced by column names `keel gate` only for checks it makes. Gate checks that are not lane steps (`coverage`,
`no-spec-change`, `post-review`) get their own row, where they fall in the lane.

| Lane | Step | Enforced by |
|------|------|-------------|
| feature | brainstorm | skill |
| feature | spec | `keel gate` + CI (`keel-specs check`); the local Stop hook blocks "done" on spec errors |
| feature | plan | `keel gate` + CI |
| feature | build | skill; per-task review |
| feature | coverage | `keel gate` + CI (`keel-specs coverage`) |
| feature | review | `keel gate` + CI check that verdicts are recorded; recording them is Claude's own step (honour system), and the reviewers are subagents |
| feature | fix | skill; code changed after the reviewed commit fails `post-review`, and a `changes` verdict fails `review` |
| feature | dod | skill |
| feature | archive | `keel gate` + CI |
| feature | finish | skill; the local hook gates pushes to and merges on the default branch, `gh pr create` and `gh pr merge` (not pushes of a feature branch) |
| feature | post-review | `keel gate` + CI |
| small-change | lane | skill; the lane is recorded by `keel lane set`, and the hook denies Claude lowering it |
| small-change | spec | `keel gate` + CI (`keel-specs check`) |
| small-change | test-first | skill |
| small-change | build | skill |
| small-change | coverage | `keel gate` + CI |
| small-change | gate | skill (the component's own check; CI runs component jobs if the project defines them) |
| small-change | commit | skill |
| small-change | review | `keel gate` + CI check recorded verdicts (recording is Claude's own step) |
| small-change | fix | skill; code changed after the reviewed commit fails `post-review`, and a `changes` verdict fails `review` |
| small-change | dod | skill |
| small-change | finish | skill; the local hook gates pushes to and merges on the default branch, `gh pr create` and `gh pr merge` (not pushes of a feature branch) |
| small-change | post-review | `keel gate` + CI |
| no-behaviour-change | lane | skill; the lane is recorded by `keel lane set`, and the hook denies Claude lowering it |
| no-behaviour-change | test-first | skill |
| no-behaviour-change | build | skill |
| no-behaviour-change | gate | skill (the component's own check) |
| no-behaviour-change | commit | skill |
| no-behaviour-change | no-spec-change | `keel gate` + CI |
| no-behaviour-change | review | `keel gate` + CI check recorded verdicts (recording is Claude's own step) |
| no-behaviour-change | fix | skill; code changed after the reviewed commit fails `post-review`, and a `changes` verdict fails `review` |
| no-behaviour-change | finish | skill; the local hook gates pushes to and merges on the default branch, `gh pr create` and `gh pr merge` (not pushes of a feature branch) |
| no-behaviour-change | post-review | `keel gate` + CI |

## Branch protection and merging

CI only gates what GitHub makes it gate, so set this up once per repository:

1. **Protect the default branch and require the `keel` check on pull requests.** On a push to the default branch, CI
   asks the GitHub API whether the commit is a merged PR's merge commit. If it is, the PR's check was the gate and the
   push gate is skipped with a notice. Without branch protection, a PR merged with a failing check is trusted.
2. **Squash-merge with branch auto-delete needs care.** If the branch is deleted before CI on the default branch runs,
   the reviewed commits cannot be fetched and the push gate fails. That is fail-safe, not a bug. Keep the branch until
   CI on the default branch passes, or merge locally through `/keel-core:definition-of-done`.
3. **The default branch's first push** (no previous SHA) skips the gate with a warning. **A force push to the default
   branch** (unknown base) fails the gate. A feature branch's first push is gated against its merge-base.
4. **`gh pr merge`** gates the local branch, not the remote PR head. The PR's CI check still applies.

## Superpowers version

Keel is tested against Superpowers 7.0.x. The range is documented here and checked by `tests/test_superpowers_compat.py`;
Claude Code does not enforce it, because the plugin validator rejects a versioned dependency.

## Worktrees or branches

At the start of the first change, Keel asks whether this project uses **worktrees** (each change in its own folder) or
plain **branches**. The answer is saved and used for every later change without asking again:

```bash
keel preference get isolation            # worktree, branch, or unset
keel preference set isolation branch     # change it any time
```

It lives in `.keel/preferences.json` (committed, so new clones get it) and in the repository's local git config (shared
by all worktrees, so a choice made on an unmerged branch applies everywhere immediately).

## Choosing models

Keel names no specific model. It follows **Model Selection** in `superpowers:subagent-driven-development`: the least
powerful tier that can do the job, the most capable tier for architecture and the final whole-branch review, and a
higher tier when an implementer gets stuck. Every dispatch sets its model explicitly, because an omitted model inherits
the session's.

## Specs

- `docs/specs/capabilities/<capability>/spec.md` — current behaviour: requirements (`SHALL`) with WHEN/THEN scenarios.
- `docs/specs/changes/<date>-<change>/` — a feature's `design.md` plus a delta per capability (ADDED, MODIFIED, REMOVED,
  RENAMED). Archived into `capabilities/` by `keel-specs archive` when the feature finishes.
- Small changes edit capability specs directly; a hook blocks that only while an active feature has a delta for the
  same capability.
- Contracts (`docs/contracts/`) are written with the spec and approved with it.

## Gates

| Command | Checks |
|---------|--------|
| `keel-specs check` | Spec format, required design sections, deltas against capabilities (dry-run), unique scenario slugs |
| `keel-specs pins <plan>` | The plan's pinned inputs haven't changed since their commits |
| `keel-specs coverage <change>` / `--since <ref>` | Every new or changed scenario has a test tagged `spec:<capability>/<slug>` |
| `keel-specs archive <change>` | Folds deltas into capabilities, all-or-nothing |

The Stop hook stops Claude once when it ends a turn while `keel-specs check` has errors; CI runs all gates.

## Loops

A failing pin (an input changed), a spike that contradicts the spec, a review finding, or a change of mind sends work
back: features amend the design (Amendments row, Version bump) and refresh the plan's pins; small changes edit the spec
again. The router's state and memory make the current loop visible.

## Guidance while editing

1. Plan tasks name the stack skills and the implementer agent.
2. `<folder>/CLAUDE.md` and `.claude/rules/<folder>/` load on the first read of a file in a component folder — in
   subagents too. The rules file lists the stack skills to load before editing (Skill tool); that is how a folder
   with any name gets its stack's guidance.
3. A digest hook adds the Spring Boot rules once per session on the first edit in a Spring Boot folder.
4. Stack skills are also path-scoped to the default folders (`server/**`, `db/**`) and load there on their own.
5. The Spring Boot implementer preloads the architecture, domain-model and testing skills; the Spring Boot reviewer
   preloads every Spring Boot skill, and the Postgres reviewer both `keel-postgres` skills.

## Session memory

- `.keel/memory/current/<branch-slug>.md` — each branch's snapshot: phase, active change, branch, step, last completed,
  next step, open questions, pending decisions, and the Superpowers execution ledger path. A finished branch hands
  the next step to the default branch in `<default-branch>@<branch-slug>.md`; the newest hand-off is shown there.
- `.keel/memory/YYYY-MM-DD.md` — append-only daily log of checkpoints: what happened, decisions and why, what's next.
- Written by `keel checkpoint`, which every Keel skill calls at each step; `/keel-core:checkpoint` on demand; and the
  Stop hook asks for one after 15 edits without a checkpoint (once per stretch).
- Restored automatically at session start, resume, `/clear` and after compaction; `keel state` shows it.
- Committed to git. Daily logs merge with git's `union` driver; snapshots and hand-offs are one file per branch, so merges never
  conflict and nothing is left to commit on the default branch after a merge.
- Memory never holds secrets, tokens, PII or user data.
