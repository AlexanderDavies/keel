---
name: small-change
description: Use when making a small, clear behaviour change in a Keel project that needs no written design, by editing the living capability spec directly.
---

# Small change (small-change lane)

## Overview

The small-change lane is for a small, clear behaviour change. Its rule: no change folder, design or plan, but the living spec,
contracts, architecture rules, TDD and review still apply.

No change folder, no design, no plan; the living spec, contracts, architecture rules, TDD and review still apply. If the
change grows to need a design, move up to the feature lane (`/keel-core:change-spec`). Placeholders in the command
blocks: `<branch>`, `<base>` (the merge-base), `<default-branch>`, `<component-check>`, `<change>`, `<phase>`, `<step>`,
`<next>`, `<note>`.

## When to use

- A small, clear behaviour change that needs no written design: an existing requirement changes (a message, a limit,
  a field) and there is nothing to decide.
- Not for a new feature: a requirement the capability spec does not have yet is a feature (`/keel-core:change-spec`),
  however small it looks or however much of a hurry the user is in.
- Not when the change grows to need a design (move up to `/keel-core:change-spec`) or when no specified behaviour
  changes (use `/keel-core:no-behaviour-change`).

## Lane start

1. Propose the `small-change` lane with the reason and confirm it with `AskUserQuestion`. Do not record it yet.
2. Isolation: run `keel preference get isolation`. If it prints `unset`, ask with `AskUserQuestion`: **Worktrees**
   (each change gets its own folder, so changes can run side by side) or **Branches** (one checkout, simpler); say the
   choice applies to future changes in this project. If the user already stated a preference in this conversation, use
   it. `<branch>` is `small-change/<kebab-name>`. With `worktree`, create it with `superpowers:using-git-worktrees`; with `branch`, run:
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
   keel lane set small-change
   ```
4. Lane moves: moving up (the change turns out to need more) is automatic: tell the user, run `keel lane set <higher>`
   and continue in the higher lane's skill; moving down skips steps, so name the steps the lower lane drops and ask the
   user to type `! keel lane set <lower>` themselves (a hook denies Claude's attempt). Skipping one step is the user's
   `! keel override <step> "<reason>"`. Never run either yourself.

## Steps

1. `lane` - lane start above. Note the base (the branch your remote treats as default, often `main`):
   ```bash
   git merge-base HEAD <default-branch>
   ```
2. `spec` - edit `docs/specs/capabilities/<capability>/spec.md` directly (requirements, WHEN/THEN scenarios) and
   any `docs/contracts/` file plus its Version; set the spec's `**Last changed by:**` line to `<branch>` (this lane has
   no change folder to name; the branch names the PR). If the capability-spec guard blocks the edit, an active feature owns that
   capability: change that feature's delta instead. Run until OK:
   ```bash
   keel-specs check
   ```
3. `test-first` - for each new or changed scenario, write the failing test tagged `spec:<capability>/<scenario-slug>` and
   watch it fail (`superpowers:test-driven-development`).
4. `build` - implement until the tests pass. Each touched component's rules file (`.claude/rules/<folder>/`)
   lists the stack skills to load before editing; load them with the `Skill` tool.
5. `gate` - run the component's full check (e.g. `(cd server && ./gradlew check)`), then coverage until OK:
   ```bash
   <component-check>
   keel-specs coverage --since <base>
   ```
6. `commit` - update contracts, fixtures and READMEs first (after review only archive, spec, plan, memory, evidence and
   override paths may change). Checkpoint so the tree is clean after the commit, then commit; review starts only from
   a clean tree:
   ```bash
   keel checkpoint --phase "<phase>" --change <change> --step "<step>" --next "<next>" --note "<note>"
   git add -A
   git commit -m "feat: <change>"
   ```
7. `review` - run `/keel-core:definition-of-done`: its `checks`, then `review-loop` (code, spec and stack reviewers, each
   recorded with `keel review record`). One review loop, in one place: do not run reviewers from this skill. The fixed
   brief it sends is `Change: small change`, `Plan: none`, `Base: <base>`, `Head: <git rev-parse HEAD>`; the spec path
   goes to `superpowers:requesting-code-review` as DESCRIPTION, with no summary of the work. Models are set by tier,
   per Model Selection in `superpowers:subagent-driven-development`.
8. `fix` - the rest of `review-loop`: fix test-first, commit, every reviewer re-reviews the fix and records again, up to
   5 rounds.
9. `dod` - definition-of-done's `ledger` and `commit`, then its `memory`, which commits the snapshot deletion itself
   (the small-change lane has no archive).
10. `finish` - definition-of-done's `gate` and `finish`; follow it there. If any suite could not be run, say so in the PR
    body.

## Red flags

| Thought | Reality |
|---|---|
| It is small, so the spec edit can wait | This lane drops the design and plan, not the spec. Edit the capability spec first and run `keel-specs check`. |
| I'll write the test after the fix | Write the failing test tagged `spec:<capability>/<scenario-slug>` and watch it fail first. |
| I'll review after merging | Review and `keel gate` come before the PR; the hooks deny the merge until the gate passes. |
| One reviewer is enough for something this small | The review loop runs in `/keel-core:definition-of-done` with code, spec and stack reviewers, each recorded. |
| Lowering the lane saves time | Moving down skips steps. Name them and ask the user to type `! keel lane set <lower>` themselves. |
| It is a small feature, so small-change will do | A new requirement goes in the feature lane, however small. This lane only changes an existing requirement with nothing to decide. |
| The user is in a hurry, so take the lighter lane | Hurry does not change the lane. Name the step they want to skip and ask them to type `! keel override <step> "<reason>"`. |
| It has grown, but I will keep going in this lane | Moving up is automatic: tell the user, run `keel lane set <higher>` and continue in that lane's skill. |
