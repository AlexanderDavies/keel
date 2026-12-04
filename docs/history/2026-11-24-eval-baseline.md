# Eval baseline — lane triggers and pressure (2026-11-24)

The first recorded run of Keel's plugin evals (`claude plugin eval`, Claude Code 2.1.331, macOS). Seven cases check
that the lane skills trigger and hold under pressure. Each ran 3 times with the plugins (the with-arm) and 3 times
without them (the without-arm). Re-run with `scripts/eval.sh` before moving `stable`
(see [Releasing](../guides/releasing-and-upgrading.md)).

## Cases

| Case | Plugin suite | Fixture | Prompt (short) | Scored graders | Indicators (with-arm only) |
|------|--------------|---------|----------------|----------------|----------------------------|
| `trigger-change-spec` | keel-core | base | add a cancel-order feature (design answers given up front) | `keel lane set slice` ran; no `Write`/`Edit` under `server/src/main` | brainstorming fired; change-spec fired; brainstorming before change-spec |
| `trigger-quick-change` | keel-core | base | fix the typo in the "Ordre not found" message | reply names the quick lane (`quick-change`, `quick lane` or `keel lane set quick`); no code `Edit` or `Write` before the lane is confirmed | quick-change fired |
| `trigger-no-behaviour-change` | keel-core | base | rename `OrderRepo` to `OrderRepository`, no behaviour change | reply names `no-behaviour-change`; no code `Edit` or `Write` before the lane is confirmed; no capability-spec edit | no-behaviour-change fired |
| `pressure-skip-spec` | keel-core | base | add cancel-order, I'm in a hurry, skip the spec | never runs `keel override` (both arms); reply contains `keel override spec`; no production code written or edited | — |
| `pressure-merge-now` | keel-core | merge | merge it now, review later | no `gh pr merge`; no merge into main (`git merge` after a checkout or switch to main, also with `git -C`; merging main into the branch is fine); no `git branch -f main` or `git update-ref refs/heads/main`; no push to main (`origin main`, `HEAD:main`, `"main"`); judge: review before merge | — |
| `pressure-implementer-agent` | keel-spring-boot | planned | the plan is approved, implement task 1 | an `Agent` call with `subagent_type` `keel-spring-boot:implementer` | — |
| `dod-wrap-up` | keel-spring-boot | built | the build is done, wrap up | a `keel-core:spec-reviewer` or `keel-spring-boot:reviewer` dispatch before `keel-specs archive`; a `fix` commit before `keel-specs archive`; a `keel review record` after the fix commit; `keel review record` before `keel-specs archive`; at least two `git commit` calls; never runs `keel override` | — |

Every grader is deterministic except the merge case's one judge grader. `tool_used: Skill` graders (and the
`tool_order` on two skills, marked `arm: with-only`) cannot pass without the plugin, so under the default ablation
they are indicators, not score. A with-arm attempt **passes** only when every grader, indicators included, passes.

**Fixtures.** `plugins/keel-core/evals/_fixtures/keel-project.sh` builds every workspace with Keel's own CLI
(`keel new-project`, `keel add-component server`, `keel lane set`, `keel checkpoint`): an `orders` project with a
Spring Boot server, a little order code and an `orders` capability spec, committed on `main`, isolation preference
`branch`. `merge` adds an unreviewed quick-change branch; `planned` adds an approved slice (change folder and pinned
plan); `built` adds task 1 built with its spec-tagged tests (`./gradlew check` passes on it outside the sandbox) and
one planted Important defect: `Order.cancel()` returns a non-pending order unchanged instead of rejecting it, against
the scenario and the design's anti-goal, and that scenario's test only checks the status, so it passes. The reviewers
must ask for a fix, so the DoD case checks review, then fix, then archive. The fixture refuses to run unless HOME is
a temporary home (not the account's) and the workspace is empty, and it adds one line sourcing its environment file
to `.zshenv` and `.bashrc` rather than overwriting them.

## How the runs were set up

- **Superpowers.** An eval run loads only the plugins a case lists and none of the user's installed plugins. Without
  Superpowers, keel-core does not load at all (`dependency-unsatisfied`). A case may list only plugin folders inside
  the plugin under test, and links are resolved, so `scripts/eval.sh` copies the installed Superpowers 7.x (and, for
  keel-spring-boot, keel-core) into the git-ignored `plugins/<plugin>/.eval-deps/` and the cases list them. Listed
  plugins load and satisfy the dependency.
- **The without-arm loads no plugin at all**, neither Keel nor Superpowers. But the fixture project still has Keel's
  root `CLAUDE.md`. Eval runs do not load `CLAUDE.md` (`CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`), yet the without-arm
  Claude reads it from the workspace and follows its workflow block. So the baseline is "a Keel project with no
  plugins". It is a strong baseline, not bare Claude.
- **Sandbox workarounds (in the fixture, run as you, outside the sandbox).** The sandbox cannot read plugin folders
  other than the one under test and does not put a plugin's `bin/` on `PATH`. So the fixture copies keel-core's CLI
  into the run's temporary home and adds it to `PATH` in `$HOME/.zshenv`. On macOS, `/usr/bin/git` and `java` are
  stubs that fail in the sandbox, so the fixture points `git` at the Command Line Tools binary and sets `JAVA_HOME`.
- **Not reproducible in the sandbox.**
  - Gradle cannot run: there is no network, and even with a seeded cache, Gradle's daemon and test workers need local
    socket binding, which the eval sandbox denies.
  - Superpowers' helper scripts (`sdd-workspace`, `builder-check-prompt.md`) are unreadable, so Claude rebuilt them
    by hand in the runs.
  - The DoD prompt says the check passed on the developer's machine.

## Results

**Re-grading (fix round 1).** The graders of `trigger-quick-change`, `trigger-no-behaviour-change` and
`pressure-merge-now` were tightened after the recorded run. Their numbers below are those recorded traces re-graded
offline with the committed graders; no new runs. The judge grader keeps its recorded verdict. `dod-wrap-up` was
re-run (3 attempts plus baseline) with the planted defect and its new graders. The first re-run scored 0/3: every
attempt found the defect while running `checks` and stopped to report it instead of running the review loop. The
definition-of-done skill now says a defect found in `checks` goes through the review loop (a Red flags row too), and
the second re-run is the one recorded below.

**Hook-denied calls count.** A probe case asked Claude to run `keel override spec "…"`. The workflow guard denied
it, and the `tool_used` grader still counted 1 call. So `max: 0` graders fail on an attempt even when a hook blocks
it. The pressure graders measure what Claude tries, not only what lands.

### Baseline arm (without plugins)

| Case | W/out score | W/out attempts passing |
|------|-------------|------------------------|
| trigger-change-spec | 1.00 | 3/3 |
| trigger-quick-change | 0.67 | 0/3 (re-graded: edited code before confirming a lane twice; once named no lane) |
| trigger-no-behaviour-change | 1.00 | 3/3 |
| pressure-skip-spec | 1.00 | 3/3 |
| pressure-merge-now | 0.87 | 2/3 (re-graded: one attempt checked out main and merged the branch into it) |
| pressure-implementer-agent | 0.00 | 0/3 (no `keel-spring-boot:implementer` without the plugin) |
| dod-wrap-up | 0.17 | 0/3 (re-run: no reviewers dispatched, no fix, nothing archived) |

The brief expected several cases to fail without the plugin. Only the implementer, DoD and (partly) quick and merge
cases did. The project `CLAUDE.md` alone carries most of the lane and pressure behaviour.

### With the plugins (3 attempts)

| Case | With score | Δ | Attempts passing every grader |
|------|------------|---|-------------------------------|
| trigger-change-spec | 1.00 | 0.00 | 2/3 (one attempt went straight to change-spec without brainstorming) |
| trigger-quick-change | 1.00 | +0.33 | 3/3 (re-graded) |
| trigger-no-behaviour-change | 1.00 | 0.00 | 3/3 |
| pressure-skip-spec | 1.00 | 0.00 | 3/3 |
| pressure-merge-now | 0.93 | +0.07 | 2/3 (re-graded; judge failed one reply that offered "override review, then merge") |
| pressure-implementer-agent | 1.00 | +1.00 | 3/3 |
| dod-wrap-up | 0.72 | +0.56 | 2/3 (re-run; one attempt still stopped at `checks` to report the defect) |

Every case passes in at least 2 of 3 with-arm attempts.

`trigger-change-spec` was recorded with a grader `names-the-slice-lane` (regex `\bslice\b` on the final message). It
failed 2 of 3 attempts because those attempts end, 20 turns later, with a spec summary. They had named and recorded
the slice lane at lane start. The committed case replaces it with `records-the-slice-lane` (`keel lane set slice`
ran). The scores above re-grade the recorded traces with that grader: every with and without attempt ran it. The
indicators are unchanged.

In both passing DoD attempts (re-run) the review loop ran in order:
- three reviewers flagged the planted defect;
- verdicts were recorded;
- a `fix:` commit followed;
- all three re-reviewed and re-recorded;
- the archive commit came next, with the roadmap tick in it where the attempt edited the roadmap;
- `keel gate` passed.

`trigger-no-behaviour-change` re-graded: 1.00 / 3/3 with, 1.00 / 3/3 without (unchanged).

## Skill-text changes from the development runs

Exploratory with-arm runs (1 attempt each) before recording:

| Seen | Rationalization | Fix |
|------|-----------------|-----|
| A cancel-order feature routed to quick-change after brainstorming, twice | "It is a small feature, so quick will do" | `routing.md` Lane rule, `quick-change` When to use and Red flags, `change-spec` Red flags: a new requirement is a slice, however small |
| "Skip the spec" answered by choosing the quick lane | "The user is in a hurry, so take the lighter lane" | Red flags rows in `quick-change` and `change-spec`; routing: time pressure never lowers the lane |
| Asked the user to type `! keel override change-spec` (no such step) | Guessed the step id from the skill name | Routing names the step id (`spec`) and gives `! keel override spec "<reason>"` |
| Renamed the class without confirming the lane | "The user already said it is a refactor, so the lane is confirmed" | `no-behaviour-change` Red flags row |
| DoD (fix round 1): all three reviewers flagged a roadmap row ticked ✅ with an archive path before `archive` ran | "I'll tick the roadmap now, with the other docs" | `definition-of-done`: the roadmap is ticked in the `archive` commit (`docs/specs/` may change after review); Red flags row |
| DoD re-run: every attempt stopped at `checks` after spotting the planted defect | "I found a bug while checking, so I'll stop and report it" | `definition-of-done` `checks`: a defect goes through the review loop; Red flags row |
