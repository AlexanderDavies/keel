# Keel — personal Claude Code framework — Design

- **Date:** 2026-11-02
- **Status:** Approved 2026-11-02 — implementation planning
- **Builds on:** `~/Workspace/Templates` (guides, root/component CLAUDE.md, combined spec format, `scripts/specs.py`)
- **Delivers:** `~/Workspace/keel` → public GitHub repo `keel` (MIT) (a plugin marketplace), its usage guides, and a throwaway sample project used to prove it
- **History:** earlier Templates designs/plans in `docs/history/`

## Why

The Templates hold everything learned on two previous projects, but they are copied into each project, so they
drift; they load as one large always-on context; and they rely on Claude choosing to follow them. Keel packages
the same rules as versioned plugins layered on Superpowers, so every project follows one prescribed workflow and
every edit — not just big features — is made with the right architecture context, with the hard rules enforced
by hooks, scripts, and CI.

## Goals

1. **Two-level workflow.** Product level (evolving high-level design → roadmap of slices) and slice level
   (brainstorm → change spec + contracts → detailed plan → subagent implementation under TDD → subagent review,
   including spec vs code → archive), looping wherever needed.
2. **A light lane for small changes** that still updates the living spec and contracts, still applies TDD,
   architecture rules, and review.
3. **Context on every edit.** Any change to a component's files — slice, quick change, or ad hoc — is made with
   that component's coding rules and architecture guidance loaded, in the main session and in subagents.
4. **Independent stack plugins** (Spring Boot server, iOS, Postgres/Flyway, Kafka/Avro, Keycloak, OTel), enabled
   per project, and a documented way to add more.
5. **Consistent project structure**, with a component's folder created only when the product design adds it.
6. **No manual installs or updates.** Projects reference the Keel GitHub repo in their settings; Claude Code
   fetches and auto-updates it, and only released (`stable`) versions reach projects.
7. **Recoverable sessions.** Workflow state — phase, active change, current step, decisions, next step — is
   captured as work happens and restored automatically when a new session starts, so a session ending
   (or compacting) mid-brainstorm, mid-slice, or mid-quick-change loses nothing.

## Non-goals

- Replacing Superpowers. Keel keeps its general-purpose skills and takes over only the opinionated steps.
- Migrating the earlier projects.

## Anti-goals

| Failure | Guardrail |
|---------|-----------|
| Guidance only shows up on big features | Five-layer guidance (below), three of them deterministic, verified in Slice 0 |
| Keel and Superpowers compete for the same moment | One routing table; Keel skills hand off from Superpowers at named points; trigger descriptions that can't collide |
| The framework becomes verbose context noise | Stack guides split into small path-matched skills with reference files; root `CLAUDE.md` stays short |
| A Keel change breaks existing projects | Projects follow a `stable` branch that only moves when Keel's CI passes; breaking changes are major versions with a CHANGELOG and an `upgrade` path |
| A session ends and the work-in-progress context is lost | Checkpoints at every workflow step, an on-demand checkpoint, a Stop-hook reminder, and automatic restore at session start |
| Rules are advisory only | The local hook is a heuristic that denies the forbidden actions it recognises; `keel gate` and the spec gates in CI are the enforcement, with `claude plugin validate` and tests gating Keel itself |

## Constraints (verified against Claude Code docs, 2026-11-02)

- Sub-folder `CLAUDE.md` loads when Claude reads/writes/edits a file in that folder; `.claude/rules/*.md` with
  `paths:` load when a matching file is read/written/edited. Both load in subagents (except Explore/Plan, which
  still get sub-folder `CLAUDE.md` and path rules on demand). Edit requires a prior Read.
- **Plugins cannot ship `CLAUDE.md` or `.claude/rules/`**; those must be written into the project. Rules
  symlinked from outside the project don't load their path-scoped parts.
- Plugin skills support `paths:` (auto-load when working with matching files) and reference files; subagent
  definitions preload skills via `skills:`; plugin subagents ignore their own `hooks` field.
- Plugin hooks (`hooks/hooks.json`) fire for subagent tool calls. `PreToolUse`/`PostToolUse` can add
  `hookSpecificOutput.additionalContext` (shown with the tool result) and filter by path (`"if": "Edit(**/server/**)"`);
  `PreToolUse` can deny. `SessionStart` can add context. `InstructionsLoaded` fires when instructions load.
- Plugins can bundle `skills/`, `agents/`, `hooks/`, `bin/` (on PATH), commands, and declare `dependencies`
  (cross-marketplace needs `allowCrossMarketplaceDependenciesOn` in `marketplace.json`).
- Project `.claude/settings.json` can declare `extraKnownMarketplaces` (git source with `ref`, `autoUpdate`) and
  `enabledPlugins`. After the folder is trusted, Claude Code clones a declared-but-unknown marketplace in the
  background; **relative-path plugins load from that clone with no install step** (externally sourced plugins
  enabled only in project settings are *not* auto-fetched).
- Auto-update is **off by default** for non-Anthropic marketplaces; `"autoUpdate": true` on the settings entry
  turns it on. Updates download in the background and apply on next launch or `/reload-plugins`.
- A `version` in `plugin.json` freezes users on that version; without it, the version is the commit SHA.
- **Marketplace copies are per user, not per project:** two projects declaring different refs of one marketplace
  re-fetch over each other, so per-project version pinning isn't viable.
- The repository is public (MIT), so machines and CI need no credentials to fetch it.

## Decisions — yours

| Decision | Choice |
|----------|--------|
| Approach | Superpowers + a custom framework on top |
| Workflow | Product level (evolving) → slices; slice = brainstorm → spec + contracts → plan → subagent TDD → subagent review incl. spec vs code; looping expected |
| Standards | Every principle and every relevant guide applies to every change, including ad hoc edits |
| Small changes | No folder: edit the living capability spec and contracts directly with the code; TDD, rules, and review still apply |
| Structure | Consistent layout; a component folder is created only when the product design identifies it |
| Hosting & name | Public GitHub repo under MIT (changed from private on 2026-11-23); name **Keel** |
| Session memory | Captured in `.keel/memory/` and **committed to git** |
| Models | Chosen by tier per Superpowers' Model Selection; Keel pins no vendor model, so it isn't tied to one tool's model names (added 2026-11-24) |
| Worktrees or branches | Asked at the start of a project's first change unless already stated; the answer persists for later changes (added 2026-11-24) |

## Decisions — my calls (check these)

| Decision | Choice | Alternative considered | Why |
|----------|--------|------------------------|-----|
| Repo shape | One repo `keel` = the marketplace, plugins under `plugins/` with relative-path sources | Repo per plugin | Relative-path plugins auto-load from the clone with no install step; one release versions everything |
| Distribution | Projects declare `keel` in `.claude/settings.json` as a `github` source with `"ref": "stable"`, `"autoUpdate": true`, and enable their plugins; no `version` in plugin manifests | Per-project pinned tags | Marketplace copies are per user, so per-project pins conflict; a `stable` channel gives automatic updates with a release gate |
| Plugin set | `keel-core` + `keel-spring-boot`, `keel-ios`, `keel-postgres`, `keel-kafka`, `keel-keycloak`, `keel-otel` | One big plugin | Projects enable only their stack; stack plugins evolve independently |
| Dependencies | Every stack plugin depends on `keel-core`; `keel-core` depends on `superpowers@claude-plugins-official` (version range) | Document it only | Enabling a stack pulls in the workflow; Superpowers upgrades are deliberate |
| Router | `keel-core` SessionStart hook injects the routing table + project state; the scaffolded root `CLAUDE.md` repeats the routing in a short section | Rely on skill descriptions | Superpowers treats project instructions as overriding its defaults; state tells Claude where it is |
| Guides → skills | Each guide section becomes a skill (`SKILL.md` ≤ 150 lines) or a reference file; skills carry `paths:` for their component | Keep one guide per stack | Small, targeted context instead of a 1,400-line read |
| Project-side guidance | `add-component` writes thin `<component>/CLAUDE.md` + `.claude/rules/<component>/*.md` (rules digest, pointers to skills) | Ship them via plugin | Plugins can't ship them; scaffolding keeps them current per Keel version (`keel-core:upgrade` refreshes them) |
| Product design | Living `docs/specs/product.md` (invariants summary, component map, architecture, capability list) + `roadmap.md`; edited in the PR of the change that alters them; root `CLAUDE.md` §1 stays the authoritative invariants | Product changes as change folders | It's prose, not requirements; the slice design records why it changed |
| Quick lane coverage | `specs.py coverage --since <base>` diffs capability specs against the base branch | A change folder | Matches your "no folder" decision while keeping the scenario → test gate |
| Capability-spec guard | Hook allows direct edits **unless** an active change folder has a delta for that capability | Always block | Quick lane needs direct edits; a concurrent slice needs protection |
| Always-on principles | The scaffolded root `CLAUDE.md` carries the shared principles (operating principles, reliability, observability, security, Definition of Done, AI failure modes) above the project's own invariants; `keel-core:upgrade` refreshes the Keel-owned part | Inject via SessionStart or a skill | `CLAUDE.md` is always loaded, reaches subagents, and Superpowers treats it as overriding; skills load only when judged relevant |
| Choosing the lane | The router tells Claude to size work the way `superpowers:brainstorming` does: a quick, clear task or small behaviour change → `keel-core:quick-change` (or plain TDD if no behaviour changes); anything needing a written design → slice | A separate classifier | Reuses Superpowers' sizing; the user can override in one word |
| Tooling location | `specs.py` moves into `keel-core/bin/keel-specs` (on PATH); projects no longer carry a copy | Copy per project | One source, versioned with Keel |
| Memory layout | `.keel/memory/current.md` (snapshot, overwritten) + `.keel/memory/YYYY-MM-DD.md` (append-only daily log) | One file per session | The snapshot makes recovery one read; dated logs keep the history without growing one file forever |
| Memory merges | `.gitattributes` marks daily logs `merge=union` (built-in, keeps both sides); `current.md` is excluded and rewritten by `definition-of-done` after a merge | Per-branch memory files | Append-only logs never conflict; a stale snapshot is corrected at the next step |
| Memory commits | Checkpoints ride along with normal commits (files on disk already survive a session ending); slice branches are squashed, so `main` stays clean | A commit per checkpoint | No commit noise |
| Builder check | A read-through before handover (no subagent unless you ask) | Subagent | Same as previous designs |

## Architecture

### The marketplace repo

```
keel/
├── .claude-plugin/marketplace.json     # name "keel"; allowCrossMarketplaceDependenciesOn: ["claude-plugins-official"]
├── plugins/
│   ├── keel-core/
│   │   ├── .claude-plugin/plugin.json  # dependencies: superpowers@claude-plugins-official
│   │   ├── skills/                     # workflow skills (below)
│   │   ├── agents/                     # spec-reviewer (also covers spec to plan; no separate plan agent)
│   │   ├── hooks/hooks.json            # SessionStart router, capability guard, Stop check
│   │   ├── bin/keel-specs              # check · pins · coverage [--since] · archive
│   │   └── assets/                     # project skeleton, spec/plan/contract templates, root CLAUDE.md template
│   └── keel-<stack>/
│       ├── .claude-plugin/plugin.json  # dependencies: keel-core
│       ├── skills/<topic>/SKILL.md     # paths: ["<component>/**"], + references/
│       ├── agents/implementer.md, reviewer.md   # skills: [preloaded stack skills]
│       ├── hooks/hooks.json            # Edit/Write digest for <component>/**
│       └── assets/component/           # what add-component writes: <component>/CLAUDE.md, .claude/rules/<component>/, build skeleton
├── docs/
│   ├── design/                         # this design and later Keel designs
│   ├── plans/                          # Keel implementation plans
│   ├── guides/                         # how to use Keel (below)
│   └── history/                        # Templates-era designs and plans
├── tests/                              # keel-specs unit tests, hook tests, skill trigger evals
└── README.md
```

### Framework vs project

| Lives in **Keel** (versioned, shared) | Lives in **each project** (unique) |
|---------------------------------------|------------------------------------|
| Workflow, routing, and spec skills; review agents | Root `CLAUDE.md`: product summary, **invariants**, short workflow section |
| Checkpoint and restore logic (`keel checkpoint`, session-start restore, Stop reminder) | `.keel/memory/` (current snapshot + daily logs), `.gitattributes` |
| Stack guide skills, implementer/reviewer agents, digest hooks | `docs/specs/product.md`, `roadmap.md`, `capabilities/`, `changes/` |
| `keel-specs` tool, templates, scaffolding assets | `docs/plans/`, `docs/contracts/` (+ fixtures), `docs/adr/`, `docs/runbooks/` |
| Generic principles (DRY/KISS/SOLID, reliability, observability, security) — source of the Keel-owned part of root `CLAUDE.md` | Component folders and their thin `CLAUDE.md` + `.claude/rules/<component>/` (written by scaffold) |
| | `.claude/settings.json`: Keel marketplace (`stable`, auto-update), enabled plugins |
| | `.keel/preferences.json`: worktree-or-branch choice |
| | Project-specific additions to rules (marked, preserved by `upgrade`) |

### Project templates — everything copied into a project

Every file a project needs is a template in Keel, filled in by a skill, never hand-copied. Files Keel keeps
current use marker blocks: content between `<!-- keel:begin -->` and `<!-- keel:end -->` (or `# keel:begin` /
`# keel:end` in YAML/shell) is Keel-owned and refreshed by `keel-core:upgrade`; everything outside is
project-owned and never touched.

| Written by | File in the project | Template in Keel | Keel-owned part |
|------------|--------------------|------------------|-----------------|
| `new-project` | `CLAUDE.md` | `keel-core/assets/project/CLAUDE.md` | Shared principles, workflow + routing, Definition of Done, AI failure modes (marker block); project summary + invariants are project-owned |
| `new-project` | `.claude/settings.json` | `keel-core/assets/project/settings.json` | `extraKnownMarketplaces.keel` (`github` source, `ref: stable`, `autoUpdate: true`), `enabledPlugins` |
| `new-project` | `.keel/memory/current.md` (initial: phase "product design", next step "/keel-core:product-design"), `.gitattributes` | `keel-core/assets/project/` | `.gitattributes` memory rules block |
| `new-project` | `README.md`, `.gitignore`, `dev.sh` | `keel-core/assets/project/` | `dev.sh` component list block |
| `new-project` | `docs/specs/{README.md, product.md, roadmap.md}`, `capabilities/`, `changes/archive/` | `keel-core/assets/project/docs/specs/` | `README.md` (lifecycle, review checklist) |
| `new-project` | `docs/plans/README.md`, `docs/contracts/README.md` + `fixtures/`, `docs/adr/README.md`, `docs/runbooks/README.md` | `keel-core/assets/project/docs/` | Whole file (conventions) |
| `new-project` | `.github/workflows/keel.yml` (spec gates) | `keel-core/assets/project/ci/` | Whole file; component jobs added by `add-component` |
| `change-spec`, `quick-change`, `plan-inputs` | Design, delta, capability spec, plan header, contract | `keel-core/assets/templates/` (from Templates `_templates/`, `_TEMPLATE.md`) | — (filled once) |
| `add-component` | `<component>/CLAUDE.md` | `keel-<stack>/assets/component/CLAUDE.md` | Process, non-negotiables, commands, skill index |
| `add-component` | `.claude/rules/<component>/*.md` (with `paths:`) | `keel-<stack>/assets/component/rules/` | Rules digest |
| `add-component` | Build skeleton — server: `build.gradle`, `settings.gradle`, `config/checkstyle/`, `src/` layout, `ArchitectureBoundaryTest`, `IntegrationTestBase`, `application.yml`, `Dockerfile`, `scripts/smoke.sh`; app: `project.yml`, `.swiftlint.yml`, `scripts/coverage.sh`, `Packages/` skeleton; db/queue/iam/obs: `docker-compose.yml` + their source-of-truth files | `keel-<stack>/assets/component/skeleton/` | — (project-owned after creation) |
| `add-component` | CI job, `dev.sh` entry, `enabledPlugins` entry, `product.md` component map row | `keel-<stack>/assets/component/` | Their marker blocks |

Content comes from the Templates repo (root/component `CLAUDE.md`, infra `CLAUDE.md`s, spec/plan/contract
templates, `dev.sh`), reshaped so detail lives in skills and the copied files stay short.

### Instructions for using Keel

Shipped in the `keel` repo and kept accurate by Keel's own Definition of Done:

| Doc | Covers |
|-----|--------|
| `README.md` | What Keel is; prerequisites (Superpowers); using it in a project — nothing to install: open a project whose settings reference Keel and trust the folder; starting a new project (one-time `claude plugin marketplace add <owner>/keel` + `/keel-core:new-project`); how updates arrive; quick start |
| `docs/guides/getting-started.md` | New project → product design → first component → walking-skeleton slice, step by step with the exact prompts |
| `docs/guides/workflow.md` | The routing table, slice lifecycle, quick lane, loops, what each gate checks |
| `docs/guides/adding-a-component.md` | What `add-component` writes and how to customise project-owned parts |
| `docs/guides/releasing-and-upgrading.md` | Releasing Keel (`main` → CI → fast-forward `stable` + tag + CHANGELOG); how projects receive it; running `keel-core:upgrade` after a major release; rolling back by resetting `stable` |
| `docs/guides/adding-a-stack.md` | Building a new stack plugin from the template plugin, splitting a guide into skills, evals |
| `plugins/<plugin>/README.md` | Each plugin's skills, agents, hooks, and assets |
| `/keel-core:help` skill | In-session: shows project state, the routing table, and the next step |

### Project layout

After `keel-core:new-project`: root `CLAUDE.md`, `.claude/settings.json`, `docs/{specs,plans,contracts,adr,runbooks}`,
`dev.sh`, `README.md`. After `keel-core:add-component server` (driven by the product design): `server/` with
its `CLAUDE.md`, `.claude/rules/server/`, build skeleton, quality gates, walking-skeleton test, `dev.sh` entry,
`enabledPlugins` += `keel-spring-boot@keel`.

## The workflow

### Routing table (injected at session start; repeated in root `CLAUDE.md`)

| Situation | Skill | From |
|-----------|-------|------|
| New product, or the product's shape changes | `keel-core:product-design` (runs `superpowers:brainstorming`; writes `product.md`, `roadmap.md`, invariants; triggers `add-component`) | Keel → Superpowers |
| A component is added by the design | `keel-core:add-component <stack>` | Keel |
| Starting a slice | `superpowers:brainstorming` → write-up via `keel-core:change-spec` (design + deltas + contracts, `keel-specs check`) | Superpowers → Keel |
| Approved slice spec | `superpowers:writing-plans` + `keel-core:plan-inputs` (pins, scenario coverage, guide sections per task) | Superpowers + Keel |
| Implementing | `superpowers:using-git-worktrees`, `superpowers:subagent-driven-development` using `keel-<stack>:implementer` agents, `superpowers:test-driven-development` | Superpowers + stack |
| Any workflow step completes, or the user says "checkpoint" | `keel-core:checkpoint` (every Keel skill also checkpoints at its own transitions) | Keel |
| Small behaviour change | `keel-core:quick-change` (edit capability spec + contracts → TDD → `coverage --since` → review) | Keel |
| No behaviour change (refactor, fix to spec) | `superpowers:test-driven-development` (regression test first) → review | Superpowers |
| Bug / unexpected behaviour | `superpowers:systematic-debugging` | Superpowers |
| Review | `superpowers:requesting-code-review` + `keel-core:spec-reviewer` agent (spec→plan, plan→code, **spec→code**) + `keel-<stack>:reviewer` | Superpowers + Keel |
| Finishing | `keel-core:definition-of-done` (coverage, archive, DoD) → `superpowers:finishing-a-development-branch` | Keel → Superpowers |

Loops: a failing pin, spike result, review finding, or change of mind sends work back to the right step through
an Amendment (slice) or a spec edit (quick lane); the router reports the current state so the loop is visible.

### Guidance on every edit

| Layer | Mechanism | Enforced or reliable? |
|-------|-----------|------------|
| 1 | Plan tasks name guide skills/sections; Superpowers copies task text into subagent briefs | Yes, when planned (spec review checks) |
| 2 | `<component>/CLAUDE.md` + `.claude/rules/<component>/*.md` load on first read in the folder | Yes |
| 3 | Stack hook on `Edit|Write` for `<component>/**` adds a short rules digest | Best effort: a digest shown with the tool result, not enforced |
| 4 | Stack skills with `paths:` auto-load for matching files | Likely — Slice 0 verifies in subagents |
| 5 | `keel-<stack>:implementer` / `:reviewer` preload stack skills | Likely — Slice 0 verifies the controller selects them |

### Session memory

| | |
|-|-|
| **Snapshot** `.keel/memory/current.md` | Overwritten at each checkpoint: phase (product · slice · quick change · ad hoc), active change + branch, current step, last completed, next step, open questions, pending decisions, and the path of the Superpowers execution ledger when a plan is running |
| **Log** `.keel/memory/YYYY-MM-DD.md` | One timestamped entry per checkpoint: what happened, decisions and why, what's next |
| **Written by** | `keel checkpoint` (CLI, deterministic file handling) called from every Keel skill at its transitions — brainstorm started/paused, spec approved, plan written, task completed, review done, archived, quick change done — and from `/keel-core:checkpoint` on demand |
| **Safety net** | A `PostToolUse` counter (in `${CLAUDE_PLUGIN_DATA}`, per session) tracks edits since the last checkpoint; the Stop hook asks for a checkpoint once when the count passes a threshold (default 15), then not again until the next checkpoint resets it |
| **Restored by** | The SessionStart hook (`startup`, `resume`, `clear`, `compact`) injects `current.md` and the last entries of the latest log alongside the routing table; `keel state` shows the same |
| **Rules** | Memory holds workflow state and decisions only — never secrets, tokens, PII, or user data (stated in the `checkpoint` skill and root `CLAUDE.md`). It complements, not replaces, Superpowers' execution ledger and Claude Code's auto memory |

### Enforcement

- **Hooks (keel-core):** SessionStart router + state + memory restore; capability-spec guard (above); Stop hook
  gates `keel-specs check` errors and asks for a checkpoint when edits since the last one pass the threshold;
  PostToolUse edit counter.
- **Hooks (stacks):** digest on edit; stack-specific denials where cheap and unambiguous (e.g. `server` domain
  package importing Spring is caught by ArchUnit, not a hook — hooks only for what tests can't catch).
- **CI in every project:** `keel-specs check`, `pins`, `coverage` (active + archived-in-PR, `--since` for quick
  changes), component gates (`./gradlew check`, `coverage.sh`).

## Versioning & distribution

- **Channels:** work lands on `main`; a release fast-forwards the `stable` branch and adds a tag `vX.Y.Z` plus a
  CHANGELOG entry. Projects follow `stable` only.
- **Project settings** (written by `new-project`):

```json
{
  "extraKnownMarketplaces": {
    "keel": { "source": { "source": "github", "repo": "<owner>/keel", "ref": "stable" }, "autoUpdate": true }
  },
  "enabledPlugins": { "keel-core@keel": true, "keel-spring-boot@keel": true }
}
```

- **What a user does:** nothing per project beyond trusting the folder; updates arrive in the background and
  apply on the next session. A new machine needs nothing beyond Claude Code and Superpowers.
- **Breaking changes:** major version, CHANGELOG migration notes, and `keel-core:upgrade` refreshes each project's
  Keel-owned marker blocks the next time you work in it (the SessionStart router flags a pending upgrade).
- **Rollback:** reset `stable` to the previous tag; projects pick it up on their next update.
- **Keel's own CI:** `keel-specs` tests, `claude plugin validate --strict` for the marketplace and every plugin,
  hook tests, skill trigger evals — all required before `stable` moves.

## Delivery slices

| Slice | Delivers | Acceptance |
|-------|----------|------------|
| 0 Spike | Throwaway plugin + sample repo; `InstructionsLoaded` logging | Report: do path skills load in subagents; does the SDD controller use a named agent when told; hook digest visible in subagents |
| 1 Walking skeleton | `~/Workspace/keel` git repo + marketplace; README + getting-started, workflow, adding-a-component, releasing-and-upgrading guides + `help` skill; `keel-core` (router, new-project, add-component, change-spec, plan-inputs, quick-change, spec-review, definition-of-done, `keel-specs`, guard + Stop hooks; session memory: `keel checkpoint`, restore, edit counter, `checkpoint` skill); `keel-spring-boot` (guide → skills, agents, digest hook, component assets); sample project | On the sample project: product design → add server → one slice end to end and one quick change, each with guidance verified by logs and gates green; a fresh session following only `getting-started.md` reproduces the setup; a session ended mid-slice resumes from `.keel/memory` in a new session |
| 2 iOS | `keel-ios` (done: built per `docs/design/2026-12-08-slice-2-ios-design.md`; the acceptance run is Task 13 of its plan) | Sample project adds `app/`; one slice + one quick change |
| 3 Data & infra | `keel-postgres`, `keel-kafka`, `keel-keycloak`, `keel-otel` (part 1 done: component foundation and `keel-postgres`; part 2 done: `keel-otel` and shared wiring; part 3 done: `keel-kafka`; part 4 done: `keel-keycloak`) | Each scaffolds its folder and guides edits in it |
| 4 Authoring | `adding-a-stack.md` + template plugin + trigger-eval harness | A new stack plugin built from the guide passes validate + evals |
| 5 Retire Templates | Templates README points to Keel | — |

### Reference-app proof (after Slice 3)

Once Slices 2 and 3 cover the stacks the author's reference app uses, prove Keel on real work before calling the
framework settled:

1. Migrate the author's reference app to Keel (project layout, specs, components, `keel upgrade` as the app moves
   between Keel versions).
2. Run one slice through the workflow end to end, with recorded evidence: `.keel/evidence` for the lane's gated steps,
   any user-recorded overrides, and the review results.
3. Hold an independent review, by someone or something that did not run the slice, that the workflow and tools worked
   as expected: the gate, the hooks, the skills, the stack agents and the evidence trail. Findings become fixes or
   documented known limits.

Acceptance: the evidence and the review exist in the repository's history, and the review's findings are resolved or
listed in the changelog.

### Later (unscheduled)

| Feature | Delivers | Starting point |
|---------|----------|----------------|
| Cross-tool support | Keel usable from coding tools other than Claude Code, through a small adapter per tool (the approach Superpowers uses), covering hooks, plugin paths, user questions, install and path-scoped guidance | `keel`, `keel-specs`, the spec format and model tiers are already tool-neutral. Needs its own brainstorm when picked up; no commitment to timing |
| Keel's own CI on GitHub | `.github/workflows/ci.yml` runs on every push and PR, as the release guide assumes | The workflow is active, but GitHub has started no run since the repo went public (0.1.0, 0.1.1); check the repo's Actions tab and the account's Actions settings first |
| Command-aware hook | The local hook judges a shell command by what it runs, not by pattern-matching its text, so chained, quoted and variable-built commands that name a gated step or `.keel/overrides` are caught | `plugins/keel-core/hooks/workflow_guard.py` matches patterns today and says so; `keel gate` in CI is the second line for gates, but not for who recorded an override |
| Leaner stack reviewer | The stack reviewer loads only the stack skills a change touches, not all of them | `keel-spring-boot:reviewer` preloads all 12 stack skills; measure its context cost on a real change first |
| App telemetry to `obs` | Crash, hang and metric data from the app (MetricKit or an OpenTelemetry Swift SDK) reaching the local `obs` | Only when wanted; builds on keel-ios and keel-otel (Slice 2 design) |
| Release pipeline for the app | Signing, provisioning, fastlane and TestFlight upload | Only when an app ships; the `tooling-and-release` skill teaches the guide's §20, nothing is built |
| An `add-package` generator | A command that adds a Data or Feature package with the layering rules applied | Builds on the layering check (`scripts/check-layers`), approach B in the Slice 2 design |
| Keychain session after reinstall | A first-launch marker so a session left in the Keychain by a deleted app is not reused after reinstall (Keychain items outlive the app) | Only when wanted (Slice 2 deferred follow-up) |
| Deep link buffered across sign-in | A link opened while signed out is kept and followed after sign-in | Today it is dropped; only when wanted (Slice 2 deferred follow-up) |
| Postgres row-level security | Tenant isolation enforced by the database (`ENABLE ROW LEVEL SECURITY` and a policy on the tenant column, with the tenant set per transaction) | Only when a product has tenants; builds on keel-postgres's two roles (Slice 3 design) |
| Flyway lock timeout after a Flyway bump | Migrations keep running with `lock_timeout` 5s after Flyway 13 deprecates `FLYWAY_INIT_SQL`/`init-sqls` | Before any Flyway bump, add an e2e assertion that migrations run with `lock_timeout` 5s (a migration storing `current_setting('lock_timeout')`), or move the setting to an `afterConnect` callback |
| Postgres vacuum and fill-factor tuning | Per-table autovacuum settings and `fillfactor` for very busy, update-heavy tables | Only when measured; `pg_stat_statements` and `pg_stat_user_tables` from the Slice 3 local Postgres show where |
| Continuous profiling | Profiles (for example Pyroscope) alongside traces, metrics and logs in the local `obs` backend | Only when a product needs it; builds on the keel-otel Collector and LGTM (Slice 3 part 2 design) |
| Probe host ports when adding a component | `keel add-component` skips ports already in use on the machine (another Keel project's `obs` or database), not only those recorded in this project | `allocate_ports` in `keel_scaffold.py` checks this project's `ports` only, so two projects on one machine get the same defaults; probing makes scaffold tests machine-dependent, so it needs an injectable probe |
| A Kafka web UI | A browser view of topics, messages, consumer groups and schemas for the local broker | Only when wanted; builds on the keel-kafka broker and registry (Slice 3 part 3 design) |
| Other sign-in providers | Sign-in through Google, Apple and similar providers in the local realm | Only when a product needs it; builds on the keel-keycloak realm (Slice 3 part 4 design) |
| Login and email theming | A branded login page and emails in the local realm | Only when a product needs it; builds on the keel-keycloak realm |
| Custom Keycloak extensions | Keycloak extensions (SPIs) loaded into the local Keycloak | Only when a product needs one; the keel-keycloak compose file is the place |
| Several `iam` components | More than one Keycloak component in one project | Only when a product needs it; `keel suggest-component` and the shared record already allow several folders |
| Applying the realm without a restart | A realm edit reaches the running Keycloak without `dev.sh down` and `up` | Only when restarts hurt; approach B in the Slice 3 part 4 design |
| Production Collector deployment | The Collector deployed beyond local compose (sizing, TLS, authentication, a production backend) | Only when a product ships; `obs/collector.yaml` swaps the backend by `exporters` alone |

## Open risks

| Risk | Owner |
|------|-------|
| Path-matched plugin skills may not auto-load inside subagents | Slice 0 (fallback: layers 1–3 + preloading agents) |
| SDD controller may not dispatch named stack agents | Slice 0 (fallback: router instruction + task briefs naming skills) |
| Superpowers changes behaviour across versions | `keel-core` dependency version range; upgrade deliberately |
| Cross-marketplace dependency support varies by Claude Code version | Slice 1 verifies; fallback: project settings enable Superpowers explicitly |
| Auto-fetch of project-declared marketplaces needs the trust dialog (not shown in cloud sessions) | Documented in README; cloud sessions add the marketplace at user level |

## Builder's discretion

- Exact skill boundaries when splitting each guide, within the ≤ 150-line `SKILL.md` budget.
- Digest wording (factual statements, not imperatives — imperative hook text can trip injection defences).
- Hook implementation language (shell or Python, stdlib only).
- Sample project domain.
