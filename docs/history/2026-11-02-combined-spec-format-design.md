# Combined spec format (Superpowers depth + OpenSpec requirements) — Design

- **Date:** 2026-11-02
- **Status:** Approved 2026-11-02 — implementation planning
- **Follow-up:** package the templates as a personal plugin framework (separate brainstorm, after this lands)
- **Applies to:** `~/Workspace/Templates` (root `CLAUDE.md`, `docs/`, `scripts/`, both architecture guides, README)

## Why

The first project's Superpowers specs explained a change well — decisions, component map, end-to-end flow, contracts —
but acceptance was prose, and knowing how a feature behaves *today* meant reading every dated slice spec in
order. The second project's OpenSpec gave testable requirements (SHALL + WHEN/THEN) and a living description of
current behaviour, but no cross-component view. The templates should give future projects both, driven
purely by Superpowers, with every implemented change provably reviewed back against its spec.

## Goals

1. **One readable change spec** per change with the Superpowers depth: decisions with alternatives,
   component map, end-to-end flow, contracts, per-component detail, testing, privacy, deferred items.
2. **Behaviour as OpenSpec requirements**: `### Requirement:` + `SHALL` + `#### Scenario:` with
   **WHEN/THEN**, written as deltas (ADDED / MODIFIED / REMOVED / RENAMED) per capability.
3. **A living capability library** that always describes current behaviour, updated when a change merges.
4. **Detailed plans** (Superpowers style) that pin the exact spec and contract versions they were written
   against, and map every scenario to the test that proves it.
5. **Enforced review against the spec**: spec → plan, plan → code, spec → code — checked by script and by
   `/code-review`.

## Non-goals

- Using the `openspec` CLI, `/opsx` commands, or the `openspec/` folder.
- Changing the Superpowers plugin itself; we only steer it through `CLAUDE.md` (it allows overriding
  spec/plan locations).
- Migrating the earlier projects to the new format.

## Anti-goals (would be a failure even if every file follows the format)

| Failure | Guardrail in this design |
|---------|--------------------------|
| So verbose it's hard to read | Fixed section order with a summary first; length budgets per section; behaviour lives only in delta specs and contract shapes only in `docs/contracts/` — the design links, never repeats |
| Too thin to guide execution | Plans keep full Superpowers detail; design ends with an explicit "Builder's discretion" list; a builder read-through before approval; `specs.py check` rejects requirements without scenarios |
| Changes not reviewed against the spec | Scenario-coverage table in every plan; `specs.py coverage` in CI; a three-layer spec review checklist that `/code-review` is pointed at; Definition of Done items |

## Constraints

- Pure Superpowers 7.0.0 workflow (brainstorming → writing-plans → execution → review), steered by root
  `CLAUDE.md`.
- Plain Markdown readable by anyone who knows OpenSpec conventions.
- Works with git; no network, no extra services. Tooling must run on a stock Mac and in CI.
- Must fit the existing templates: contracts stay in `docs/contracts/`; Definition of Done, pinned-inputs
  enforcement, and the walking-skeleton/slice roadmap stay.

## Decisions — yours

| Decision | Choice |
|----------|--------|
| Location | `docs/specs/` and `docs/plans/` directly under `docs/`; no `docs/superpowers/`. Contracts stay `docs/contracts/` |
| Format blend | OpenSpec requirements + scenarios for behaviour; Superpowers sections for everything else |
| Current behaviour | A living capability library, updated as each change completes |
| Tooling | Superpowers only — conventions + our own script, no OpenSpec CLI |
| Plan detail | Full Superpowers detail, because intent is visible and automated review can check spec and plan |
| Version enforcement | Plans pin spec/contract versions; a check enforces the pins (agreed earlier) |
| Contracts at the spec stage | A change's contract files (shape, errors, cleartext justification) are written during brainstorming alongside the deltas and approved with the design; the plan pins them and only adds fixtures and code |

## Decisions — my calls (check these)

| Decision | Choice | Alternative considered | Why |
|----------|--------|------------------------|-----|
| One `design.md` per change | Merges OpenSpec's `proposal.md` + `design.md`; `tasks.md` is replaced by the plan | Keep three files | One file reads top-to-bottom; the plan already holds tasks |
| Roadmap | Living `docs/specs/roadmap.md` (slices, status, links) | A dated roadmap design spec | It changes as slices land; a living file stays accurate |
| Pin format | Path + git commit SHA per input; human-readable `Version` on designs and contracts | Version numbers only | SHA is mechanically checkable; version is for people |
| Scenario ↔ test link | Tests carry a tag `spec:<capability>/<scenario-slug>` (slug = kebab-case scenario name) | Numeric scenario IDs in headings | Keeps headings clean; slug is derivable, so no ID bookkeeping |
| Tooling language | `scripts/specs.py`, Python 3 standard library only | Bash/awk | Merging Markdown sections in shell is fragile; python3 ships with Xcode CLT and CI images |
| When deltas are folded in | `specs.py archive <change>` in the same PR, before squash | After merge, separate PR | The library is never behind `main` |
| Pins after archive | `pins` checks only plans whose change is still under `changes/` (not `archive/`); once archived, the pin table is a historical record | Rewrite pins to archive paths | `archive` legitimately moves the deltas and edits capability specs in the same PR, which would otherwise fail its own pin check |
| Two changes touching one capability | When the first merges, the second's pinned capability spec no longer matches → `pins` fails on rebase → amend the second change's deltas (Amendments log) and refresh its plan pins | Lock capabilities per change | The failing pin is exactly the signal we want; no extra process |
| Builder check | Done as a read-through against the doc before handover (no subagent unless you ask) | Always dispatch a subagent | Respects "no subagents unless asked"; the skill allows the fallback |

## The format

### Folder layout

```
docs/
├── specs/
│   ├── README.md                         # index: capabilities, active changes, archive, how to use
│   ├── roadmap.md                        # walking skeleton + slices, status, links
│   ├── _templates/                       # design.md, delta-spec.md, capability-spec.md
│   ├── capabilities/<capability>/spec.md # CURRENT behaviour (living)
│   └── changes/
│       ├── YYYY-MM-DD-<change>/
│       │   ├── design.md                 # the Superpowers-depth design
│       │   └── specs/<capability>/spec.md# deltas for each capability touched
│       └── archive/YYYY-MM-DD-<change>/  # moved here by `specs.py archive`
├── plans/
│   ├── README.md                         # plan conventions + index
│   ├── _templates/plan-header.md
│   └── YYYY-MM-DD-<change>.md
└── contracts/                            # unchanged (gains Version + "Specified by" fields)
```

### Capability spec (living) — `capabilities/<capability>/spec.md`

```markdown
# <capability> Specification

- **Last changed by:** changes/archive/YYYY-MM-DD-<change>
- **Contracts:** docs/contracts/<file>.md (if any)

## Purpose
<One paragraph: what this capability guarantees and its boundaries.>

## Requirements
### Requirement: <Name>
The system SHALL <behaviour>.

#### Scenario: <Name>
- **WHEN** <trigger>
- **THEN** <observable outcome>
```

Budgets: Purpose ≤ 1 paragraph; each requirement 1–3 sentences; each scenario ≤ 4 bullets
(**GIVEN** optional, **AND** allowed). Every requirement has ≥ 1 scenario, including at least one failure
scenario where failure is possible.

### Delta spec — `changes/<change>/specs/<capability>/spec.md`

OpenSpec conventions:
- `## ADDED Requirements` — full requirement + scenarios.
- `## MODIFIED Requirements` — the **complete** replacement requirement (same name), never a partial edit.
- `## REMOVED Requirements` — name + **Reason** + **Migration**.
- `## RENAMED Requirements` — `FROM: <old>` / `TO: <new>`.

A new capability is a delta with only ADDED requirements plus a `## Purpose`.

### Change design — `changes/<change>/design.md`

Fixed order, summary first. Sections that don't apply are deleted, not left empty. Target ≤ ~250 lines.

| # | Section | Contents | Budget |
|---|---------|----------|--------|
| 1 | Header | Status, Version, date, branch, roadmap slice, builds on, capabilities touched (new/modified/removed), contracts touched | — |
| 2 | Why | The problem and why now | ≤ 5 lines |
| 3 | What changes | Bullets; link each capability delta | ≤ 10 bullets |
| 4 | Goals / Non-goals / Anti-goals | Bullets | — |
| 5 | Locked decisions | Table: Decision · Choice · Alternatives considered · Why | 1 row per decision |
| 6 | Component map | Per component: what's new/changed (server, db, app, iam, queue — only touched ones) | ≤ 3 lines each |
| 7 | End-to-end flow | Numbered steps across components (optional Mermaid sequence) | — |
| 8 | Contracts | One line per contract: path, new/updated, compatible?; shapes live in `docs/contracts/` | — |
| 9 | Component detail | Per touched component: ports/adapters, migrations, screens, config — the "how" decided | — |
| 10 | Error handling & resilience | Failure modes → behaviour (should mirror failure scenarios) | — |
| 11 | Privacy & security gate | Each new data item / cleartext field and its justification | — |
| 12 | Testing | Tiers and harness changes; acceptance = the delta scenarios + named manual acceptance steps | — |
| 13 | Open risks & deferred | Each with an owner slice | — |
| 14 | Builder's discretion | What is deliberately left to the implementer | — |
| 15 | Amendments | Dated log of post-approval changes; each bumps Version | — |

### Plan — `docs/plans/YYYY-MM-DD-<change>.md`

Superpowers writing-plans format unchanged (file map, exact signatures, full test code, commands, expected
output, commit points), with three additions at the top:

1. **Pinned inputs** — table of path · Version · commit SHA for the design, each touched capability spec,
   each delta, each contract.
2. **Scenario coverage** — table of `capability / scenario` → task → test (with its `spec:` tag). Every
   scenario in the change's deltas appears.
3. **Living-plan log** — appended during execution: deviations, verified API facts, deferred findings.

### `scripts/specs.py`

| Command | Does | Runs |
|---------|------|------|
| `check` | Format rules: every requirement has a scenario; WHEN/THEN present; delta headings valid; MODIFIED/REMOVED/RENAMED targets exist in the capability spec; design has required sections; budgets warn (not fail) | CI, pre-PR |
| `pins <plan>` | Each pinned file unchanged since its SHA (`git diff --quiet <sha> -- <path>`) | CI, start of each plan task |
| `coverage <change>` | Every scenario in the change's deltas has a test tagged `spec:<capability>/<slug>` in `server/` or `app/` | CI, pre-PR |
| `archive <change>` | Applies deltas to capability specs (add/replace/remove/rename by requirement name), updates "Last changed by", moves the folder to `archive/`; stops with a clear message on any conflict for Claude to resolve | Definition of Done, before squash |

### Review against the spec

`docs/specs/README.md` holds a short **spec review checklist**, and root `CLAUDE.md` tells `/code-review`
to apply it with the design, deltas, and plan as inputs:
- **Spec → plan:** every scenario covered; locked decisions respected; nothing in the plan the spec didn't ask for.
- **Plan → code:** each task's files, signatures, and tests exist; living-plan log explains deviations.
- **Spec → code:** each scenario's test asserts its WHEN/THEN (including failure scenarios); privacy gate holds.

### Workflow & template changes

- **Root `CLAUDE.md`:** layout (§2) updated; §3 says brainstorming writes `docs/specs/changes/<change>/`
  (design + deltas) and writing-plans writes `docs/plans/`, overriding Superpowers defaults; §4 Definition
  of Done adds `specs.py check · coverage · archive`; §5 gates add `check`, `pins`, `coverage` in CI; review
  row points at the spec checklist.
- **`docs/superpowers/`** removed; its index content moves to `docs/specs/README.md` and
  `docs/plans/README.md` (resume instructions included).
- **`docs/contracts/`**: template gains `Version` and `Specified by: <capability>`; contract files are
  drafted during brainstorming and approved with the design. Root `CLAUDE.md` §3.2 "contracts first" moves
  from plan Task 1 to the spec stage; fixtures stay a plan task.
- **Guides:** references to `docs/superpowers/specs` (e.g. app §13.2 design-system spec) point at
  `docs/specs/capabilities/…`; §18 testing sections show the `spec:` tag in Java (`@Tag`) and Swift
  Testing (`.tags` / display name); §23 feature checklists reference deltas and coverage.
- **Templates `README.md`:** tree and steps updated.

## Builder's discretion

- `specs.py` internals (parsing approach, exact messages), as long as commands and rules above hold.
- Exact wording of templates and the review checklist, within the section order and budgets.
- How the `spec:` tag is expressed per test framework, as long as `coverage` can find it with a text search.
- CI wiring example (GitHub Actions snippet) in the README.
