---
name: change-spec
description: Use when starting a feature in a Keel project, meaning new or changed behaviour that needs a written design, spec and plan.
---

# Change spec (feature lane)

## Overview

The feature lane is for new or changed behaviour that needs a written design. Its rule: design, spec and plan come before
code, and every step leaves evidence the gate can check.

The feature lane's entry point and step list. Templates: `${CLAUDE_PLUGIN_ROOT}/assets/templates/design.md`,
`delta-spec.md`, `capability-spec.md`, `contract.md`. Name the change `YYYY-MM-DD-<kebab-change>`. Placeholders in the
command blocks: `<change>`, `<branch>`, `<plan>` (`docs/plans/<change>.md`), `<phase>`, `<step>`, `<next>`, `<note>`.

## When to use

- New or changed behaviour that needs a written design, spec and plan.
- Not for a small, clear behaviour change (use `/keel-core:small-change`) or a change that alters no specified
  behaviour (use `/keel-core:no-behaviour-change`).

## Lane start

1. Propose the `feature` lane with the reason and confirm it with `AskUserQuestion`. Do not record it yet. Exception:
   on a new project, `/keel-core:product-design` already started feature 0's branch and lane so the design and components
   land with feature 0. When the current branch is that branch (lane `feature`, no change folder yet), skip to Steps;
   `<change>` is the branch name without `feature/`.
2. Isolation: run `keel preference get isolation`. If it prints `unset`, ask with `AskUserQuestion`: **Worktrees**
   (each change gets its own folder, so changes can run side by side) or **Branches** (one checkout, simpler); say the
   choice applies to future changes in this project. If the user already stated a preference in this conversation, use
   it. `<branch>` is `feature/<change>`. With `worktree`, create it with `superpowers:using-git-worktrees`; with `branch`, run:
   ```bash
   keel preference get isolation
   git checkout -b <branch>
   ```
   If the preference was unset, save it from inside the new checkout (`<isolation>` is `worktree` or `branch`):
   ```bash
   keel preference set isolation <isolation>
   ```
   Once set, never ask again unless the user says so.
3. From inside the new checkout, record the lane (evidence is keyed by the current branch, so running it earlier
   records it on the wrong branch):
   ```bash
   keel lane set feature
   ```
4. Lane moves: moving up (the change turns out to need more) is automatic: tell the user, run `keel lane set <higher>`
   and continue in the higher lane's skill; moving down skips steps, so name the steps the lower lane drops and ask the
   user to type `! keel lane set <lower>` themselves (a hook denies Claude's attempt). Skipping one step is the user's
   `! keel override <step> "<reason>"`. Never run either yourself.

## Steps

1. `brainstorm` - run `superpowers:brainstorming`; it ends at the written design, not at its default document or exit.
2. `spec` - in `docs/specs/changes/<change>/`:
   1. Write `design.md` from the template (keep Why, What changes, Goals / Non-goals / Anti-goals, Locked decisions with
      alternatives, Testing, Builder's discretion). No behaviour here.
   2. For each capability touched, write `specs/<capability>/spec.md` from `delta-spec.md`: ADDED / MODIFIED
      (complete replacement) / REMOVED (Reason + Migration) / RENAMED; each requirement has `SHALL` and a
      `#### Scenario:` with WHEN/THEN, including failures.
   3. For each new or changed cross-boundary shape, write or update `docs/contracts/<feature>-<shape>.md` (bump Version).
   4. Run `keel-specs check` until OK.
   5. Builder check: dispatch a fresh subagent with Superpowers' `builder-check-prompt.md` (in
      `superpowers:brainstorming`) on `design.md` and the deltas. Sort its questions as brainstorming says: **answered
      already** (put the answer in the spec), **minor** (settle in the spec or leave to the builder), **theirs** (only the
      user can answer; ask in one message, most important first). Update the spec, then ask the user to approve it
      with `AskUserQuestion` and wait. Approval is always the user's: a user who waived brainstorming's questions ("skip
      the questions", "just get on with it") waived the questions, not the sign-off. Never mark the spec approved yourself.
   6. On approval set `**Status:** Approved <date>`, `**Version:** 1.0`. Checkpoint, then commit the change folder, and
      record the SHA for the plan's pins:
      ```bash
      keel-specs check
      keel checkpoint --phase "<phase>" --change <change> --step "<step>" --next "<next>" --note "<note>"
      git add -A
      git commit -m "docs(spec): <change>"
      ```
   Amending after approval: edit, add an Amendments row, bump Version, `keel-specs check`, commit, refresh pins.
3. `plan` - write the plan with `superpowers:writing-plans` and `/keel-core:plan-inputs`, then commit it:
   ```bash
   keel-specs pins <plan>
   keel checkpoint --phase "<phase>" --change <change> --step "<step>" --next "<next>" --note "<note>"
   git add -A
   git commit -m "docs(plan): <change>"
   ```
4. `build` - `superpowers:subagent-driven-development`, TDD per task, per-task review. Update contracts, fixtures and
   READMEs here, before review. When the tasks are done, checkpoint, then commit:
   ```bash
   keel checkpoint --phase "<phase>" --change <change> --step "<step>" --next "<next>" --note "<note>"
   git add -A
   git commit -m "feat: <change>"
   ```
5. `review` - run `/keel-core:definition-of-done`: its `checks`, then `review-loop` (code, spec and stack reviewers, each
   recorded with `keel review record`). Pass the spec and plan paths as `superpowers:requesting-code-review`'s
   DESCRIPTION, with no summary of the work.
6. `fix` - the rest of `review-loop`: fix test-first, commit, every reviewer re-reviews the fix and records again, up to
   5 rounds.
7. `dod` - definition-of-done's `ledger` and `commit`.
8. `archive` - definition-of-done's `archive`: `keel-specs archive <change>`, then commit.
9. `finish` - definition-of-done's `gate` and `finish`.

Steps 5 to 9 live in `/keel-core:definition-of-done`; follow its command blocks there and do not run reviewers from
this skill.

## Red flags

| Thought | Reality |
|---|---|
| This is too small for a spec | A new feature (a requirement the capability spec does not have yet) goes in the feature lane, however small. The small-change lane is only for changing an existing requirement with nothing to decide; do not skip the spec. |
| The user is in a hurry, so skip the spec or drop to small-change | Hurry does not change the lane. Name the `spec` step and ask the user to type `! keel override spec "<reason>"`; never run it yourself. |
| I'll write the spec after the code | A spec written after the code describes the code, not the intent. The spec is approved before the plan and the build. |
| The user said to skip the questions, so I can approve the spec myself | Skipping questions is not approving the spec. Ask for approval with `AskUserQuestion` and wait; only the user sets the spec to Approved. |
| The builder check is a formality | It finds the questions only the user can answer. Run it and sort its questions before asking for approval. |
| I'll review after merging | Review and the gate come before the PR. Hooks deny the merge until `keel gate` passes. |
| Lowering the lane saves time | Moving down drops steps. Name them and ask the user to type `! keel lane set <lower>` themselves; never run it. |
| The design can wait, we know what we want | Locked decisions, goals and anti-goals are what the reviewers check the code against. Write them down. |
