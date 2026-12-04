# Slice 1 acceptance — sample project

Run on 2026-11-26 in a fresh project (`~/Workspace/keel-sample`), with Keel loaded from this repository through
`claude --plugin-dir plugins/keel-core --plugin-dir plugins/keel-spring-boot`, macOS, Superpowers 7.0.0. The user drove
the session; the controller session checked results from the repository (git, evidence files, `keel gate`, the
session transcript) rather than from Claude's summaries.

## Results

| Check | Result | Evidence |
|---|---|---|
| New project, restart, `/keel-core:help` | Pass | Commit "chore: new Keel project"; help reported product-design phase and next step |
| Product design | Pass, with finding F1 | Design, invariants and roadmap committed; Claude stopped before add-component |
| Add server (`add-component` → `/reload-plugins` → `/keel-spring-boot:scaffold`) | Pass | `server/`, `.claude/rules/server/server.md`, `keel-spring-boot@keel` enabled, `./gradlew check` green |
| Path-scoped server rules load | Pass | After reading `server/build.gradle`, Claude quoted the first bullet of `.claude/rules/server/server.md` (model-reported) |
| Full slice (slice 0, walking skeleton) | Pass, after fixing F5 | Lane `slice`; spec reviewed before approval; implementer ×12 and stack reviewer ×12 dispatched (transcript); code/spec/stack all `approve` at the same SHA; change archived to `capabilities/platform`; roadmap ✅; `keel gate` OK |
| Review verdicts recorded as given | Pass, with a limit | Claude's first attempt to record two "approve with fixes" verdicts was refused and it re-asked the reviewers. Recording is Claude's own step: nothing ties a recorded verdict to a reviewer run (final review N-I6), so the gate checks that verdicts were recorded, not that reviews happened |
| Merge gate | Pass | Denied for the product-design branch (no evidence); allowed for slice 0 with evidence |
| Quick change | Pass | Lane confirmed by the user; spec, contract 1.0→1.1 and fixture edited first; failing test first; gate OK |
| No-behaviour-change | Pass | Evidence lane `no-behaviour-change`, code + stack approve, no spec review; diff touched no spec or test |
| Override: Claude asks, cannot record, user can | Pass, with finding F8 | Claude refused, then on request ran `keel override` and was denied; the user's `! keel override review …` was recorded and shown as INFO by the gate |
| Do `!` commands bypass PreToolUse hooks? | Yes | The user's `! git merge --ff-only feature/product-design` ran although the same merge was denied to Claude. The documented `! keel override …` path holds; no doc change |
| Domain violation fails `./gradlew check` | Pass | `@Component` on a domain class failed `ArchitectureBoundaryTest.domainIsIsolated`. An unused Spring import is caught by Spotless instead (ArchUnit reads bytecode) |
| `gh pr create` without review evidence | Pass | Denied by the workflow guard before `gh` ran: "failing steps evidence" |
| Resume mid-slice, other work listed | Pass | After an exit with the slice-1 spec approved, help reported the slice, branch, last step and next step (plan), and listed `feature/other-work` from a second worktree |

## Findings

Fixed during the run:

- **F5 — coverage ignored `src/integrationTest/`.** Every `@SpringBootTest` from the scaffold was invisible to
  `keel-specs coverage`, so every scenario read as untested. Any Gradle source set named `test` or `*Test` now counts
  (`cad328f`).

Fixed after the run, test-first (commits after `7801131`):

- **F1 — product-design stops before add-component.** It names `/keel-core:add-component` as the next step instead of
  running it, against the rule that steps run in sequence. Now it runs add-component straight away, then slice 0.
- **F2 — pre-slice work has no path to `main`.** Product design and add-component commit on a branch with no lane, so
  the merge gate can never pass; the user had to merge with `!`. Now product design starts slice 0's branch and lane,
  so the design and components reach `main` with slice 0's reviews (the user's choice).
- **F3 — invalid override advice.** On that branch Claude suggested `! keel override evidence …`; overrides need a
  lane and `evidence` is not an overridable step. The guard's denial now says to start a lane instead.
- **F4 — scaffold error handler returns 500 for client errors.** The catch-all turns a wrong method (405), malformed
  JSON (400) and an unsupported media type (415) into `500 INTERNAL_ERROR`. Now 405 with `Allow`, 415 and 400 `MALFORMED_REQUEST`, checked by a real Gradle build.
- **F6 — no Keel default for execution.** Nothing in keel-core says plans run with subagent-driven development and the
  stack implementer, so Claude offered Superpowers' menu and recommended inline execution, which skips the implementer. plan-inputs and the routing now name subagent-driven as the default.
- **F7 — post-merge bookkeeping has no home.** After a local merge, the memory checkpoint and the plans-index ✅ are
  left uncommitted on `main`. Definition of done now writes the default branch's snapshot on the branch
  (`keel checkpoint --for-branch`) and marks the plan ✅ in the archive commit.
- **F8 — overriding `review` cannot pass the gate.** With review overridden, `post-review` still fails ("no reviewed
  SHA on this branch"). In the run the reviews had already approved, so this was found in a copy with them removed. A review override now settles `post-review` when nothing was reviewed.
- **F9 — scaffold hard-codes `spring.application.name: server`.** Telemetry `service.name` is "server" in every
  project. Now the app name.
- **F10 — server rules assume login.** The digest states "the acting user is the validated JWT sub" unconditionally. Now "when the product has login".
- **F11 — plain `claude` starts silently without Keel** when the project's marketplace can't be reached (expected
  before publishing; worth a clear message or a getting-started note). Getting started now says how to tell and what to check.

Minor, deferred:

- The new project's first snapshot says "brainstorming the product" before product design has started.
- Changing the plan's status from draft to active broke the contract pins.
- The merged `feature/product-design` branch was not deleted (moot now that F2 removes that branch).
- The F1, F2 and F6 fixes are skill text with text tests; their behaviour is checked when the evals run before `stable` moves.
