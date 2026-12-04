# Combined Spec Format Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the Templates a combined spec format — living OpenSpec-style capability specs, per-change Superpowers-depth designs with requirement deltas, detailed plans with pinned inputs and scenario coverage — enforced by `scripts/specs.py` and a spec review checklist.

**Architecture:** Plain Markdown conventions under `docs/specs/` and `docs/plans/`, steered through root `CLAUDE.md` (Superpowers only, no OpenSpec CLI). One stdlib-only Python script provides `check`, `pins`, `coverage`, `archive`, tested with `unittest` against temporary directories and temporary git repos.

**Tech Stack:** Markdown; Python 3.9+ standard library (`argparse`, `dataclasses`, `pathlib`, `re`, `shutil`, `subprocess`, `unittest`, `tempfile`); git.

**Spec:** `~/Workspace/Templates-design/2026-11-02-combined-spec-format-design.md`

## Global Constraints

- Target root: `~/Workspace/Templates`. All paths below are relative to it.
- Python: standard library only; must run on Python 3.9 (use `from __future__ import annotations`; no `match`).
- Run tests with: `python3 -m unittest discover -s scripts/tests -v` (from the Templates root).
- Folders: `docs/specs/` and `docs/plans/` directly under `docs/`; `docs/superpowers/` is removed; contracts stay in `docs/contracts/`.
- Requirement syntax (verbatim): `### Requirement: <Name>`, body contains `SHALL`; `#### Scenario: <Name>` with bullets `- **WHEN** …` and `- **THEN** …` (`**GIVEN**`, `**AND**` allowed).
- Delta headings (verbatim): `## ADDED Requirements`, `## MODIFIED Requirements`, `## REMOVED Requirements`, `## RENAMED Requirements`; optional `## Purpose` (new capabilities only).
- REMOVED entries carry `**Reason:**` and `**Migration:**`. RENAMED entries are ``- FROM: `### Requirement: Old` `` / ``- TO: `### Requirement: New` ``.
- Archive applies in order RENAMED → REMOVED → MODIFIED → ADDED; MODIFIED is a complete replacement by name.
- Test tag (verbatim): `spec:<capability>/<scenario-slug>`; slug = lowercase, runs of non-alphanumerics → `-`, trimmed of `-`.
- Design required sections: `## Why`, `## What changes`, `## Goals / Non-goals / Anti-goals`, `## Locked decisions`, `## Testing`, `## Builder's discretion`; header has `**Status:**` and `**Version:**`.
- Budgets are **warnings**, never failures: design > 250 lines; `## Why` > 5 non-empty lines; scenario > 4 bullets.
- Plan header carries ``**Change:** `docs/specs/changes/<change>/` `` and a `## Pinned inputs` table `| Input | Version | Commit |` with backticked path and SHA.
- `pins` skips (info, exit 0) when the plan's change folder exists only under `changes/archive/`.
- Placeholder style in templates matches existing: `<App>`, `<!-- TEMPLATE: … -->`.

## Review Focus

1. **Headings inside fenced code blocks** (templates, examples) must not be parsed as requirements/scenarios — Task 1 test `test_headings_inside_code_fences_are_ignored`.
2. **Archive failing halfway** (second capability conflicts) must leave every file untouched — Task 3 test `test_archive_is_atomic_when_any_delta_conflicts`.
3. **`pins` outside a git repo or with an unknown SHA** must print a clear error and exit 1, never a traceback — Task 4 tests `test_pins_unknown_sha_is_error`, `test_pins_outside_git_repo_is_error`.
4. **Two scenario names slugging to the same value** in one capability must fail `check` — Task 2 test `test_duplicate_scenario_slugs_are_errors`.
5. **Tag prefix false positives** (`spec:orders/retry` satisfied by `spec:orders/retry-once`) must not count — Task 5 test `test_tag_must_match_whole_slug`.

---

## File map

| File | Responsibility |
|------|----------------|
| `scripts/specs.py` | Parsing, `check`, `archive`, `pins`, `coverage`, CLI |
| `scripts/tests/test_specs.py` | All unit tests for `specs.py` |
| `docs/specs/README.md` | Index, how the format works, **spec review checklist** |
| `docs/specs/roadmap.md` | Living roadmap template |
| `docs/specs/_templates/{design,delta-spec,capability-spec}.md` | Authoring templates |
| `docs/specs/capabilities/.gitkeep`, `docs/specs/changes/archive/.gitkeep` | Folder skeleton |
| `docs/plans/README.md`, `docs/plans/_templates/plan-header.md` | Plan conventions + header template |
| `docs/contracts/_TEMPLATE.md`, `docs/contracts/README.md` | Version / Specified by; spec-stage authoring |
| `CLAUDE.md` | Layout, workflow, DoD, gates, review |
| `server/CLAUDE.md`, `app/CLAUDE.md`, both `docs/ARCHITECTURE_GUIDE.md` | Process lines, test tags, checklists, path fixes |
| `README.md` | Tree, copy instructions, CI example |
| `docs/superpowers/` | **Deleted** |

---

### Task 0: Put the Templates under version control

**Files:** Create: `.gitignore`

- [ ] **Step 1:** `cd ~/Workspace/Templates && git init -b main`
- [ ] **Step 2:** Create `.gitignore` with `__pycache__/`, `*.pyc`, `.DS_Store`.
- [ ] **Step 3:** Commit the current state.

```bash
git add -A && git commit -m "chore: baseline templates before spec-format change"
```

Expected: one commit; `git status` clean. (The README copy instructions in Task 11 exclude `.git`.)

---

### Task 1: Spec and delta parsing

**Files:** Create `scripts/specs.py`, `scripts/tests/test_specs.py`

**Interfaces — Produces:**
- `slug(name: str) -> str`
- `@dataclass Scenario(name: str, lines: list[str])` — `lines` excludes the heading.
- `@dataclass Requirement(name: str, raw: str, body: str, scenarios: list[Scenario])` — `raw` is the full block from its `###` heading up to (not including) the next `###`/`##` heading; `body` is the text between the heading and the first scenario.
- `@dataclass Spec(header: str, purpose: str | None, requirements: list[Requirement])` — `header` is everything before `## Purpose` (or before `## Requirements` if no Purpose).
- `@dataclass Removal(name: str, reason: str | None, migration: str | None)`; `@dataclass Rename(old: str, new: str)`
- `@dataclass Delta(purpose: str | None, added: list[Requirement], modified: list[Requirement], removed: list[Removal], renamed: list[Rename], unknown_sections: list[str])`
- `parse_spec(text: str) -> Spec`; `parse_delta(text: str) -> Delta`
- Both parsers ignore lines inside ``` fences and strip trailing whitespace / `\r`.

- [ ] **Step 1: Write failing tests** in `scripts/tests/test_specs.py` (insert `scripts/` on `sys.path`, `import specs`):

```python
class SlugTests(unittest.TestCase):
    def test_slug_kebab_cases_names(self):
        self.assertEqual(specs.slug("Duplicate order is rejected!"), "duplicate-order-is-rejected")
        self.assertEqual(specs.slug("  Retry  once (429) "), "retry-once-429")

class ParseSpecTests(unittest.TestCase):
    SPEC = textwrap.dedent("""\
        # orders Specification

        - **Last changed by:** changes/archive/2026-01-01-x

        ## Purpose
        Orders can be placed.

        ## Requirements
        ### Requirement: Place order
        The system SHALL create an order.

        #### Scenario: Valid order
        - **WHEN** a valid order is submitted
        - **THEN** it is stored

        #### Scenario: Invalid order
        - **WHEN** quantity is zero
        - **THEN** it is rejected
        """)

    def test_parses_purpose_requirements_and_scenarios(self):
        spec = specs.parse_spec(self.SPEC)
        self.assertEqual(spec.purpose.strip(), "Orders can be placed.")
        self.assertEqual([r.name for r in spec.requirements], ["Place order"])
        self.assertEqual([s.name for s in spec.requirements[0].scenarios], ["Valid order", "Invalid order"])
        self.assertIn("SHALL", spec.requirements[0].body)
        self.assertTrue(spec.requirements[0].raw.startswith("### Requirement: Place order"))
        self.assertIn("Last changed by", spec.header)

    def test_headings_inside_code_fences_are_ignored(self):
        text = self.SPEC + "\n```markdown\n### Requirement: Not real\n#### Scenario: Nope\n```\n"
        self.assertEqual([r.name for r in specs.parse_spec(text).requirements], ["Place order"])

class ParseDeltaTests(unittest.TestCase):
    def test_parses_all_delta_sections(self):
        text = textwrap.dedent("""\
            ## ADDED Requirements
            ### Requirement: Cancel order
            The system SHALL cancel.
            #### Scenario: Cancel pending
            - **WHEN** pending
            - **THEN** cancelled

            ## MODIFIED Requirements
            ### Requirement: Place order
            The system SHALL create an order idempotently.
            #### Scenario: Replay
            - **WHEN** the same key is sent twice
            - **THEN** one order exists

            ## REMOVED Requirements
            ### Requirement: Legacy export
            **Reason:** unused
            **Migration:** none

            ## RENAMED Requirements
            - FROM: `### Requirement: Old name`
            - TO: `### Requirement: New name`
            """)
        d = specs.parse_delta(text)
        self.assertEqual([r.name for r in d.added], ["Cancel order"])
        self.assertEqual([r.name for r in d.modified], ["Place order"])
        self.assertEqual(d.removed, [specs.Removal("Legacy export", "unused", "none")])
        self.assertEqual(d.renamed, [specs.Rename("Old name", "New name")])
        self.assertEqual(d.unknown_sections, [])

    def test_unknown_level_two_sections_are_reported(self):
        d = specs.parse_delta("## CHANGED Requirements\n")
        self.assertEqual(d.unknown_sections, ["CHANGED Requirements"])
```

- [ ] **Step 2:** Run `python3 -m unittest discover -s scripts/tests -v` — Expected: FAIL (`ModuleNotFoundError: specs` / attribute errors).
- [ ] **Step 3:** Implement the dataclasses, `slug`, `parse_spec`, `parse_delta` in `scripts/specs.py` (line-based scan with an `in_fence` flag toggled on lines starting with ```` ``` ````; `## Purpose` and `## Requirements` are recognised in specs; in deltas any other `## ` heading is appended to `unknown_sections`).
- [ ] **Step 4:** Run the tests — Expected: PASS.
- [ ] **Step 5:** `git add scripts && git commit -m "feat(specs): parse capability specs and deltas"`

---

### Task 2: `check` command and CLI

**Files:** Modify `scripts/specs.py`, `scripts/tests/test_specs.py`

**Interfaces:**
- Consumes: Task 1 parsers.
- Produces:
  - `@dataclass Issue(level: str, path: str, message: str)` — `level` ∈ `{"error", "warning", "info"}`.
  - `check(root: Path) -> list[Issue]` — scans `docs/specs/capabilities/*/spec.md`, `docs/specs/changes/*/` (excluding `archive/` and any `_templates/`).
  - `main(argv: list[str] | None = None) -> int` — subcommands `check`, `pins <plan>`, `coverage <change>`, `archive <change>`; global `--root` (default `.`); prints `LEVEL path: message` per issue; returns 1 if any `error`, else 0.

Rules (`error` unless noted):
- Capability spec: has `## Purpose`; each requirement body contains `SHALL`; each requirement has ≥ 1 scenario; each scenario has a `**WHEN**` and a `**THEN**` bullet; no duplicate requirement names; no duplicate scenario slugs within the capability; scenario > 4 bullets → warning.
- Change folder: `design.md` exists, has `**Status:**`, `**Version:**`, and every required section (Global Constraints); > 250 lines → warning; `## Why` > 5 non-empty lines → warning; no delta files → warning.
- Delta `changes/<c>/specs/<cap>/spec.md`: no unknown sections; ADDED/MODIFIED requirements follow the requirement rules above; if `capabilities/<cap>/spec.md` exists — MODIFIED, REMOVED and RENAMED-old names must exist in it, ADDED names must not; if it doesn't exist — delta must have `## Purpose` and only ADDED requirements; REMOVED needs Reason and Migration.

- [ ] **Step 1: Write failing tests** using test helpers `write_tree(root: Path, files: dict[str, str]) -> Path` (writes files, returns root) and `errors(issues: list[Issue]) -> list[Issue]` (filters `level == "error"`), a `setUp` creating `self.tmp` via `tempfile.TemporaryDirectory`, and fixtures `VALID_CAPABILITY`, `VALID_DESIGN`, `ADD_CANCEL_DELTA` (all shared by later tasks):

```python
class CheckTests(unittest.TestCase):
    def test_valid_tree_has_no_errors(self):
        root = write_tree(self.tmp, {
            "docs/specs/capabilities/orders/spec.md": VALID_CAPABILITY,
            "docs/specs/changes/2026-01-02-cancel/design.md": VALID_DESIGN,
            "docs/specs/changes/2026-01-02-cancel/specs/orders/spec.md": ADD_CANCEL_DELTA})
        self.assertEqual(errors(specs.check(root)), [])

    def test_requirement_without_scenario_is_error(self): ...        # message contains "has no scenario"
    def test_scenario_missing_then_is_error(self): ...               # message contains "THEN"
    def test_requirement_without_shall_is_error(self): ...           # message contains "SHALL"
    def test_duplicate_scenario_slugs_are_errors(self): ...          # "Retry once" + "Retry once!" → "duplicate scenario"
    def test_modified_requirement_must_exist(self): ...              # "does not exist in capabilities/orders"
    def test_added_requirement_must_not_exist(self): ...             # "already exists"
    def test_new_capability_delta_needs_purpose_and_only_added(self): ...
    def test_removed_requires_reason_and_migration(self): ...
    def test_design_missing_required_section_is_error(self): ...     # drop "## Builder's discretion"
    def test_long_design_is_warning_not_error(self): ...             # 260-line design → warning only
    def test_templates_and_archive_are_skipped(self): ...            # invalid files under _templates/ and changes/archive/ → no issues

class CliTests(unittest.TestCase):
    def test_check_exit_codes(self):
        self.assertEqual(specs.main(["--root", str(valid_root), "check"]), 0)
        self.assertEqual(specs.main(["--root", str(invalid_root), "check"]), 1)
```

Each `...` test builds its tree with `write_tree`, calls `specs.check`, and asserts an `error` (or `warning`) whose `message` contains the quoted text.

- [ ] **Step 2:** Run tests — Expected: new tests FAIL.
- [ ] **Step 3:** Implement `Issue`, `check(root)` and `main(argv)` (argparse subparsers; `pins`, `coverage`, `archive` may raise `NotImplementedError` until their tasks).
- [ ] **Step 4:** Run tests — Expected: PASS.
- [ ] **Step 5:** `git commit -am "feat(specs): check command and CLI"`

---

### Task 3: `archive` command

**Files:** Modify `scripts/specs.py`, `scripts/tests/test_specs.py`

**Interfaces:**
- Consumes: parsers, `check`.
- Produces:
  - `class ArchiveConflict(Exception)`
  - `apply_delta(spec: Spec | None, delta: Delta, capability: str) -> Spec` — RENAMED (rewrite the heading line in `raw`), REMOVED, MODIFIED (replace `raw` in place), ADDED (append); new capability when `spec is None` uses header `# <capability> Specification` and the delta's purpose. Raises `ArchiveConflict` naming the requirement on any missing/duplicate target.
  - `render_spec(spec: Spec, last_changed_by: str) -> str` — header with the `- **Last changed by:** <value>` line replaced or inserted after the title, then `## Purpose`, purpose, `## Requirements`, requirement `raw` blocks separated by one blank line; ends with a single newline.
  - `archive(root: Path, change: str) -> list[Path]` — runs `check` first (abort on errors), computes **all** new capability texts in memory, then writes them and moves `docs/specs/changes/<change>` → `docs/specs/changes/archive/<change>`; returns written paths. `last_changed_by` value: `changes/archive/<change>`.

- [ ] **Step 1: Write failing tests:**

```python
class ArchiveTests(unittest.TestCase):
    def test_archive_applies_all_operations_in_order(self):
        # capability has "Place order", "Legacy export", "Old name"; delta renames, removes, modifies, adds
        specs.archive(root, "2026-01-02-change")
        cap = specs.parse_spec((root / CAP).read_text())
        self.assertEqual([r.name for r in cap.requirements], ["Place order", "New name", "Cancel order"])
        self.assertIn("idempotently", cap.requirements[0].body)
        self.assertIn("**Last changed by:** changes/archive/2026-01-02-change", (root / CAP).read_text())
        self.assertTrue((root / "docs/specs/changes/archive/2026-01-02-change/design.md").exists())
        self.assertFalse((root / "docs/specs/changes/2026-01-02-change").exists())

    def test_archive_creates_new_capability(self): ...           # delta with Purpose + ADDED only → new spec.md with Purpose
    def test_archive_is_atomic_when_any_delta_conflicts(self):
        # two deltas: orders (valid), billing (MODIFIED a missing requirement)
        before = snapshot(root)                                 # dict path → text
        rc = specs.main(["--root", str(root), "archive", "2026-01-02-change"])
        self.assertEqual(rc, 1)
        self.assertEqual(snapshot(root), before)
    def test_archive_refuses_when_check_has_errors(self): ...    # rc 1, nothing moved
    def test_render_preserves_untouched_requirement_text(self): ...  # odd spacing inside an untouched requirement survives byte-for-byte
```

- [ ] **Step 2:** Run tests — Expected: FAIL.
- [ ] **Step 3:** Implement `ArchiveConflict`, `apply_delta`, `render_spec`, `archive`, and wire `archive` in `main` (conflict → print `ERROR <capability>: <message>`, return 1).
- [ ] **Step 4:** Run tests — Expected: PASS.
- [ ] **Step 5:** `git commit -am "feat(specs): archive folds deltas into capability specs atomically"`

---

### Task 4: `pins` command

**Files:** Modify `scripts/specs.py`, `scripts/tests/test_specs.py`

**Interfaces:**
- Produces:
  - `@dataclass Pin(path: str, version: str, sha: str)`
  - `parse_pins(plan_text: str) -> tuple[str | None, list[Pin]]` — returns the change path from `**Change:**` and the rows of the `## Pinned inputs` table (backticks stripped; header and separator rows skipped).
  - `pins(root: Path, plan: Path) -> list[Issue]` — if the change path doesn't exist but `docs/specs/changes/archive/<name>` does → one `info` ("change archived; pins are historical"); else per pin: `git -C root cat-file -e <sha>^{commit}` fails → error "unknown commit"; path missing → error; `git -C root diff --quiet <sha> -- <path>` exit 1 → error "changed since <sha>". Not a git repo / git missing → single error "not a git repository", no traceback. No pins table → error.

- [ ] **Step 1: Write failing tests** with helper `git_repo(root) -> str` (init, configure user, commit all, return HEAD SHA):

```python
class PinsTests(unittest.TestCase):
    def test_unchanged_pins_pass(self): ...                # commit, write plan pinning HEAD → no errors
    def test_changed_file_is_error(self): ...              # edit pinned file after commit → "changed since"
    def test_uncommitted_change_is_error(self): ...        # working-tree edit counts
    def test_pins_unknown_sha_is_error(self): ...          # sha "deadbeef" → "unknown commit"
    def test_pins_outside_git_repo_is_error(self):
        rc = specs.main(["--root", str(plain_dir), "pins", "docs/plans/p.md"])
        self.assertEqual(rc, 1)                            # and captured stdout contains "not a git repository"
    def test_archived_change_skips_pins(self): ...         # change only under archive/ → info, rc 0
    def test_parse_pins_reads_change_and_table(self): ...
```

- [ ] **Step 2:** Run tests — Expected: FAIL.
- [ ] **Step 3:** Implement `Pin`, `parse_pins`, `pins` (subprocess with `capture_output=True`, `check=False`; catch `FileNotFoundError` for missing git) and wire into `main`.
- [ ] **Step 4:** Run tests — Expected: PASS.
- [ ] **Step 5:** `git commit -am "feat(specs): pins verifies plan inputs against their commits"`

---

### Task 5: `coverage` command

**Files:** Modify `scripts/specs.py`, `scripts/tests/test_specs.py`

**Interfaces:**
- Produces: `coverage(root: Path, change: str, src_dirs: list[str] = ["server", "app"]) -> list[Issue]` — collects every scenario of ADDED and MODIFIED requirements in `docs/specs/changes/<change>/specs/*/spec.md`; expected tag `spec:<capability>/<slug(scenario)>`; searches text files under existing `src_dirs`, skipping directories named `build`, `.build`, `DerivedData`, `Pods`, `node_modules`, `.git`; a match requires the tag followed by a character that is not `[a-z0-9-]` (or end of line). Each missing tag → error naming capability, requirement, scenario, and the tag. CLI: `coverage <change> [--src DIR ...]`.

- [ ] **Step 1: Write failing tests:**

```python
class CoverageTests(unittest.TestCase):
    def test_all_scenarios_tagged_passes(self): ...      # Java @Tag("spec:orders/cancel-pending") + Swift .tags/display name
    def test_missing_scenario_tag_is_error(self): ...    # message contains "spec:orders/cancel-pending"
    def test_tag_must_match_whole_slug(self):
        # only "spec:orders/retry-once" present; scenario "Retry" expects "spec:orders/retry"
        self.assertIn("spec:orders/retry", " ".join(i.message for i in errors(result)))
    def test_removed_requirements_need_no_tests(self): ...
    def test_build_directories_are_ignored(self): ...    # tag only under app/build/ → still error
```

- [ ] **Step 2:** Run tests — Expected: FAIL.
- [ ] **Step 3:** Implement `coverage` and wire into `main`.
- [ ] **Step 4:** Run the full suite — Expected: all PASS.
- [ ] **Step 5:** `git commit -am "feat(specs): coverage maps scenarios to tagged tests"`

---

### Task 6: Spec authoring templates, index and review checklist

**Files:** Create `docs/specs/README.md`, `docs/specs/roadmap.md`, `docs/specs/_templates/design.md`, `docs/specs/_templates/delta-spec.md`, `docs/specs/_templates/capability-spec.md`, `docs/specs/capabilities/.gitkeep`, `docs/specs/changes/archive/.gitkeep`

Content requirements (copy section names and budgets verbatim from the spec's "The format" section):
- `_templates/design.md` — the 15 sections in order with one-line guidance and budget per section; header fields Status, Version (start `1.0` on approval), Date, Branch, Roadmap slice, Builds on, Capabilities touched (new/modified/removed), Contracts touched; Locked decisions table `Decision | Choice | Alternatives considered | Why`; note "delete sections that don't apply".
- `_templates/delta-spec.md` — the four delta sections with one example each, the REMOVED/RENAMED forms, and the new-capability form (`## Purpose` + ADDED only).
- `_templates/capability-spec.md` — header (title, Last changed by, Contracts), Purpose, Requirements example with a success and a failure scenario; budgets.
- `README.md` — how the pieces fit (capabilities = current truth, changes = proposed, archive = history); naming (`YYYY-MM-DD-<change>`, kebab-case capability names); the lifecycle (brainstorming writes design + deltas + contracts → approval → plan → build → `specs.py coverage` → `specs.py archive` → PR); `specs.py` command table; **Spec review checklist** with the three layers (spec → plan, plan → code, spec → code) worded as checkable items; indexes for capabilities, active changes, archive (empty tables with `<!-- TEMPLATE -->`); resume instructions moved from `docs/superpowers/README.md`.
- `roadmap.md` — walking skeleton + slices table `Slice | Goal | Change folder | Status`, status keys.

- [ ] **Step 1:** Write the seven files.
- [ ] **Step 2:** Run `python3 scripts/specs.py check` — Expected: exit 0, no errors (templates skipped, no capabilities yet).
- [ ] **Step 3:** Copy the three templates into a temp tree as a filled example (replace placeholders with the Order example) and run `check` on it — Expected: exit 0. Delete the temp tree. (Proves the templates produce valid output.)
- [ ] **Step 4:** `git add docs/specs && git commit -m "docs(specs): authoring templates, index and review checklist"`

---

### Task 7: Plan conventions; remove `docs/superpowers`

**Files:** Create `docs/plans/README.md`, `docs/plans/_templates/plan-header.md`; Delete `docs/superpowers/`

- `_templates/plan-header.md` — the Superpowers header (sub-skill line, Goal, Architecture, Tech Stack, Spec, Global Constraints, Review Focus) followed by ``**Change:** `docs/specs/changes/<change>/` ``, `## Pinned inputs` table (`Input | Version | Commit`, rows for design, each delta, each touched capability spec, each contract), `## Scenario coverage` table (`Capability / Scenario | Task | Test | Tag`), `## Living-plan log` (Date | Type: deviation / API fact / deferred | Note).
- `README.md` — plans keep full Superpowers detail; how to fill pins (`git rev-parse HEAD` after the spec is approved and committed); run `specs.py pins <plan>` at the start of each task; status keys; plan index table.

- [ ] **Step 1:** Write both files; `git rm -r docs/superpowers`.
- [ ] **Step 2:** `grep -rn "docs/superpowers" --include="*.md" .` — Expected: only matches in files later tasks modify (`CLAUDE.md`, guides, `README.md`); note them.
- [ ] **Step 3:** `git add -A docs && git commit -m "docs(plans): plan header with pins, coverage and living log; drop docs/superpowers"`

---

### Task 8: Contracts at the spec stage

**Files:** Modify `docs/contracts/_TEMPLATE.md`, `docs/contracts/README.md`

- [ ] **Step 1:** In `_TEMPLATE.md` header add `- **Version:** 1.0` and `- **Specified by:** docs/specs/capabilities/<capability>/spec.md`; Changelog rows record Version.
- [ ] **Step 2:** In `README.md` replace "written as the slice's first task" with: contract files are written during brainstorming alongside the change's deltas and approved with the design; plans pin them and add fixtures + code; bump Version on every change.
- [ ] **Step 3:** `grep -n "first task" docs/contracts/*.md` — Expected: no matches.
- [ ] **Step 4:** `git commit -am "docs(contracts): version field and spec-stage authoring"`

---

### Task 9: Root `CLAUDE.md` workflow

**Files:** Modify `CLAUDE.md`

- [ ] **Step 1:** §2 layout: replace the `docs/superpowers/` line with `docs/specs/` (capabilities/, changes/, roadmap) and `docs/plans/`; add `scripts/specs.py`.
- [ ] **Step 2:** §3: state that this repo overrides Superpowers' default locations — brainstorming writes `docs/specs/changes/YYYY-MM-DD-<change>/` (`design.md` from `docs/specs/_templates/design.md`, a delta per capability, and contract files), writing-plans writes `docs/plans/YYYY-MM-DD-<change>.md` from `docs/plans/_templates/plan-header.md`; update the flow diagram paths; review row says `/code-review` applies the spec review checklist in `docs/specs/README.md` with the design, deltas and plan as inputs.
- [ ] **Step 3:** §3.2: replace "Specs are the decision log … `docs/adr/`" bullet text to reference change designs; replace "Contracts first … slice's first task" with "Contracts at the spec stage — approved with the design"; add "Behaviour is written only as requirements + scenarios in deltas; the design links, never repeats"; point naming/resume to `docs/specs/README.md`.
- [ ] **Step 4:** §4 Definition of Done: add items `python3 scripts/specs.py check` and `coverage <change>` pass; `specs.py archive <change>` run in this PR; spec review checklist applied.
- [ ] **Step 5:** §5 gates: add "Spec gates in CI: `specs.py check`, `pins` for active plans, `coverage` for active changes".
- [ ] **Step 6:** §8: add "Contract files for a change are drafted with its spec and approved with it."
- [ ] **Step 7:** `grep -n "superpowers/" CLAUDE.md` — Expected: only the plugin id `superpowers@claude-plugins-official` and skill names.
- [ ] **Step 8:** `git commit -am "docs: root workflow uses docs/specs, docs/plans and spec gates"`

---

### Task 10: Component files and guides

**Files:** Modify `server/CLAUDE.md`, `app/CLAUDE.md`, `server/docs/ARCHITECTURE_GUIDE.md`, `app/docs/ARCHITECTURE_GUIDE.md`

- [ ] **Step 1:** Both component `CLAUDE.md` Process lines start with "approved change spec (design + deltas + contracts) → plan with pins + coverage →" and end with "→ `specs.py coverage` → archive".
- [ ] **Step 2:** Server guide §18.10 add: every test proving a scenario carries `@Tag("spec:<capability>/<scenario-slug>")`, with a one-line example; Karate features carry the same as a Gherkin tag `@spec:<capability>/<scenario-slug>`.
- [ ] **Step 3:** App guide §18.6 add: Swift Testing tests carry the tag in the display name or a `// spec:<capability>/<scenario-slug>` line directly above `@Test`, with a one-line example.
- [ ] **Step 4:** App guide §13.2: design-system source of truth becomes `docs/specs/capabilities/design-tokens/spec.md` (and its change design).
- [ ] **Step 5:** Both guides §23 step 1 → "Approved change spec with deltas and contracts; plan pins them (root §3)"; final step adds `specs.py coverage` and archive. Server §22 step 6 and app §22 step 7 reference contracts from the spec stage.
- [ ] **Step 6:** `grep -rn "docs/superpowers\|first task" server app` — Expected: no matches.
- [ ] **Step 7:** `git commit -am "docs: guides tag tests with spec scenarios and follow the spec stage"`

---

### Task 11: Templates README and final verification

**Files:** Modify `README.md`

- [ ] **Step 1:** Update the tree (`docs/specs/`, `docs/plans/`, `scripts/specs.py`, no `docs/superpowers/`); copy instruction becomes `rsync -a --exclude .git ~/Workspace/Templates/ <new-repo>/`; add a "Spec tooling" section with the four commands and a GitHub Actions example step:

```yaml
- run: python3 scripts/specs.py check
- run: for p in docs/plans/*.md; do [ "$(basename "$p")" = README.md ] || python3 scripts/specs.py pins "$p"; done
```

- [ ] **Step 2:** Run `python3 -m unittest discover -s scripts/tests -v` — Expected: all PASS.
- [ ] **Step 3:** Run `python3 scripts/specs.py check` — Expected: exit 0.
- [ ] **Step 4:** `grep -rn "docs/superpowers" . --include="*.md"` — Expected: no matches.
- [ ] **Step 5:** `git commit -am "docs: README covers spec tooling and copying without .git"`
