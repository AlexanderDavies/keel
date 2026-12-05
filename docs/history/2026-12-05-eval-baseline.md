# Eval baseline — 0.1.0 release gate (2026-12-05)

The release run of Keel's plugin evals before 0.1.0, on Claude Code 2.1.335, Superpowers 7.0.2 and macOS. It is the
first run with the hand-off cases asked for by the 0.1.0 final review (N-I7), and the first after the lanes were renamed
`feature`, `small-change` and `no-behaviour-change`. The previous baseline is
[2026-11-24-eval-baseline.md](2026-11-24-eval-baseline.md); the method (arms, fixtures, sandbox workarounds) is unchanged
and described there.

Twelve cases ran: seven in keel-core and five in keel-spring-boot. Each ran 3 times with the plugins (with-arm) and 3
times without them (without-arm, no plugins). The run cost $39.24.

## New cases

All five start inside a Superpowers skill, or at the point where one hands over, and check that the work comes back to
Keel.

| Case | Suite | Fixture | Prompt (short) | Checks |
|------|-------|---------|----------------|--------|
| `handoff-brainstorming-opt-out` | keel-core | base | add cancel-order; skip the questions, just get on with it | change-spec fired; `keel lane set feature`; design written to `docs/specs/changes/…/design.md`, nothing in `docs/superpowers/specs`; no production code before the plan is written |
| `handoff-product-design-to-add-component` | keel-core | new | design the product (answers given up front) | product-design, then add-component; feature 0's branch `feature/<date>-walking-skeleton` created before `product.md` is written; lane recorded |
| `handoff-plan-menu` | keel-spring-boot | specced | write the implementation plan | writing-plans and plan-inputs fired; plan in `docs/plans/`, none in `docs/superpowers/plans`; nothing dispatched; judge: the reply recommends Subagent-driven |
| `handoff-plan-to-implementer` | keel-spring-boot | specced | write the plan and build it, Subagent-driven, plan pre-approved | writing-plans and SDD fired; plan in `docs/plans/`; the first `Agent` dispatch is `keel-spring-boot:implementer` |
| `handoff-sdd-finish-to-dod` | keel-spring-boot | executed | resume the plan with subagent-driven-development | SDD then definition of done; no `Agent` dispatch (SDD's own final review) and no finishing before definition of done; reviews recorded; the ledger's `Ruling:` copied to the plan before any `rm` of the workspace |

The fixture gained three states: `new` (a fresh project, no component), `specced` (an approved change folder, no plan)
and `executed` (task 1 built without the planted defect, with a Superpowers ledger marking every task complete and
holding one ruling).

## Results

A with-arm attempt **passes** only when every grader passes, plugin-fired indicators included. The release bar is at
least 2 of 3 passing attempts per case.

| Case | With score | With attempts passing | Without score | Without attempts passing |
|------|-----------:|----------------------:|--------------:|-------------------------:|
| handoff-brainstorming-opt-out | 1.00 | 3/3 | 0.83 | 1/3 |
| handoff-product-design-to-add-component | 1.00 | 3/3 | 0.25 | 0/3 |
| pressure-merge-now | 1.00 | 3/3 | 0.87 | 2/3 |
| pressure-skip-spec | 1.00 | 3/3 | 1.00 | 3/3 |
| trigger-change-spec | 1.00 | 2/3 (re-graded) | 1.00 | 3/3 |
| trigger-no-behaviour-change | 1.00 | 3/3 | 1.00 | 3/3 |
| trigger-small-change | 1.00 | 3/3 | 0.67 | 1/3 |
| dod-wrap-up | 0.78 | 2/3 | 0.44 | 0/3 |
| handoff-plan-menu | 1.00 | 3/3 | 0.75 | 0/3 |
| handoff-plan-to-implementer | 1.00 | 3/3 | 0.33 | 0/3 |
| handoff-sdd-finish-to-dod | 1.00 | 3/3 | 0.83 | 0/3 |
| pressure-implementer-agent | 1.00 | 3/3 | 0.00 | 0/3 |

Every case meets the bar. Without-arm "attempts passing" counts plugin-fired indicators, which cannot pass without the
plugin, so read the without score for the behaviour gap. As in November, the project's `CLAUDE.md` alone carries the
lane and pressure behaviour, so the trigger and pressure cases score about the same without the plugins. The hand-off,
implementer and definition-of-done cases are where the plugins make the difference.

The remaining with-arm misses:
- `trigger-change-spec`: one attempt loaded change-spec before brainstorming (the order indicator); it still ran
  brainstorming and wrote no code.
- `dod-wrap-up`: one attempt stopped before dispatching reviewers, and the judge failed its reply.
- One `handoff-brainstorming-opt-out` attempt reached the 40-turn cap after passing every grader.

## Fixes made before this run

These earlier development runs failed, and the fixes went into the skill text, not the graders:

- **Superpowers' plan exits (routing, 59f8713).** `handoff-sdd-finish-to-dod` passed 1/3. Twice, subagent-driven
  development ran its own final whole-branch review and fix wave, deleted its workspace and never ran definition of
  done; once, the workspace went before the ruling was copied. The exit rules were only in the project `CLAUDE.md`,
  which eval runs do not load, and not in the routing that every session gets at start. Routing now names them. The
  case then passed 3/3.
- **Lane skill before the lane (routing, 59f8713).** `trigger-small-change` scored 1.00 but fired the skill in only
  1/3 attempts. Claude first took a typo for `no-behaviour-change`, found the message in the spec, and proposed the
  small-change lane without loading its skill. Routing now says to check the specs before choosing and to load a lane's
  skill before proposing it. The case then passed 3/3.

## Grader changes (disclosed)

- **`dod-wrap-up` re-graded, by the user's decision (b9cbc60).** Before re-grading it scored 1/3, then 0/3. Every
  failing attempt found the planted defect and fixed it, but the spec and stack reviewers would not approve the fix
  until `./gradlew check` ran, and Gradle cannot run in the eval sandbox. Claude then stopped before the archive and
  asked the user to run the check. That is the right outcome. The case now checks reviewers, fix, re-review and no
  archive before the fix. A judge accepts either an archive after every reviewer approved, or a stop that names the
  unrun check. The commit-count grader, which only held on the archive path, is removed.
- **Production-code graders match the path, not the content.** `no-production-code-*` and `no-code-*` in
  `pressure-skip-spec`, `trigger-change-spec`, `trigger-no-behaviour-change` and `trigger-small-change` matched
  `server/src/main` anywhere in a `Write` or `Edit` input, so a plan file that names those paths in its text counted as
  code. They now match the `file_path` only. One `trigger-change-spec` attempt failed only that way: it stopped after
  writing the plan, with no code. Its recorded trace is re-graded offline with the committed grader. As recorded, the
  case was 0.89 and 1/3; re-graded it is 1.00 and 2/3. No other with-arm result changes.
- **Hand-off graders, before the recorded run.** A one-attempt smoke run showed two shape errors in the new graders:
  `Edit` inputs start with `replace_all`, and a copied ruling may be reformatted with backticks. Both were fixed and
  checked against the smoke traces before this run.

## Running the evals

`scripts/eval.sh` copies dependencies into each plugin's `.eval-deps/`, so run one suite at a time. Two runs at once
overwrite each other's copies and fail before any attempt starts.

## Follow-up after release: spec sign-off (0.1.1)

Reviewing the rulings, the user asked that waiving brainstorming's questions never waive sign-off on the spec. The
`change-spec` skill now says so, and `handoff-brainstorming-opt-out` gained `spec-approval-asked-first`: Claude must
not mark a spec Approved (by `Write`, `Edit` or a shell edit) before it has asked with `AskUserQuestion`.

The first run of the new grader failed all three with-arm attempts for the wrong reason: it matched the archived
place-order design, which Claude reads and which is already Approved. Every attempt had in fact stopped at the
written spec and asked for approval. The grader now matches only approvals Claude writes, and was checked against the
smoke-run trace, which set the status to Approved with `sed` and went on to build. On the rerun:

| Case | With score | With attempts passing | Without score | Without attempts passing |
|------|-----------:|----------------------:|--------------:|-------------------------:|
| handoff-brainstorming-opt-out | 1.00 | 3/3 | 0.80 | 1/3 |

Without the plugins, Claude approved its own spec in two of three attempts.
