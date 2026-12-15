---
name: adopt
description: Use when an existing repository with code, built without Keel, is to become a Keel project, keeping its history, components and docs.
---

# Adopt an existing project

## Overview

The way into Keel for a product that already exists. Its rule: Keel's files and records are added around the
project's working code; nothing the project owns is lost without the user choosing it, and the adoption lands as one
reviewed `feature`-lane PR that `keel gate` checks like any feature. Placeholders: `<date>` (`YYYY-MM-DD`), `<app>`,
`<pkg>`, `<folder>`, `<plugin>`, `<change>`.

## When to use

- A repository with code and no `.keel/project.json` (`keel state` says "Not a Keel project").
- Not for an empty folder (`/keel-core:new-project`) or a Keel project (`/keel-core:upgrade`).

## Steps

1. **Start.** Check: a git repository, a clean tree, the default branch up to date with its remote. Ask with
   `AskUserQuestion` **Worktrees** or **Branches**, as `/keel-core:change-spec`'s Lane start step 2 does, and create
   `<branch>` = `feature/<date>-adopt-keel` that way. `keel preference` needs `.keel/project.json`, so the answer is
   saved in step 2. Ask the app name (kebab-case) and base Java package; read them from the code where it shows them.
2. **Mode.** Ask with `AskUserQuestion`: **Merge** (Keel's blocks are added to the project's `CLAUDE.md` and other
   Markdown, everything else the project has is kept) or **Overwrite** (Keel's version replaces every file Keel
   writes; the old text stays in git history and is mined in step 6). Then run one of:
   ```bash
   keel adopt --name <app> --base-pkg <pkg>                    # merge
   keel adopt --name <app> --base-pkg <pkg> --overwrite        # overwrite
   ```
   In merge mode a `CONFLICT` line (a script or YAML file without Keel's blocks, e.g. `dev.sh`) writes nothing: show
   each one and ask **Take Keel's** (re-run with `--replace <path>`) or **Merge by hand** (add the `keel:begin`/`end`
   blocks to the file yourself, then re-run). Show every `KEPT` line: the project's file stays and Keel's guidance for
   it is not delivered. `.gitignore` and `.claude/settings.json` are merged in both modes. Then, from inside the checkout:
   ```bash
   keel preference set isolation <worktree|branch>
   keel lane set feature
   keel checkpoint --phase "adopt" --step "keel files added" --next "adopt components" --note "<mode>; <report summary>"
   git add -A && git commit -m "chore: adopt Keel"
   ```
3. **Components.** Run `keel suggest-component --adopt` and read every top-level folder. Show one table, folder →
   stack plugin (or "not a component"), and confirm it with `AskUserQuestion`. A folder may keep its own name (`queue`
   for Kafka). Run `keel enable-plugin <plugin>` for each stack, then ask the user to run `/reload-plugins` once.
   For each component (databases, then servers, then shared ones, then apps):
   1. Read its compose file, build and configuration for the host ports it already uses, and the stack's `stack.json`
      `ports` names.
   2. `keel add-component <folder> --plugin <plugin> --assets <assets> --adopt [--port <name>=<port>]...`, adding
      `--overwrite` in overwrite mode (the component `CLAUDE.md` and rules are replaced). The assets are the stack
      plugin's `assets/component` (`keel suggest-component --plugin <plugin>` errors if it is not loaded).
   3. Read the `FACTS` line: they are Keel's defaults for a new component (image, database, roles, …). Check each
      against the folder and edit `stacks.<folder>` in `.keel/project.json` to what it really has; remove a fact it
      does not have (a Postgres with no monitor role has no `roles.monitor`, so `obs` refuses to scrape it until one
      exists). A difference from Keel's practice is an audit finding (step 8).
   4. Read the `ABSENT` lines. Take only Keel tooling the component can run as it is (lint configuration, the
      layering or realm check, coverage scripts) by re-running step 2's command with `--take <path>` per file
      (`--overwrite` to replace one the folder has); on an adopted component that writes just those files. Leave
      structure (packages, entry points) for the audit.
   5. Keel's block in the component's `CLAUDE.md` (and its rules digest) describes Keel's skeleton. Under `## Project
      notes`, list each file, command or guarantee it names that this folder does not have yet (an absent script,
      ports not bound to `127.0.0.1`, a missing runbook), with the audit row that adds it, so an agent reading the
      block does not run a missing script or trust a guarantee that does not hold.
   6. Make the component's CI job and `dev.sh` entry run this folder's real build: edit them inside the
      `components` block of `.github/workflows/keel.yml` and `dev.sh` (`keel upgrade` never touches that block).
   7. Run the component's gate as its `CLAUDE.md` names it. Then
      `keel checkpoint --phase "adopt" --step "<folder> adopted" --next "<next>" --note "<ports, takes, CI edits>"`
      and commit `chore: adopt <folder> as a <stack> component`.
4. **Wiring as it is.** For each link the code already has (server → database, server → Kafka, server → Keycloak,
   telemetry → obs, app → server, app → Keycloak), record it with `keel wiring record` as `/keel-core:add-component`
   step 7 describes. Do not run the wire skill: the wiring exists. Note each wire skill's checklist for step 8.
   Commit `chore: record existing wiring`.
5. **Product design.** Run `/keel-core:product-design` from the existing docs instead of a blank page: the summary and
   §1 invariants and §2 notes in `CLAUDE.md`, `docs/specs/product.md`, and `docs/specs/roadmap.md` with every shipped
   slice ✅ and every planned one ⬜. Ask the user to approve it. Commit.
6. **Old guidance.** For each old `CLAUDE.md` text, architecture guide or process doc: what a Keel skill or block now
   says is deleted; what is specific to the product (domain mapping, privacy rules, crypto boundaries) moves into the
   project-owned part of the root or component `CLAUDE.md`, or into a stack skill's "In this project" note there.
   In overwrite mode, recover the old text with `git show <default-branch>:<path>`. For each `REPLACED` script
   (`dev.sh`), compare what the old one did with Keel's and carry every project step Keel's lacks (creating topics,
   seeding data) back in, outside the `keel:begin`/`end` blocks; run it to prove it. Rewrite the `REPLACED` README
   from the old one around Keel's parts. Commit.
7. **History.** For each past design, in date order, as `/keel-core:change-spec` writes one:
   `docs/specs/changes/<date>-<slice>/design.md` (the template's sections, from the old design; `**Status:** Approved`,
   its original date; the old design kept beside it as `pre-keel-design.md`) and a delta per capability with the
   requirements and WHEN/THEN scenarios the slice shipped **that still hold today**: the gate checks coverage of
   every change archived on this branch against today's tests, so behaviour a later slice replaced stays in git, and
   each scenario is written from the test that proves it;
   contracts stay in `docs/contracts/`. Its plan goes to `docs/plans/<change>.md` with `**Change:** <change>` and the
   pins `/keel-core:plan-inputs` asks for. Run `keel-specs check`, commit, then `keel-specs archive <change>` and
   commit before the next change, so later deltas apply to the capabilities earlier ones built. Keep the old plan's
   tasks under the Keel header; several plans may name one change. A design that
   changed no behaviour (a guide, a tooling choice) becomes no change: note it in the next design's history row. Delete
   the old spec and plan files in the same commit as their conversion.
8. **Coverage and audit.**
   1. For every scenario, find the test that proves it and add the `spec:<capability>/<slug>` tag; a scenario with no
      test gets one, test-first, or goes on the audit list. Run `keel-specs coverage <change>` for each change.
   2. Dispatch each component's stack reviewer over the whole folder (not a diff), with the wire checklists from
      step 4. Sort each finding: **fix now** (a contained fix: list for `no-behaviour-change` PRs after this one) or
      **roadmap** (a restructure: a ⬜ row in `roadmap.md`). Write both lists into `docs/specs/product.md` under
      "Adoption audit (<date>)". Commit.
9. **Finish.** `/keel-core:definition-of-done` (checks, the code, spec and stack reviewers), `keel gate`, then
   `superpowers:finishing-a-development-branch`. Then work the **fix now** list, one `/keel-core:no-behaviour-change`
   PR each.

## Red flags

| Thought | Reality |
|---|---|
| I'll do the audit myself, it's quicker than dispatching reviewers | The reference app's inline audit missed most of what the stack reviewers then found (a LAN-exposed admin console, an unawaited Kafka send). Dispatch each stack reviewer over its whole folder. |
| I'll scaffold the component over the folder to get Keel's layout | `--adopt` never writes the skeleton. Structure changes are roadmap rows with their own design. |
| Overwrite mode means the old docs no longer matter | Their product-specific rules are moved into the new files first (step 6); git keeps the rest. |
| The default ports will do | Record the ports the component uses now (`--port`); `dev.sh` and CI read them. |
| I'll write capability specs directly; history is noise | Past designs become archived changes so `capabilities/` is built the way Keel builds it and the gate checks it. |
| A scenario without a test can be tagged on a nearby test | Tag only a test that asserts the scenario's WHEN/THEN. Otherwise write one or list it. |
| I'll fix audit findings in the adoption PR | The adoption PR changes docs, tags and Keel files. Fixes go in their own lane afterwards. |
