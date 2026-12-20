---
name: definition-of-done
description: Use when a Keel change is built and committed and needs review, fixes, archive and hand-off, in the feature or small-change lane.
---

# Definition of Done

## Overview

Definition of done is the one place the review loop lives. Its rule: run each step and read its output; do not claim
done on inference (`superpowers:verification-before-completion`).

The lane skills hand over here; this is the one place the review loop lives. A block tagged `feature` or `small-change` is for
that lane only; `if-changed` commands may have nothing to do; `manual` ones run only when the user is ready.
Placeholders: `<change>`, `<plan>` (feature: `docs/plans/<change>.md`), `<base>` (merge-base with the default branch),
`<component-check>` (each touched component's full check), `<reviewer>` (code, spec, stack, one command each),
`<verdict>` (`approve` when the report's **Ready to merge?** is Yes, `changes` when it is No or With fixes), `<sha>` (`git rev-parse HEAD`), `<branch-slug>`, `<default-branch>` (usually `main`), `<phase>`,
`<step>`, `<next>`, `<note>`.

Mapping to lane step ids: `checks` precedes `review`; `review-loop` is `review` and `fix`; `ledger` and `commit` are
`dod`; `memory` is `dod` (small-change) or part of `archive` (feature); `archive` is `archive` (feature only); `gate` and `finish`
are `finish`. The small-change lane has no plan pins, ledger or archive.

## When to use

- A change in the feature or small-change lane is built and committed and needs review, fixes, archive and hand-off.
- The lane skills hand over here from their `review` step. The no-behaviour-change lane has its own review steps.

## Steps

1. `checks` - refuse to start on a dirty tree or an empty `base..head` (checkpoint, then commit first):
   ```bash
   git status --porcelain
   git diff --stat <base> HEAD
   ```
   Bring contracts and fixtures, READMEs of touched components and `product.md` up to date now (the roadmap is ticked
   in `archive`, once the archive it points at exists): after review only `docs/specs/`, `docs/plans/`, `.keel/memory/`, `.keel/evidence/` and `.keel/overrides/`
   may change. No secrets, tokens, PII or user content in logs, errors, telemetry or `.keel/memory/`. Checkpoint, then
   commit what changed:
   ```bash if-changed
   keel checkpoint --phase "<phase>" --change <change> --step "<step>" --next "<next>" --note "<note>"
   git add -A
   git commit -m "docs: update contracts and READMEs for <change>"
   ```
   A defect you notice here (code that does not do what the spec or plan says) is not a reason to stop: carry on to
   `review-loop`, where the reviewers report it and you fix it test-first. Stop only for a decision the user must make.
   Then run the gates, which therefore cover those edits (feature: pins pass and the living-plan log explains every
   deviation):
   ```bash
   <component-check>
   keel-specs check
   ```
   ```bash feature
   keel-specs pins <plan>
   keel-specs coverage <change>
   ```
   ```bash small-change
   keel-specs coverage --since <base>
   ```
2. `review-loop` - run the reviewers (code, spec, stack), each its own subagent, in parallel, with this fixed brief only:
   ```
   Change: <change folder name, or "small change">
   Plan:   <docs/plans/<change>.md, or "none">
   Base:   <merge base with the default branch>
   Head:   <git rev-parse HEAD>
   ```
   - `superpowers:requesting-code-review` (code), with the spec and plan paths as its DESCRIPTION and no summary of the work;
   - `keel-core:spec-reviewer` (spec);
   - the stack reviewer of each component the change touches (folder -> plugin in `.keel/project.json`, e.g. `keel-spring-boot:reviewer`,
     `keel-postgres:reviewer`, `keel-otel:reviewer`, `keel-kafka:reviewer`, `keel-keycloak:reviewer`, `keel-ios:reviewer`), and the reviewer of each shared component a touched folder is a recorded client of (`keel state`: events via `kafka/`, telemetry to
     `obs/`, sign-in via `iam/`) when the change touches what that reviewer owns there: Kafka producers, consumers, listeners or Kafka
     configuration for `keel-kafka:reviewer`; spans, metrics, logs or context propagation for `keel-otel:reviewer`;
     security configuration, token validation or the realm file for `keel-keycloak:reviewer`; any app change for `keel-ios:reviewer`. One subagent per reviewer.
     Record one combined `stack` verdict: `approve` only when every dispatched stack reviewer approved, otherwise `changes`. With no stack reviewer to dispatch (no component touched, or its plugin has no
     reviewer), record `stack` as `approve` and name any reviewer-less component in the code reviewer's brief so review covers it.
   Set each model by tier, per Model Selection in `superpowers:subagent-driven-development`. Record every verdict (it
   records the reviewed tree too, so a later squash or rebase keeps the review valid):
   ```bash
   keel review record --reviewer <reviewer> --verdict <verdict> --sha <sha>
   ```
   Fix: fix Critical and Important findings test-first, defer Minor ones with a reason, rule on every "Declined to
   judge" line. Checkpoint, then commit the fix:
   ```bash
   keel checkpoint --phase "<phase>" --change <change> --step "<step>" --next "<next>" --note "<note>"
   git add -A
   git commit -m "fix: <note>"
   ```
   Then every reviewer re-reviews the fix diff, scoped, and records again at the new head SHA, every round; a reviewer who
   does not re-record leaves the fix code after their reviewed SHA and `keel gate` fails:
   ```bash
   keel review record --reviewer <reviewer> --verdict <verdict> --sha <sha>
   ```
   Up to 5 rounds; rounds 4 and 5 run at a higher tier; after round 5 the user adjudicates. Do not edit contracts,
   fixtures or READMEs after a review: go back to `checks`.
3. `ledger` - feature: the plan's living-plan log holds every `Ruling:` and `minor (deferred)` line from execution
   (root `CLAUDE.md` §3 copies them before Superpowers deletes its workspace, so the spec reviewer saw them). If the
   ledger `.superpowers/sdd/<plan-basename>/progress.md` still exists, copy any line the log lacks now. If any suite
   could not be run, say so in the PR body.
4. `commit` - checkpoint first so the tree is clean after the commit, then commit, so the review evidence is committed:
   ```bash
   keel checkpoint --phase "<phase>" --change <change> --step "<step>" --next "<next>" --note "<note>"
   git add -A
   git commit -m "chore: review evidence and definition of done <change>"
   ```
5. `memory` - write the default branch's next step now, on this branch, so the merge carries it and nothing is left
   to commit on the default branch afterwards. Then delete this branch's snapshot,
   `.keel/memory/current/<branch-slug>.md` (no plain checkpoint after this: it would write the snapshot again). The small-change
   lane commits both here; the feature lane leaves them for the archive commit:
   ```bash
   keel checkpoint --for-branch <default-branch> --phase "<phase>" --step "<change> done" --next "<next>" --note "Finished <change>."
   rm .keel/memory/current/<branch-slug>.md
   ```
   ```bash small-change
   git add -A
   git commit -m "chore: drop memory snapshot"
   ```
6. `archive` - feature only: archive the change, read the updated capability specs to confirm them, mark the feature done
   in `docs/specs/roadmap.md` (status ✅, change folder `changes/archive/<change>`) and the plan done in
   `docs/plans/README.md` (✅), then commit (the memory changes go in with it):
   ```bash feature
   keel-specs archive <change>
   git add -A
   git commit -m "docs(spec): archive <change>"
   ```
7. `gate` - run `keel gate` on its own, never chained after a commit, checkout or fetch (the hook denies that). Fix what
   it reports. An override is the user's to record by typing `! keel override <step> "<reason>"`; ask them, never run
   it yourself.
   ```bash
   keel gate
   ```
8. `finish` - hand to `superpowers:finishing-a-development-branch`. Keel's hooks deny pushes to or merges into the
   default branch, `gh pr create` and `gh pr merge` until `keel gate` passes; run each on its own line. The default
   branch's snapshot was written in `memory`, so there is nothing to checkpoint after the merge.
   ```bash manual
   gh pr create --fill
   ```

## Red flags

| Thought | Reality |
|---|---|
| I found a bug while checking, so I'll stop and report it | A clear mismatch with the spec or plan is fixed in the review loop: run the reviewers, fix test-first, re-review, record. Stop only for a decision the user must make. |
| The tests pass, so review is a formality | Review checks what tests cannot: spec fit and architecture. Run all reviewers and record every verdict. |
| I'll review after merging | Review and `keel gate` come before the PR; the hooks deny the merge until the gate passes. |
| The fix is tiny, the reviewers need not see it | Every reviewer re-reviews the fix and records again at the new head SHA, or `keel gate` fails. |
| I'll tick the roadmap now, with the other docs | The row would point at an archive that does not exist yet, and reviewers flag it. Tick it in the `archive` commit (`docs/specs/` may change after review). |
| I'll tidy the README after review | After review only specs, plans, memory, evidence and overrides may change. Go back to `checks`. |
| Lowering the lane saves time | The gate checks the steps the lane requires. Moving down is the user's `! keel lane set`; never run it. |
| Round 5 failed, I'll try a sixth | After round 5 the user adjudicates. Do not loop further. |
