# Specs

Two kinds of spec, one format for behaviour:

| Folder | What it is | Who edits it |
|--------|------------|--------------|
| `capabilities/<capability>/spec.md` | **Current behaviour** — requirements + WHEN/THEN scenarios | Only `keel-specs archive` |
| `changes/YYYY-MM-DD-<change>/` | **A proposed change** — `design.md` + one delta per capability touched | `/keel-core:change-spec`, then amendments |
| `changes/archive/` | **History** — changes that have landed | Nobody (moved by `archive`) |
| `roadmap.md` | Walking skeleton + features and their status | Updated as features land |
| Templates | `design.md`, `delta-spec.md`, `capability-spec.md` ship with keel-core and are used by `/keel-core:change-spec` | — |

Plans live in `docs/plans/`; contracts in `docs/contracts/`.

## Conventions

- Change folders: `YYYY-MM-DD-<kebab-change>`. Capabilities: `<kebab-noun>` (e.g. `order-placement`).
- Behaviour is written **only** as requirements + scenarios in deltas (`### Requirement:` + `SHALL`,
  `#### Scenario:` + **WHEN**/**THEN**). The design links to deltas and contracts; it never repeats them.
- Delta sections: `ADDED`, `MODIFIED` (complete replacement), `REMOVED` (Reason + Migration), `RENAMED`.
- Tests proving a scenario carry `spec:<capability>/<scenario-slug>`.

## Lifecycle

A change runs in one of three lanes; the lane skills hold the steps and `docs/guides/workflow.md` in the Keel repo
describes them. In short, for a feature: brainstorm → `/keel-core:change-spec` (design, deltas, contracts, approval) →
plan (`superpowers:writing-plans` with `/keel-core:plan-inputs`) → build → `/keel-core:definition-of-done` (checks,
then the code, spec and stack reviewers, fixes and re-review, then `keel-specs archive`) → `keel gate` → merge. A small
change edits `capabilities/<capability>/spec.md` directly through `/keel-core:small-change`.

Changed your mind after approval? Edit the design/deltas, add an Amendments row, bump Version, re-pin the plan.

## `keel-specs`

| Command | Checks / does |
|---------|---------------|
| `check` | Format rules for capabilities, designs, deltas, plus a dry-run of every delta against its capability (renames, unique scenario slugs); budgets as warnings |
| `pins <plan>` | Every pinned input unchanged since its commit; a `new` pin must not exist yet (skipped once the change is archived) |
| `coverage <change> [--src DIR]` | Every ADDED/MODIFIED scenario has a tagged test under `server/`, `app/` (or `--src`); works on active and archived changes |
| `archive <change>` | Folds deltas into `capabilities/` (all-or-nothing) and moves the folder to `archive/` |

Exit code 1 on any error. `keel-specs` ships with the keel-core plugin and is on PATH in Claude Code sessions.

## Spec review checklist

The `keel-core:spec-reviewer` agent applies this at Definition of Done, with the change's `design.md`, deltas, contracts and plan as inputs. Every item is a
yes/no; a "no" is a finding.

**Spec → plan**
- [ ] Every ADDED/MODIFIED scenario appears in the plan's Scenario coverage table with a task and a test.
- [ ] The plan follows every Locked decision; nothing contradicts one without an Amendment.
- [ ] The plan builds nothing the spec didn't ask for (or the living-plan log explains why).
- [ ] Pinned inputs list the design, every delta, every touched capability spec, and every contract.

**Plan → code**
- [ ] Each task's files, signatures, and tests exist as written, or the living-plan log records the deviation.
- [ ] `keel-specs pins <plan>` passed before archiving; `keel-specs check` passes now.

**Spec → code**
- [ ] `keel-specs coverage <change>` passes.
- [ ] Each tagged test asserts its scenario's WHEN/THEN — including the failure scenarios — not just a happy path.
- [ ] Error handling matches the design's failure table.
- [ ] Every row of the Privacy & security gate holds in the code, logs, and telemetry.
- [ ] Contracts in `docs/contracts/` match what the server returns and what the app's fixtures contain.
- [ ] `keel-specs archive <change>` ran in this PR and the capability specs read correctly.

## Indexes

<!-- TEMPLATE: keep these current. -->

| Capability | Purpose (one line) | Last changed by |
|------------|--------------------|-----------------|
| | | |

| Active change | Feature | Status | Plan |
|---------------|-------|--------|------|
| | | | |

## Resuming work

- **Planning** resumes from the main repo folder, where the memory checkpoint auto-loads (current state + the
  single next step). Update the checkpoint at the end of every session.
- **Execution** works anywhere: `CLAUDE.md`, `.claude/settings.json`, the change folder and the self-contained plan
  travel with the repo into every worktree. Kick off with: *"Use superpowers to execute `docs/plans/<plan>.md`."*
- Memory is a convenience, not a dependency — verify anything it names before acting on it.
- New machine: install the `claude-plugins-official` marketplace and the Superpowers plugin first.
