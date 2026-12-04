# Slice 1 hardening — Design

- **Date:** 2026-11-24
- **Status:** Approved 2026-11-24
- **Builds on:** `docs/design/2026-11-02-keel-framework-design.md` and branch `feature/slice-0-1` (unreleased)
- **Inputs:** two independent reviews of `03447b3..2e81674` on 2026-11-24 — a correctness review and a benchmark
  against Superpowers 7.0.0. Finding IDs below: `R#` = correctness review, `B-C#` / `B-I#` = benchmark
  Critical / Important. Every finding is restated with its reproduction and expected behaviour in **Appendix A**.

## Why

Both reviews said "not ready": Keel's tools mostly work, but some gates pass when they should fail (an empty
architecture check, CI that skips coverage), the workflow can be bypassed wherever a Superpowers skill points
elsewhere, the skills don't meet Superpowers' authoring and testing standard, and the git history isn't fit to
publish. Keel's value is that the workflow holds; this slice makes that true and provable before it goes public.

## Goals

1. **Gates are true.** Every gate Keel ships fails when it should, proven by a test that plants the violation.
2. **The workflow holds.** Three lanes — slice, quick change, no behaviour change — each run as an opinionated
   sequence of steps. Claude never skips, reorders or shortcuts a step on its own, including when a Superpowers
   skill says to go elsewhere. A step is skipped only when the user actively asks to do something different, says
   what instead, and confirms the override of that named step.
3. **The skills meet the Superpowers standard** for descriptions, structure, and evidence that they work.
4. **The public release is clean:** no private material in history, correct attribution, community docs, a real
   `stable` channel.
5. **Proof before publishing:** a sample-project acceptance run of all three lanes, with recorded evidence.

## Non-goals

- New stack plugins (iOS, Postgres, Kafka, Keycloak, OTel) — Slices 2–3.
- Cross-tool support — "Later" in the framework design.
- Migrating the author's reference app — the reference-app proof milestone, after Slice 3 (added to the roadmap by this slice).
- Windows support for hooks.

## Anti-goals

| Failure | Guardrail |
|---------|-----------|
| A green build that checks nothing | Every gate has a planted-violation test (see Testing) |
| Docs claiming more than is enforced | One enforcement table in `workflow.md`, generated or tested against the hooks and CI |
| Friction: asking permission for the normal path | Steps run in sequence by default; questions only for lane confirmation, the isolation preference, approvals, and overrides |
| An override that silently loosens future work | Overrides are per step, per change, recorded, never persisted as preferences |

## Decisions — yours

| Decision | Choice |
|----------|--------|
| Enforcement model | Opinionated defaults executed in sequence; leaving the path needs the user to ask, explain, and confirm the specific step |
| Lanes | Three, each with its own enforced sequence: slice, quick change, no behaviour change |
| Documentation | The three lanes are documented in `workflow.md` and every place the workflow is described |
| Publishing | Public after this slice and the sample-project acceptance pass |
| Backstop strength | Resist deliberate bypass, not just mistakes: only the user can record an override, and gates recompute facts instead of trusting flags |
| Proof at scale | A reference-app proof milestone after the stack slices: migrate the author's reference app, run a slice with recorded evidence, independent review |

## Decisions — my calls (check these)

| Decision | Choice | Alternative considered | Why |
|----------|--------|------------------------|-----|
| Lane choice | Claude proposes the lane and the user confirms once at the start; moving **up** a lane is automatic when work grows; moving **down** is an override | Classifier or no confirmation | Matches "opinionated default + user confirms departures" |
| Override protocol | Claude names the step and asks; the **user** records it by typing `! keel override <step> "<reason>"`. A PreToolUse hook denies `keel override` (and writes to `.keel/overrides/`) from Claude's own Bash, Edit and Write calls. Records go to `.keel/overrides/<branch-slug>.md` (committed) and the daily log; the PR body lists them | Claude runs the command after asking | User decision: resist deliberate bypass |
| Hard backstops | A `keel gate <lane>` command used by (a) a PreToolUse hook on `Bash` commands matching `git merge`, `git push`, `gh pr create`/`merge` and (b) CI; it fails unless each required step's evidence exists or an override for it is recorded | Prose only | Prose is what the reviews showed can be bypassed |
| Step evidence | `.keel/evidence/<branch-slug>.json` holds only what can't be recomputed: the lane and each reviewer's verdict with the reviewed SHA. Everything else (spec check, pins, coverage, archive state, spec/contract diff, post-review commit paths) is recomputed by `keel gate` from git every run | Trust recorded flags | User decision: facts are recomputed, not taken from flags |
| Superpowers exits | Root `CLAUDE.md` workflow block names each Superpowers exit and its Keel replacement (brainstorming's write-up → `change-spec`; "invoke writing-plans and no other skill" → `change-spec` first; SDD / executing-plans "finish" → `definition-of-done`); Superpowers treats project instructions as overriding its skills | Fork Superpowers | Layering, not forking, per the framework design |
| Review loop | Review → fix (test-first) → scoped re-review, up to 5 rounds as in SDD → adjudication by the user; archive happens **after** review | Single pass | Mirrors SDD; archive can't be undone |
| Builder check | `change-spec` runs Superpowers' builder check on `design.md` + deltas before asking for approval | Drop it | Benchmark B-I6 |
| No-behaviour-change lane | New skill `keel-core:no-behaviour-change`; gate checks the diff touches no capability spec or contract | Route to Superpowers TDD only | Needs its own enforced sequence |
| Session memory | Snapshot per branch: `.keel/memory/current/<branch-slug>.md` (committed, one file per branch → no merge conflicts); restore reads the current branch's snapshot and lists other branches' active snapshots via `git show`; daily logs stay `merge=union` | Uncommitted per-worktree state | Keeps the user's "committed and recoverable" decision and removes the conflicts (R7, B-I10) |
| CI logic | Move the workflow's shell into `keel-specs ci --event <pr\|push> --base <sha> --head <sha>` (Python, testable); the YAML only resolves refs (default branch from `github.event.repository.default_branch`, `github.event.before`, all-zero first push) and calls it | Fix the bash | Tested Python instead of untested shell (R2–R4, R12) |
| Upgrade delivery | Everything Keel may need to change later lives in marker blocks or in Keel's own `bin/` (called from the project); `.keel/blocks.json` records block ids Keel has delivered, so a new block is added and a removed one is reported | Overwrite files | R6 — fixes must reach existing projects |
| Coverage | Tags count only in test source sets, as real annotations on non-comment lines (`@Tag("spec:…")`, Swift test names/display names); optional `--junit <dir>` requires the tagged test to have run and passed | Text search | R9, B-I8 |
| Capability guard | Resolve the project from the target file; also deny when any other local branch has an active delta for that capability (`git for-each-ref` + `git ls-tree`) | Current-branch only | R8, B-I7 |
| Public history | Publish from a fresh orphan history: one commit, noreply author; the private-name check moves to an untracked local pre-publish script | Rewrite existing history | Simplest way to guarantee nothing private is reachable (B-C5) |
| Internal docs | Keep the framework design, this design, plans and spike results (already generalised); drop the review guide | Remove all internal docs | Design history is useful to readers and contributors |
| Superpowers dependency | Pin a tested range (`>=7.0.0 <8`) and add a compatibility test that checks the exact Superpowers phrases and paths Keel relies on | Unpinned | B-I11 |
| Evals | `claude plugin eval` cases for skill triggering and pressure scenarios, run locally and before moving `stable` (not on every CI push, because they need a model) | Every CI run | Cost and nondeterminism |

## Lanes, steps and enforcement

Step ids are shared by skills, docs, evidence and `keel gate`. **Gate** = `keel gate` (and CI) fails without evidence or
a recorded override; **Skill** = the skill requires it, reviewers check it, no tool blocks it.

| Lane | Steps in order (id) | Gate checks |
|------|---------------------|-------------|
| Slice | `brainstorm` → `spec` (change folder, deltas, contracts, builder check, `check`) → `plan` (with pins) → `build` (TDD per task, per-task review) → `review` (code review + spec reviewer + stack reviewer) → `fix` (re-review loop) → `dod` → `archive` → `finish` | `spec` (change folder existed on the branch), `plan` file + pins pass, `coverage` for the change, `review` verdicts = approve for all three at a SHA, `archive` (folder in `archive/`, living specs updated), commits after the reviewed SHA touch only archive, spec, memory, evidence or ledger paths |
| Quick change | `lane` → `spec` (living spec + contracts edited, `check`) → `test-first` → `build` → `gate` (component check + `coverage --since`) → `commit` → `review` → `fix` → `dod` → `finish` | `check`, `coverage --since`, `review` verdicts at a SHA, same post-review rule |
| No behaviour change | `lane` → `test-first` (regression test for a bug fix; for a refactor, suite green before and after) → `build` → `gate` (component check) → `commit` → `review` (code review + stack reviewer; spec reviewer not needed) → `fix` → `finish` | diff touches no capability spec or contract, `review` verdicts at a SHA, same post-review rule |

TDD order and per-task reviews are **Skill** steps in every lane; they are checked by reviewers, not blocked by tools.

**Evidence and lane in CI (my call):** evidence is keyed by branch name in `.keel/evidence/<branch-slug>.json` and
holds the lane. CI reads the lane from it. A PR with no evidence fails with a message naming the lane skills, except
authors in a configurable bot list (default: `dependabot[bot]`, `renovate[bot]`), whose PRs must satisfy the
no-behaviour-change diff rule. On push to the default branch, CI runs the same gate on the pushed range.

**Local backstop scope (my call):** the Bash PreToolUse hook gates only pushes to and merges into the default branch,
`gh pr create` and `gh pr merge`. Pushing a feature branch and merging `main` into a feature branch stay free. The
local-merge option in `superpowers:finishing-a-development-branch` is a merge into the default branch, so it is gated.

**Release home (answered):** the existing repo becomes the public `AlexanderDavies/keel`; development continues there.
The fresh history is a one-time step. The plan stops at a ready, verified tree: creating the GitHub repo, pushing and
tagging happen only after the user's explicit approval.

## Workstreams

### A. Gates are true

| Item | Done when |
|------|-----------|
| ArchUnit `1.4.1`; domain rule without `allowEmptyShould`; an "imported classes > 0" assertion | Planted `@Component` in `domain/` fails `./gradlew check` (R1) |
| `keel-specs ci` replaces workflow shell; YAML resolves refs only | Fixture repos for PR, push, first push, `master` default, archived change, `.gitkeep` all behave (R2–R4, R12) |
| `dev.sh` works on bash 3.2 with no components; compose failures fail | Fixture test (R5) |
| Upgrade delivers CI, `dev.sh`, new blocks; component staleness shown at session start | Upgrade fixture with changed templates (R6) |
| Coverage counts only real, executed tests | Comment, `notes.txt`, disabled test, commented tag no longer pass (R9) |
| Name validation: app name, base package (identifiers, reserved words), component name (supported stacks only, no paths) | Invalid names rejected before writing (R10, R11) |
| Minors: corrupt settings, non-UTF-8 specs, memory value newlines, reminder once until checkpoint, digest only in Keel projects, Dockerfile single jar, `.gitignore` `.worktrees/`, preference precedence by timestamp, symbolic pin refs rejected, `SHALL` text changes count for `--since`, pin Version checked | One test each (R minors, B minors) |

### B. The workflow holds

| Item | Done when |
|------|-----------|
| Three lane skills with fixed step lists and step ids: `change-spec` (slice entry), `quick-change`, `no-behaviour-change` | Each lists steps in order; docs match (test compares) |
| Lane confirmation and move-up rule in each lane skill and routing | — |
| Override protocol + `keel override` + `.keel/overrides/` | Recorded override lets `keel gate` pass for that step only |
| `keel gate <lane>` + Bash PreToolUse backstop + CI step | Merge/PR without archive, coverage or review evidence is blocked; with a recorded override it passes |
| Superpowers exit overrides in root `CLAUDE.md` | Compatibility test confirms the phrases still exist in the pinned Superpowers |
| Explicit commit steps before review and after archive; review refuses an empty range or dirty tree | B-C2 |
| Review loop and order (review → fix → re-review → archive) | B-I4 |
| Builder check in `change-spec` | B-I6 |
| SDD ledger rulings copied to the plan's living-plan log before the workspace is deleted | B-I5 |
| Implementer agent: Superpowers status protocol (DONE / DONE_WITH_CONCERNS / BLOCKED / NEEDS_CONTEXT), self-review, escalation, evidence format, tool restriction, no subagents; plans tell SDD to use it in place of `general-purpose` | B-I1, B-I2 |
| Per-task review gets stack rules (stack reviewer per task, or stack rules passed as Global Constraints) | B-I3 |
| Per-branch memory snapshots | R7, B-I10 |
| Capability guard across branches | R8, B-I7 |

### C. Superpowers skill standard

| Item | Done when |
|------|-----------|
| All skill and agent descriptions rewritten as triggers ("Use when …"), no workflow summaries | Layout test enforces the pattern (B-C4) |
| Workflow skills gain Overview, When to use, Red flags / rationalizations sections | — |
| Trigger evals and pressure scenarios for `change-spec`, `plan-inputs`, `quick-change`, `no-behaviour-change`, `definition-of-done`, implementer dispatch, override protocol | Baseline failure recorded without the skill, pass with it (B-C3) |
| Enforcement table in `workflow.md`: what hooks/CI enforce vs what skills request | Docs claim nothing stronger (B-I9) |
| Superpowers version pin + compatibility test | B-I11 |

### D. Public release

| Item | Done when |
|------|-----------|
| Fresh orphan history, noreply author; local untracked pre-publish check for private names and paths | Check passes on the release tree (B-C5) |
| `THIRD_PARTY_NOTICES`: Superpowers (MIT, adapted reviewer/plan wording), OpenSpec conventions, Checkstyle config, Gradle wrapper | B-I13 |
| `CONTRIBUTING`, `SECURITY` (what each hook does and runs), `CODE_OF_CONDUCT`, issue and PR templates | B-I14 |
| `keel_repo` default overridable (env var / `--keel-repo`), forks documented; CI clone can pin a tag or SHA | B-I12 |
| Remove the review guide from the tree | — |

### E. Proof, review, release

1. Sample-project acceptance in `~/Workspace/keel-sample`: one slice, one quick change, one no-behaviour-change, one
   confirmed override, a session ended mid-slice and resumed, enable → reload → scaffold, guidance logs, gates.
   Evidence recorded in `docs/history/<date>-slice-1-acceptance.md`.
2. Fresh whole-branch review (correctness + Superpowers benchmark again).
3. User's local review.
4. Fresh public repo, tag `v0.1.0`, `stable`.
5. Roadmap: add the reference-app proof milestone after Slice 3.

## Testing

- Python unit tests for every tool change; mutation-checked for gates.
- Fixture-repo tests for `keel-specs ci`, `keel gate`, upgrade delivery and `dev.sh`.
- An end-to-end test that scaffolds a server, plants a domain violation and asserts `./gradlew check` fails (run in
  Keel's CI job with Java 25).
- `claude plugin eval` trigger and pressure cases, run before `stable` moves.

## Open risks

| Risk | Mitigation |
|------|------------|
| Review verdicts come from agents, so a gate proves a review ran at a SHA, not that it was good | Reviewer independence (fixed brief, read-only tools) and the user's own review before release |
| The Bash PreToolUse backstop matches git commands heuristically | CI runs the same `keel gate`, so a missed local match is still caught at merge |
| Evals are nondeterministic and cost model time | Run several attempts; release checklist, not per-push CI |
| A future Superpowers release changes wording Keel overrides | Version pin + compatibility test |
| Per-branch snapshots accumulate | `definition-of-done` deletes the branch's snapshot after merge |

## Builder's discretion

- Exact file formats of `.keel/evidence/` and `.keel/overrides/`, within "readable, committed, parsed by `keel gate`".
- Step ids naming, as long as docs, skills and gates use the same ids.
- How evals are organised under `tests/evals/`.
- Whether the per-task stack review uses the stack reviewer or Global Constraints, whichever evals show works.

## Appendix A — review findings

### Correctness review (R)

| ID | Finding | Reproduction | Expected after fix |
|----|---------|--------------|--------------------|
| R1 | ArchUnit 1.3.0 can't read Java 25 classes; `allowEmptyShould(true)` hides it | `@Component` class in `domain/` → `./gradlew check` exit 0; test XML: "Unsupported class file major version 69" | check fails on `domainIsIsolated` |
| R2 | CI coverage loop exits early under `bash -e` when no active changes remain | archive a change whose MODIFIED requirement lacks a test → CI step exits 0 | CI fails |
| R3 | `.gitkeep` treated as an archived change name | first PR adding scaffold + covered change → "no active change '.gitkeep'" | passes |
| R4 | CI assumes `main`; push to the default branch compares it with itself | `master` repo or direct push with an untested scenario → exit 0; `git merge-base HEAD main` fatal | default branch resolved; push range checked; all-zero first push handled |
| R5 | `dev.sh` fails on bash 3.2 with no components; compose failure reported as success | `./dev.sh up` → "COMPONENTS[@]: unbound variable" | works; a failed compose exits non-zero |
| R6 | `keel upgrade` can't change CI, `dev.sh` or settings; new blocks reported as user-removed; component blocks not checked at session start | change templates, run upgrade → no change | fixes reach existing projects |
| R7 | `current.md` conflicts when two branches checkpoint; conflict markers injected into context | checkpoint on two branches, merge | no conflict; conflicted content never restored |
| R8 | Capability guard resolves the project from cwd | edit a guarded spec in a sibling worktree from the main checkout → allowed | denied |
| R9 | Coverage is a text search | comment in `src/main`, commented `@Tag`, `@Disabled` test, `server/notes.txt` each pass | none pass |
| R10 | `add-component` ignores the component name; path names escape | `add-component api` → CI/dev/rules say `server`; `../escaped` writes outside | only supported names; no escape |
| R11 | Invalid app names and packages accepted | `--name 3d-print`, `--base-pkg com.acme.class`, `--name a/b` | rejected before writing |
| R12 | Generated CI and `dev.sh` untested | 6 of 14 mutants survive | fixture tests kill them |
| R13 | Keel repo and `stable` don't exist | install steps fail | created at release |

**R minors:**
- Stale local git config beats a newer committed isolation choice. Fix: compare timestamps.
- A pin to a file absent at the pinned commit passes, and symbolic pins (`HEAD`) never drift. Fix: fail both.
- Changing `SHALL` to `SHALL NOT` with unchanged scenarios passes `--since`. Fix: requirement text changes count.
- Capability or scenario names that can never be covered pass `check`. Fix: kebab-case only, and fail on an empty slug.
- A non-UTF-8 spec gives a traceback, and the Stop gate passes. Fix: a clear error, and the gate fails.
- Corrupt settings give a raw `JSONDecodeError`. Fix: a `ScaffoldError` naming the file.
- Multi-line checkpoint values forge snapshot fields. Fix: escape or reject them.
- The Stop reminder repeats every 15 edits. Fix: once until the next checkpoint.
- The digest fires for any `/server/` path. Fix: only inside a Keel project.
- `COPY *.jar` meets two jars. Fix: disable the plain jar.
- `.gitignore` lacks `.worktrees/`.
- Skills checkpoint after committing, leaving the tree dirty. Fix: checkpoint before commit.

### Superpowers benchmark (B)

| ID | Finding | Expected after fix |
|----|---------|--------------------|
| B-C1 | Brainstorming ("invoke writing-plans and no other skill") and SDD / executing-plans (straight to finishing) route around `change-spec` and `definition-of-done`; an unarchived slice passes CI | Explicit overrides in root `CLAUDE.md`; gate blocks merge or PR without archive |
| B-C2 | DoD and quick-change never commit, so reviewers get an empty range and the archive isn't in the PR | Commit steps; review refuses an empty range or dirty tree |
| B-C3 | No skill was pressure-tested (writing-skills Iron Law); trigger evals required by Keel's own design are absent | Baseline-fail / with-skill-pass evals for the listed skills |
| B-C4 | 0/24 descriptions are trigger-only; many summarise workflow | All "Use when …", enforced by test |
| B-C5 | Private names, home paths, Gmail author in history; denylist in the tree | Fresh history; private check outside the repo |
| B-I1 | SDD template dispatches `general-purpose`, so the stack implementer may never run | Plans and root `CLAUDE.md` require the stack implementer; eval asserts the agent type |
| B-I2 | Implementer lacks the status protocol, self-review, escalation, evidence, tool limits | Contract built into the agent |
| B-I3 | Per-task reviewer gets no stack rules | Stack reviewer per task, or stack rules as Global Constraints |
| B-I4 | No fix and re-review loop; archive before review | Review → fix → re-review (≤5) → archive |
| B-I5 | SDD deletes its ledger before DoD can copy rulings | Copy rulings to the living-plan log first |
| B-I6 | Brainstorming's builder check dropped | Run in `change-spec` |
| B-I7 | Guard misses edits from `main` while the slice is on another branch | Cross-branch check |
| B-I8 | Coverage not proof | As R9, plus JUnit option |
| B-I9 | Docs overclaim ("hooks block", "build fails on TDD gaps, dependency and secret scans", "merge needs both", layer 3 "guaranteed") | Claims match the enforcement table |
| B-I10 | Checkpoints not visible across worktrees; merge conflicts | Per-branch snapshots |
| B-I11 | Superpowers unpinned | Range pin + compatibility test |
| B-I12 | Hard-coded repo, no `stable`, mutable CI source | Overridable repo; tag or SHA pin option |
| B-I13 | No third-party notices | `THIRD_PARTY_NOTICES` |
| B-I14 | No contributing, security, conduct, templates | Added |

**B minors:**
- The implementer preloads about 10k tokens of skills. Fix: preload only the core skills and leave the rest to path loading.
- Pin `Version` is never checked.
- `requesting-code-review` needs a description that DoD forbids. Fix: pass the spec and plan paths as the description.
- The design names `plan-reviewer` and "spec-review", which don't exist. Fix: align the names.
- A failing pin says "stop" without naming an SDD stop condition. Fix: name it as "plan so broken that every path forward is a guess".
- Hooks need `python3`. Fix: document it.
