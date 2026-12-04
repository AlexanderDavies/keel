---
name: product-design
description: Use when designing a new product or revising the shape of an existing Keel product, including its components, invariants and roadmap of features.
---

# Product design

## Overview

Product design is the product level of the Keel workflow. Its rule: the product's shape, invariants and roadmap are
written down and approved before features start. It evolves; run it again whenever the product's shape changes.

## When to use

- A new product, or the product's shape changes (components, invariants, roadmap).
- Not for a single feature's behaviour: use `/keel-core:change-spec`.

## Steps

1. `keel checkpoint --phase "product design" --step "brainstorming the product" --next "agree components and roadmap" --note "Started product design."`
2. First product design on a new project (no feature done yet): its commits land with feature 0, because a branch with no
   lane can never pass the merge gate. Before writing anything, start feature 0's branch with `/keel-core:change-spec`'s
   Lane start steps 2 and 3, with `<branch>` = `feature/<YYYY-MM-DD>-walking-skeleton` (isolation, then
   `keel lane set feature`). Tell the user that the design, the components and feature 0 travel together on this branch.
3. Use `superpowers:brainstorming` for the conversation. Cover: what the product is and for whom, what makes it
   different, the **invariants** (rules above all others), which components it needs (server, app, database, queue,
   identity, observability) and why, and how the work splits into a walking skeleton plus ordered features.
4. Write the results — this replaces brainstorming's default design-doc location:
   - root `CLAUDE.md`: the project summary and **§1 Product invariants** (project-owned sections only — never edit
     inside `keel:begin`/`keel:end` blocks);
   - `docs/specs/product.md`: Summary, Architecture (data flow, trust boundaries, sync vs async), Capabilities list;
   - `docs/specs/roadmap.md`: one row per feature — goal, one-line acceptance, status ⬜.
5. Ask the user to approve the written product design. Commit it.
6. `keel checkpoint --phase "product design" --step "product design approved" --next "add components" --decisions "<components chosen>" --note "<summary of what was decided and why>"`
7. Immediately, without waiting to be asked, run `/keel-core:add-component` for each component the design needs, one
   at a time. Components can also be added in a later feature; when that happens, update `product.md` in the same PR.
8. When components exist, go straight on to feature 0: `superpowers:brainstorming`, then `/keel-core:change-spec`,
   which continues on the branch from step 2.

Later revisions: edit `product.md`, `roadmap.md` and the invariants in the PR of the change that causes them, and say
why in that change's design.

## Red flags

| Thought | Reality |
|---|---|
| We can start with the first feature and design as we go | Invariants and the component split decide every feature. Write and approve them first. |
| The design is approved, so I'll tell the user add-component is next and stop | Steps run in sequence. Run `/keel-core:add-component` now; stop only where it asks the user to act. |
| I'll commit the product design on its own branch and merge it first | A branch with no lane can't pass the merge gate. The design lands with feature 0, on feature 0's branch. |
| The roadmap can stay in my head | Write one row per feature to `docs/specs/roadmap.md` so later sessions and reviewers can see it. |
| I will edit inside the keel:begin block | Those blocks are Keel-owned and refreshed on upgrade. Edit project-owned sections only. |
| Approval is implied by the conversation | Ask the user to approve the written product design, then commit it. |
| Components can be decided later without recording | Record the decision and update `product.md` in the same PR that adds the component. |
