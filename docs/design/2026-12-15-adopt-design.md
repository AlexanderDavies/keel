# Adopt: bringing an existing project under Keel — Design

- **Date:** 2026-12-15
- **Status:** Approved 2026-12-15, with amendment 1

| Amendment | Date | Change |
|-----------|------|--------|
| 1 | 2026-12-15 | Both modes, per the user: merge (never overwrite, the default) and overwrite (`--overwrite`: Keel's version replaces every file Keel writes). Cloak uses overwrite. |
- **Builds on:** `main` at 47e0969 (release 0.1.4), `docs/design/2026-11-02-keel-framework-design.md`
  ("Reference-app proof (after Slice 3)")
- **First user:** the author's reference app, Cloak (`~/Workspace/Cloak`): Spring Boot server, Postgres, Kafka,
  Keycloak, OTel and an iOS app, built with Superpowers before Keel existed.

## Why

Keel can only start from an empty folder. `keel new-project` and `keel add-component` refuse to overwrite a file and
refuse a folder that exists, so a product built before Keel cannot use it at all. The framework design's
reference-app proof begins "Migrate the author's reference app to Keel", and nothing in Keel does that. Doing it by
hand would leave every later adopter to repeat the same steps and make the same mistakes.

## Goals

1. **`keel adopt`** writes Keel's project files into an existing repository. It never overwrites a project's own
   file: a missing file is written, a Markdown file that lacks Keel's blocks gets them appended, and any other
   conflict is reported and left alone unless the user names it in `--replace`.
2. **`keel add-component --adopt`** records an existing folder as a component of a stack. Keel writes its own files
   (the component `CLAUDE.md` blocks, the rules, the CI job, the `dev.sh` entry, the product row and the stack record)
   but never the skeleton. Skeleton files the folder lacks are listed as `ABSENT`, and `--take <path>` copies a named
   one in. `--port name=value` records the ports the component already uses.
3. **`/keel-core:adopt`** walks the user through it: inventory, components, wiring as it already is, the product
   design from the existing docs, current behaviour as capability specs (from the project's own history), tagged
   tests, a whole-folder audit by each stack reviewer, and one reviewed PR in the `feature` lane.
4. **Nothing else changes** for projects created with `new-project`: `adopt` is a new path, and `add-component`
   without `--adopt` behaves as before.
5. **The reference-app proof runs on it**: Cloak is adopted with these tools, and every problem found on the way is
   fixed in Keel or listed as a known limit.

## Non-goals

- Restructuring an adopted component to match the skeleton (for Cloak: the iOS package split, CocoaPods →
  SwiftPM, a Collector in front of `otel-lgtm`). The audit finds these, and the roadmap carries them as their own
  changes.
- Detecting stacks automatically beyond a suggestion. The user confirms each folder's stack.
- Adopting a project that is a monorepo of several Keel projects.

## Anti-goals

| Failure | Guardrail |
|---------|-----------|
| Adoption destroys the project's own files | No file is ever overwritten without `--replace`; tests check every existing file is unchanged byte-for-byte unless named |
| The project ends up half Keel and half not | `keel state` lists components still in the old layout and docs not yet moved; the adopt skill ends only when `keel-specs check`, coverage and `keel gate` pass |
| Ports or wiring recorded wrong, then `dev.sh`/CI break | `--port` records the real ports; the adopt skill reads each compose file and config before recording; the component gate runs before commit |
| History is lost | Past designs become archived changes and past plans become plans, through `keel-specs archive`, so `capabilities/` is built the same way Keel builds it for a new project |
| The audit becomes a rewrite | Findings are sorted into "fix now (no-behaviour-change)" and "roadmap"; nothing structural lands in the adoption PR |

## Decisions — yours (2026-12-15)

1. Build adoption into Keel, not by hand in Cloak.
2. Audit the code and fix the contained findings now; restructures go on the roadmap.
3. Convert the old Superpowers specs and plans into archived changes and Keel plans.
4. Land every change through PRs you review; Keel is released only after you say the PR is merged.

## Decisions — my calls (check these)

1. **Merge, don't overwrite.** A Markdown file or `.gitattributes` without Keel's blocks gets the missing blocks
   appended at the end. In Markdown, the reader is Claude and order matters little, and the adopt skill then rewrites
   the project-owned part around them. Script and YAML files (`dev.sh`, `keel.yml`) cannot be appended to safely, so
   they are `CONFLICT` unless `--replace` names them. The old file stays in git history.
2. **Adoption runs in the `feature` lane.** Each converted past design is a change folder added on the branch and then
   archived, so `keel gate`'s spec, plan, coverage and archive steps check the adoption exactly as they check a
   feature. Coverage means existing tests get `spec:` tags, and a scenario with no test gets one or is listed in the
   audit.
3. **`ABSENT` and `--take`, not a full skeleton.** The skeleton is the shape of a new component, not a target to copy
   over working code. Keel tooling that CI needs (`check-layers`, `realm-check.py`, `topics-lib.sh`, the Collector
   files) is taken only when the component can run it. Otherwise the adopted CI job is edited in its block
   (`components`, which `keel upgrade` never touches).
4. **Old guides are replaced by the skills.** Guidance in a component's old `CLAUDE.md` or architecture guide that a
   stack skill now carries is deleted. What is specific to the project (Cloak's E2EE and privacy mapping, for example)
   moves into the project-owned part of that `CLAUDE.md`.
5. **`keel state` on a folder with code but no `.keel/project.json`** says "Not a Keel project. To create one here:
   `/keel-core:new-project` (empty folder) or `/keel-core:adopt` (existing code)."

## Design

### 1. `keel adopt`

```
keel adopt --name <app> --base-pkg <pkg> [--replace <path>]...
```

It plans `assets/project` the way `new-project` does. Per target:

| Target | Result | Line |
|--------|--------|------|
| missing | written | `WROTE <path>` |
| exists, identical | nothing | — |
| exists, asset has Keel blocks, file has none, Markdown or `.gitattributes` | missing blocks appended | `MERGED <path> (+<ids>)` |
| exists, file already has some of the asset's blocks | the missing ones appended | `MERGED …` |
| exists, other | untouched | `KEPT <path>` (no blocks in the asset) or `CONFLICT <path>` (asset has blocks) |
| named in `--replace` | Keel's version written | `REPLACED <path>` |

`--overwrite` turns every `MERGED`, `KEPT` and `CONFLICT` row into `REPLACED`: Keel's version of each file it writes,
the project's own content dropped (git history keeps it; the adopt skill carries what matters into the project-owned
sections). It never deletes a file Keel does not write.

Refuses when `.keel/project.json` exists ("already a Keel project; use `keel upgrade`") or when any `CONFLICT`
remains (nothing is written: all or nothing). Writes `project.json` with `adopted: true` and the default branch, then
records delivered blocks.

### 2. `keel add-component --adopt`

```
keel add-component <folder> --plugin <id> --assets <dir> --adopt [--port name=value]... [--take <path>]...
```

- The folder must exist and must not already be a component.
- Skeleton files are not written. Each one the folder lacks is reported `ABSENT <path>`. `--take` writes the named
  ones (skeleton-relative paths after rendering), never over an existing file.
- The component `CLAUDE.md` follows the merge rule above. The rules files and the product row are written as usual
  (a rules clash is an error).
- `--overwrite` replaces the component `CLAUDE.md` and rules files with Keel's, and lets `--take` replace an
  existing file. It still never writes the whole skeleton over the folder: only the paths named in `--take`.
- `--port` overrides the allocated host ports (unknown names are refused). The allocation still refuses a port
  that is taken by another component.
- The stack record and `components` are written as usual, with `adopted: true` on the stack record.
- `stack.json` may list `adopt_hints`: files whose presence identifies the stack (`build.gradle` + `spring-boot`,
  `docker-compose.yml` + `postgres`, …). `keel suggest-component --adopt` prints `<folder> <plugin>` per match.

### 3. `/keel-core:adopt`

1. Preconditions: a git repository, a clean tree, the default branch up to date with its remote. Ask the isolation
   preference. Branch `feature/<date>-adopt-keel`, `keel lane set feature`.
2. Ask the mode with `AskUserQuestion`: **Merge** (Keel's blocks added, the project's files kept) or **Overwrite**
   (Keel's files replace the project's; the skill moves what is specific to the product into §1/§2 first).
   `keel adopt` with `--overwrite` or not. Show every `KEPT`/`CONFLICT` and ask about each `CONFLICT` (replace, or merge by hand). Commit.
3. Components: `keel suggest-component --adopt` and a read of each top-level folder. Ask the user to confirm the
   stack and folder in one table. For each confirmed one (databases, then servers, then shared, then apps):
   `keel enable-plugin`, then `/reload-plugins` once for all of them. Then read its compose file and config for the
   ports, run `keel add-component --adopt`, decide `--take` from the `ABSENT` list, and edit its CI job and `dev.sh`
   entry inside the `components` block so they run this folder's real build. Run the component's gate and commit.
4. Wiring as it is: record each existing link with `keel wiring record` (no wire skill runs; the wire skill's
   checklist joins the audit).
5. Product: `/keel-core:product-design` from the existing docs. It writes `CLAUDE.md` §1 (invariants) and §2 (project
   notes), `product.md` and `roadmap.md` (done slices ✅, planned ones as rows). Delete what Keel's blocks now carry.
6. History: for each past design in date order, a change folder (`design.md` in Keel's format, a delta per
   capability, contracts already in `docs/contracts/`), its plan in `docs/plans/` with `**Change:**`, then
   `keel-specs archive`. The old files are removed in the same commit, so git shows them as moved.
7. Coverage: tag the existing tests that prove each scenario; write a test for a scenario that has none, or list it in
   the audit for the user to decide.
8. Audit: per component, the stack reviewer over the whole folder (not a diff), plus each wire skill's checklist.
   Findings are written into the adoption's last change, `adopt-keel` (`design.md`, Findings), sorted into
   **fix now** (follow-up PRs in the `no-behaviour-change` lane) and **roadmap** (rows in `roadmap.md`).
9. Review and finish as a feature: `/keel-core:definition-of-done`, then `superpowers:finishing-a-development-branch`.

### 4. `keel state` and help

Covered by "my calls" 5. `/keel-core:help` offers both paths.

## Testing

- `tests/test_adopt.py`: every row of the §1 table. All-or-nothing on `CONFLICT`. Refusal on an existing
  `project.json`. Byte-for-byte untouched files. `--replace`. `adopted` recorded.
- `--adopt` for each stack: `ABSENT` lists, `--take`, `--port` (override, unknown name, clash), merge of the
  component `CLAUDE.md`, the CI job and `dev.sh` entry inserted, the stack record, `keel upgrade` afterwards
  refreshing only blocks.
- `adopt_hints` detection on fixture folders.
- `keel gate` on an adoption-shaped branch (two changes added and archived) passes. One unarchived change fails.
- Docs test: the new skill and command appear in the routing, README and guides.

## Acceptance

Cloak adopted on `feature/<date>-adopt-keel` with Keel from this branch (`--plugin-dir`): `keel-specs check`,
`keel-specs coverage` for each converted change, each component's gate and `keel gate` green, PR reviewed. Every
Keel issue met on the way is written into `docs/history/<date>-reference-app-adoption.md` with its fix or as a known
limit.

## Open risks

- Old designs don't map one-to-one to capabilities. Mitigation: deltas are written per capability. A design that
  only documents a guide (Cloak's iOS-architecture-guide spec) becomes no change, and is noted in the history file.
- Cloak's iOS CI needs CocoaPods on a macOS runner, which Keel's iOS job does not install. The adopted job is edited
  in its block, and this is listed as a known limit until the iOS restructure lands.
