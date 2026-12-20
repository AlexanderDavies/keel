---
name: no-behaviour-change
description: Use when a change alters no specified behaviour in a Keel project, such as a refactor, a bug fix that matches the spec, a dependency bump or a tooling change.
---

# No behaviour change (no-behaviour-change lane)

## Overview

This lane is for work whose diff touches no capability spec or contract. Its rule: the tests are green before and
after, and the gate checks the diff to prove it.

For work whose diff touches no capability spec or contract. If a spec or contract must change, move up to the small-change or
feature lane. Keel's gate checks the diff. Placeholders in the command blocks: `<branch>`, `<default-branch>`,
`<component-check>`, `<reviewer>` (code, then stack), `<verdict>` (`approve` when the report's **Ready to merge?** is Yes, `changes` when it is No or With fixes), `<sha>` (`git rev-parse HEAD`), `<branch-slug>`,
`<change>`, `<phase>`, `<step>`, `<next>`, `<note>`.

## When to use

- A refactor, a bug fix that matches the spec, a dependency bump or a tooling change.
- Not when a spec or contract must change: move up to the small-change or feature lane.

## Lane start

1. Propose the `no-behaviour-change` lane with the reason and confirm it with `AskUserQuestion`. Do not record it yet.
2. Isolation: run `keel preference get isolation`. If it prints `unset`, ask with `AskUserQuestion`: **Worktrees**
   (each change gets its own folder, so changes can run side by side) or **Branches** (one checkout, simpler); say the
   choice applies to future changes in this project. If the user already stated a preference in this conversation, use
   it. `<branch>` is `fix/<kebab-name>`. With `worktree`, create it with `superpowers:using-git-worktrees`; with `branch`, run:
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
   keel lane set no-behaviour-change
   ```
4. Lane moves: moving up (the change turns out to need more) is automatic: tell the user, run `keel lane set <higher>`
   and continue in the higher lane's skill; moving down skips steps, so name the steps the lower lane drops and ask the
   user to type `! keel lane set <lower>` themselves (a hook denies Claude's attempt). Skipping one step is the user's
   `! keel override <step> "<reason>"`. Never run either yourself.

## Steps

1. `lane` - lane start above. Note the base:
   ```bash
   git merge-base HEAD <default-branch>
   ```
2. `test-first` - for a bug fix, write a failing regression test and watch it fail; for a refactor, run the suite and
   see it green before changing anything (it must be green before and after):
   ```bash
   <component-check>
   ```
3. `build` - make the change (`superpowers:test-driven-development`). Each touched component's rules file
   (`.claude/rules/<folder>/`) lists the stack skills to load before editing; load them with the `Skill` tool.
4. `gate` - run the component's full check; for a refactor the suite is green after, as it was before:
   ```bash
   <component-check>
   ```
5. `commit` - checkpoint first so the tree is clean after the commit:
   ```bash
   keel checkpoint --phase "<phase>" --change <change> --step "<step>" --next "<next>" --note "<note>"
   git add -A
   git commit -m "refactor: <change>"
   ```
6. `review` - code review and stack review only (no spec review): `superpowers:requesting-code-review` and the stack
   reviewer of each component the change touches (folder -> plugin in `.keel/project.json`, e.g.
   `keel-spring-boot:reviewer`, `keel-postgres:reviewer`, `keel-otel:reviewer`, `keel-kafka:reviewer`, `keel-keycloak:reviewer`, `keel-ios:reviewer`), and the reviewer
   of each shared component a touched folder is a recorded client of (`keel state`: events via `kafka/`, telemetry to `obs/`, sign-in via `iam/`) when the
   change touches what that reviewer owns there: Kafka producers, consumers, listeners or Kafka configuration for
   `keel-kafka:reviewer`; spans, metrics, logs or context propagation for `keel-otel:reviewer`; security configuration, token validation or the realm file for
   `keel-keycloak:reviewer`; any app change for `keel-ios:reviewer`. One subagent per reviewer. Record one combined `stack` verdict:
   `approve` only when every dispatched stack reviewer approved, otherwise `changes`. With no stack
   reviewer to dispatch (no component touched, or its plugin has no reviewer), record `stack` as `approve` and name any
   reviewer-less component in the code reviewer's brief so that review covers it. Brief, fixed and nothing else: `Change: no behaviour change`, `Plan: none`, `Base: <base>`, `Head: <git rev-parse HEAD>`. Pass the spec
   and plan paths (here `none`) as `requesting-code-review`'s DESCRIPTION, with no summary of the work. Model by tier,
   per Model Selection in `superpowers:subagent-driven-development`. Record each verdict (the evidence file is
   committed in `fix`):
   ```bash
   keel review record --reviewer <reviewer> --verdict <verdict> --sha <sha>
   ```
7. `fix` - fix Critical and Important findings test-first and rule on every "Declined to judge" line. Checkpoint, then
   commit the fix:
   ```bash
   keel checkpoint --phase "<phase>" --change <change> --step "<step>" --next "<next>" --note "<note>"
   git add -A
   git commit -m "fix: <note>"
   ```
   Then every reviewer (code and stack) re-reviews the fix diff, scoped, and records again at the new head SHA, every
   round; a reviewer who does not re-record leaves the fix code outside their reviewed SHA and `keel gate` fails:
   ```bash
   keel review record --reviewer <reviewer> --verdict <verdict> --sha <sha>
   ```
   Up to 5 rounds (rounds 4 and 5 at a higher tier), then the user adjudicates. When both approve, checkpoint, then
   commit the evidence:
   ```bash
   keel checkpoint --phase "<phase>" --change <change> --step "<step>" --next "<next>" --note "<note>"
   git add -A
   git commit -m "chore: review evidence"
   ```
8. `finish` - delete this branch's snapshot, `.keel/memory/current/<branch-slug>.md`, and commit the deletion. Then run
   `keel gate` on its own, then `superpowers:finishing-a-development-branch`; `gh pr create` is also its own command.
   Never chain either after a commit, checkout or fetch (the hook denies it).
   ```bash
   rm .keel/memory/current/<branch-slug>.md
   git add -A
   git commit -m "chore: drop memory snapshot"
   ```
   ```bash
   keel gate
   ```
   ```bash manual
   gh pr create --fill
   ```

## Red flags

| Thought | Reality |
|---|---|
| The user already said it is a refactor, so the lane is confirmed | Their words pick the lane you propose, not the steps. Propose the lane with its steps and wait for a yes before branching or editing. |
| It is only a refactor, so no tests are needed | Run the suite and see it green before changing anything; it must be green before and after. |
| The bug is obvious, no regression test | Write a failing regression test and watch it fail before the fix. |
| A small spec tweak will do, same lane | A spec or contract change means this lane is wrong. Move up to the small-change or feature lane. |
| Review is overkill for a dependency bump | Code review and stack review still run and record at the head SHA; only spec review is dropped. |
| I'll review after merging | Review and `keel gate` come before the PR; the hooks deny the merge until the gate passes. |
| Lowering the lane saves time | Moving down skips steps. Name them and ask the user to type `! keel lane set <lower>` themselves. |
