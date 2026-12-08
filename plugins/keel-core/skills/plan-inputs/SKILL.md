---
name: plan-inputs
description: Use when writing a plan for an approved Keel feature.
---

# Plan inputs

## Overview

A Keel plan is a Superpowers plan plus the inputs execution needs. Its rule: the plan pins the approved spec, covers
every scenario and names the right implementer for each task.

## When to use

- Writing a plan for an approved feature, after the spec is committed.
- Not for small-change or no-behaviour-change work, which have no plan.

## Steps

Write the plan with `superpowers:writing-plans`, saved to `docs/plans/<change>.md` (this overrides its default
location), starting from `${CLAUDE_PLUGIN_ROOT}/assets/templates/plan-header.md`. Then make sure it has:

1. **`**Change:**`** — the change folder.
2. **Pinned inputs** — one row per input with Version and commit SHA (`git rev-parse HEAD` after the approved spec is
   committed): `design.md`, every delta, every touched capability spec (`new` for a capability this change creates),
   every contract. Verify with `keel-specs pins docs/plans/<change>.md`.
3. **Scenario coverage** — every ADDED/MODIFIED scenario exactly once, with its task, test name and tag
   `spec:<capability>/<scenario-slug>` (slug = kebab-case scenario name).
4. **Per task, for any task touching a component folder:** name that stack's implementer as the task's agent type in place of
   `general-purpose` (for `server/`: `keel-spring-boot:implementer`; `keel state` lists each folder's plugin and wiring), and list the stack skills it must load
   (e.g. `keel-spring-boot:domain-model`, `keel-spring-boot:testing`). `keel-postgres` has no implementer: a task
   touching a Postgres folder goes to the implementer of the server wired to it; an unwired database goes to the
   default implementer, with the `keel-postgres` skills named in the brief. The same goes for an `obs` task: the default
   implementer, with the `keel-otel` skills named in the brief; a `kafka` task likewise, with the `keel-kafka` skills; an `iam` task, the `keel-keycloak` skills. An `app` task goes to `keel-ios:implementer`, naming the `keel-ios` skills (architecture, testing, auth-and-security, …) it must load. Superpowers copies task text into subagent briefs,
   so this is how execution gets the right guidance. The controller sets each subagent's model explicitly by tier,
   per Model Selection in `superpowers:subagent-driven-development`.
   The plan's **Global Constraints** copy the stack's rules digest verbatim (the bullets of
   `.claude/rules/<component>/*.md`), so Superpowers' per-task reviewer checks them as written constraints. The stack
   reviewer agent runs once, at `/keel-core:definition-of-done`, not per task.
5. **Living-plan log** — empty table, appended during execution.
6. Every task starts with `keel-specs pins docs/plans/<change>.md`; a failing pin means stop and amend the spec. Stop only for a plan so broken that every path forward is a
   guess; a stale or cosmetic pin gets a log entry.

Then:
- Execution: Keel's default is `superpowers:subagent-driven-development`, with the stack implementers named in the
  plan and a review after each task. When `superpowers:writing-plans` asks how to build, recommend Subagent-driven
  and say why: Native (inline) execution skips the stack implementer that loads the stack's rules. Use Native only if the
  user picks it.
- `keel checkpoint --phase feature --change <change> --step "plan written" --next "execute with superpowers:subagent-driven-development" --ledger ".superpowers/sdd/<plan-basename>/progress.md" --note "Plan written with pins and scenario coverage."`
- Commit the plan.

## Red flags

| Thought | Reality |
|---|---|
| A plan without pins is simpler | Pins are how execution notices the spec changed. Record each input's Version and commit SHA. |
| Scenario coverage can be filled in later | Every ADDED or MODIFIED scenario appears exactly once with its task, test and tag before the plan is committed. |
| General-purpose agents will cope with server work | Name the stack implementer as the task's agent type and list its skills; the task text is all the subagent sees. |
| This pin failure is cosmetic, I'll stop | Stop only when every path forward is a guess; a stale or cosmetic pin gets a log entry. |
| The plan is small, so I'll recommend Native | Keel's default is Subagent-driven with the stack implementer. Recommend it; Native is the user's choice to make. |
| The living-plan log can start later | Create it empty now so every deviation during execution has somewhere to go. |
