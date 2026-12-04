# Slice 1 hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make every Keel gate fail when it should, make the three workflow lanes hold on top of Superpowers with
user-only overrides, bring the skills to the Superpowers standard, and leave a verified tree ready for a public release.

**Architecture:** Deterministic checks live in Python (`keel_specs.py`, new `keel_gate.py`) and are called from three
places: the CLI, Claude Code hooks, and the generated GitHub Actions workflow, so local and CI enforcement are the same
code. Skills describe the lanes using step ids from `keel_gate.LANES`; a test keeps skills, docs and the gate in step.

**Tech Stack:** Python 3.9+ stdlib, git, bash 3.2+, GitHub Actions YAML, Claude Code plugins (skills, agents, hooks,
`claude plugin eval`), Spring Boot 4.0.6 / Java 25 / Gradle 9.5.1 / ArchUnit 1.4.1 for the server skeleton.

**Spec:** `docs/design/2026-11-24-slice-1-hardening-design.md` (approved 2026-11-24). Findings `R#` and `B-…` are
defined in its Appendix A.

## Global Constraints

- Python stdlib only; every test passes on `python3 -m unittest discover -s tests` and on `/usr/bin/python3` (3.9).
- Shell that projects run (`dev.sh`, CI steps) must work on bash 3.2 (macOS) and bash 5 (ubuntu-latest).
- No vendor model names in shipped files (`test_shipped_text_names_no_vendor_model` stays green).
- Lane ids: `slice`, `quick`, `no-behaviour-change`. Step ids are exactly those in the design's lanes table.
- Gates recompute facts from git; only the lane and reviewer verdicts (with reviewed SHA) are recorded; only the user
  records overrides (`! keel override <step> "<reason>"`).
- Local backstop scope: pushes to / merges into the default branch, `gh pr create`, `gh pr merge`. Nothing else.
- Bot authors allowed without evidence (diff must touch no capability spec or contract): `dependabot[bot]`,
  `renovate[bot]`, configurable as `gate_bots` in `.keel/project.json`.
- Commits after the reviewed SHA may touch only `docs/specs/**`, `.keel/memory/**`, `.keel/evidence/**`,
  `docs/plans/**` (living-plan log).
- Superpowers dependency range: `>=7.0.0 <8.0.0`.
- Every skill and agent description starts with "Use when".
- Commits on `feature/slice-0-1` end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Never create the GitHub repo, push, tag or move `stable` without the user's explicit approval in this session.

## Review Focus

1. A repository whose default branch is `master` or a custom name: gate, CI and the push backstop must resolve it, not
   assume `main` (tests in Tasks 4, 10, 11).
2. A branch name with `/` (e.g. `feature/x`, `quick/y`): evidence, override and memory files use one slug function and
   round-trip (Task 8 `branch_slug` tests).
3. Hooks receiving payloads with relative paths, missing `cwd`, or a target outside any Keel project: they stay silent
   and never crash the session (Tasks 9, 11).
4. A project created by Slice 0+1 (old `current.md`, no `.keel/blocks.json`, old workflow): `keel upgrade` and session
   start keep working and migrate it (Tasks 6, 8).
5. Specs and source containing non-ASCII or non-UTF-8 bytes: tools report a clear error, never a traceback, and gates
   fail rather than pass (Tasks 3, 7).

---

## Workstream A — gates are true

### Task 1: ArchUnit boundary rule really runs (R1, Dockerfile minor)

**Files:**
- Modify: `plugins/keel-spring-boot/assets/component/skeleton/build.gradle`
- Modify: `plugins/keel-spring-boot/assets/component/skeleton/src/test/java/{{base_pkg_path}}/architecture/ArchitectureBoundaryTest.java`
- Modify: `plugins/keel-spring-boot/assets/component/skeleton/Dockerfile`
- Create: `tests/test_skeleton_e2e.py`
- Modify: `.github/workflows/ci.yml`

**Interfaces:** Produces `tests/test_skeleton_e2e.py`, skipped unless `KEEL_E2E=1` and `java -version` reports 25.

- [ ] **Step 1: Write the failing e2e test** — `SkeletonE2ETest.test_domain_violation_fails_check`: scaffold into a
  temp dir with `keel new-project --name orders` + `keel add-component server …`, add
  `server/src/main/java/com/example/orders/domain/Bad.java` containing a `@org.springframework.stereotype.Component`
  class, run `./gradlew check --console=plain`; assert exit code != 0 and output contains `domainIsIsolated`.
  `test_clean_skeleton_passes`: same without the planted file; assert exit 0.
- [ ] **Step 2: Run** `KEEL_E2E=1 python3 -m unittest tests.test_skeleton_e2e -v` — Expected: the violation test FAILS
  (check exits 0).
- [ ] **Step 3: Fix** — `archunit-junit5` `1.4.1`; remove `allowEmptyShould(true)` from the domain rule; add a test
  `importsProductionClasses` asserting the imported `JavaClasses` contain `{{AppName}}Application`. In
  `build.gradle` set `tasks.named('jar') { enabled = false }` so `build/libs` holds one jar.
- [ ] **Step 4: Run** the e2e test — Expected: both PASS.
- [ ] **Step 5: CI** — add a job `skeleton` to `.github/workflows/ci.yml` (temurin 25, `KEEL_E2E=1`, runs
  `python3 -m unittest tests.test_skeleton_e2e -v`).
- [ ] **Step 6: Commit** `fix(spring-boot): ArchUnit 1.4.1 so the domain boundary is enforced on Java 25`

### Task 2: Name validation before anything is written (R10, R11)

**Files:**
- Modify: `plugins/keel-core/lib/keel_scaffold.py` (`main`, `new_project`, `add_component`)
- Create: `plugins/keel-spring-boot/assets/component/stack.json` → `{"component": "server", "source_dir": "server"}`
- Modify: `tests/fixtures/assets/component/` (add matching `stack.json`)
- Test: `tests/test_scaffold.py`

**Interfaces:** Produces `validate_app_name(name: str) -> None`, `validate_base_pkg(pkg: str) -> None`,
`stack_component(assets: Path) -> str` (all raise `ScaffoldError`).

- [ ] **Step 1: Write failing tests** — `test_rejects_bad_app_names` (`3d-print`, `a/b`, `Orders`, `""` → `ScaffoldError`;
  `orders`, `order-mgmt` OK; regex `^[a-z][a-z0-9]*(-[a-z0-9]+)*$`); `test_rejects_bad_base_packages`
  (`com.acme.class`, `com.3d`, `com..x`, `Com.Acme` rejected; each segment `^[a-z_][a-z0-9_]*$` and not a Java
  reserved word or literal); `test_add_component_rejects_other_names` (`api`, `../escaped` rejected with a message
  naming `server`; nothing written outside the root); `test_validation_happens_before_writing` (temp dir stays empty).
- [ ] **Step 2: Run** `python3 -m unittest tests.test_scaffold -v` — Expected: the four tests FAIL.
- [ ] **Step 3: Implement** the three functions and call them first in `new_project` / `add_component`.
- [ ] **Step 4: Run** — Expected: PASS; full suite green.
- [ ] **Step 5: Commit** `fix(core): validate project, package and component names before scaffolding`

### Task 3: Coverage counts only real, executed tests (R9, B-I8, spec minors)

**Files:**
- Modify: `plugins/keel-core/lib/keel_specs.py` (`_tags_in` → `tag_locations`, `coverage`, `_changed_scenarios`,
  `pins`, `_check_capability`, CLI)
- Test: `tests/test_specs.py`

**Interfaces:**
- Produces `tag_locations(root: Path, src_dirs: List[str]) -> Dict[str, List[TestRef]]` with
  `TestRef(path: Path, cls: str, method: Optional[str], disabled: bool)`;
  `coverage(root, change, src_dirs=None, since=None, junit: Optional[Path]=None) -> List[Issue]` (signature extended).
- CLI: `keel-specs coverage [<change>|--since REF] [--junit DIR]`.

Rules: a file counts only inside a test source set (a path containing `/src/test/` or a directory whose name ends in
`Tests`). A tag counts only on a non-comment line, as `@Tag("spec:<cap>/<slug>")` (Java/Kotlin) or
`.tags(.spec("<cap>/<slug>"))` / `@Test("spec:<cap>/<slug> …")` (Swift). A test whose annotations include
`@Disabled` (or Swift `.disabled`) counts as disabled and does not cover. With `--junit DIR`, a scenario is covered
only if some `TestRef` has a `<testcase>` in `DIR/**/*.xml` with matching `classname` (package + class) and `name`
starting with the method name, and no `<failure>`, `<error>` or `<skipped>` child.

- [ ] **Step 1: Write failing tests** — one per false positive: `test_comment_in_main_does_not_cover`,
  `test_commented_tag_does_not_cover`, `test_disabled_test_does_not_cover`, `test_notes_file_does_not_cover`;
  `test_real_tag_in_test_source_covers`; `test_junit_requires_passing_run` (passing XML covers; `<skipped/>` and
  `<failure>` don't); `test_requirement_text_change_counts_for_since` (`SHALL` → `SHALL NOT`, scenarios unchanged →
  error); `test_check_rejects_uncoverable_names` (capability folder `Order_Mgmt`, scenario `###### Scenario: ¿¡`
  with empty slug → errors); `test_pin_absent_at_sha_fails`, `test_symbolic_pin_rejected` (`HEAD`, `main` → error
  "pin a commit SHA"), `test_pin_version_mismatch_fails` (pinned `Version` ≠ `**Version:**` line in the file at HEAD);
  `test_non_utf8_spec_reports_error` (CLI exit 1, no `Traceback`).
- [ ] **Step 2: Run** `python3 -m unittest tests.test_specs -v` — Expected: the new tests FAIL.
- [ ] **Step 3: Implement** per the rules above; `_changed_scenarios` treats every scenario of a requirement whose
  `body` changed as changed; read spec files as bytes and decode UTF-8 strictly, reporting
  `"not valid UTF-8"` as an error issue.
- [ ] **Step 4: Run** — Expected: PASS; full suite green.
- [ ] **Step 5: Commit** `fix(core): coverage counts only real tests; stricter pins and spec names`

### Task 4: `keel-specs ci` replaces the workflow's shell (R2, R3, R4, R12)

**Files:**
- Modify: `plugins/keel-core/lib/keel_specs.py` (new `ci` function + subcommand)
- Modify: `plugins/keel-core/assets/project/.github/workflows/keel.yml`, `tests/fixtures/assets/project/.github/workflows/keel.yml`
- Modify: `plugins/keel-core/skills/quick-change/SKILL.md`, `docs/guides/getting-started.md` (`git init -b main`)
- Create: `tests/test_ci.py`

**Interfaces:**
- Produces `ci(root: Path, base: Optional[str], head: str) -> List[Issue]` and
  `keel-specs ci --base <sha|none> --head <sha>`. `base=None` means first push: run `check`, pins for every plan of an
  active change, coverage for every active change; skip `--since`.
- Otherwise: `check`; pins for every plan whose `**Change:**` is active; coverage for every active change and every
  folder added under `docs/specs/changes/archive/<name>/` in `base..head` (only paths with a folder component; never
  `.gitkeep`); `coverage --since base`.
- Workflow resolves refs only:
  - `pull_request` → `base = github.event.pull_request.base.sha`
  - `push` to `github.event.repository.default_branch` → `base = github.event.before`, `none` if all zeros
  - other pushes → `base = $(git merge-base HEAD origin/<default_branch>)`
  - then `keel-specs ci --base "$base" --head "$GITHUB_SHA"` and (Task 11) `keel gate --ci …`.

- [ ] **Step 1: Write failing tests** in `tests/test_ci.py`, each building a fixture git repo with
  `git init -b <branch>`: `test_archived_change_without_test_fails` (R2), `test_gitkeep_is_not_a_change` (R3),
  `test_master_default_branch` (R4), `test_push_to_default_checks_pushed_range` (R4),
  `test_first_push_none_base` (R4), `test_clean_pr_passes`; plus `test_workflow_calls_keel_specs_ci` asserting the
  YAML parses as text containing `keel-specs ci --base`, `default_branch`, `github.event.before` and no `grep -vx`.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_ci -v` — Expected: FAIL (`ci` not defined).
- [ ] **Step 3: Implement** `ci` and the subcommand; rewrite `keel.yml`'s specs job to resolve refs and call it.
- [ ] **Step 4: Run** — Expected: PASS; full suite green.
- [ ] **Step 5: Commit** `fix(core): CI spec gates in tested Python; default branch and push ranges resolved`

### Task 5: `dev.sh` works and fails honestly (R5)

**Files:** Modify `plugins/keel-core/assets/project/dev.sh` (+ fixture); Test `tests/test_dev_sh.py` (new).

- [ ] **Step 1: Write failing tests** — run the rendered `dev.sh` with `/bin/bash` (and `bash` on PATH):
  `test_up_with_no_components` (exit 0, no "unbound variable"); `test_compose_failure_fails` (a component with a
  `docker-compose.yml` and a fake `docker` on PATH that exits 1 → `dev.sh up` exits non-zero);
  `test_missing_compose_file_is_skipped` (exit 0).
- [ ] **Step 2: Run** — Expected: FAIL on macOS bash 3.2 and on the compose-failure case.
- [ ] **Step 3: Fix** — iterate with `${COMPONENTS[@]+"${COMPONENTS[@]}"}`; `compose` returns 0 only when the file is
  absent, otherwise the `docker compose` exit code.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `fix(core): dev.sh on bash 3.2 and real compose failures`

### Task 6: Upgrade delivers CI, `dev.sh`, settings and new blocks (R6)

**Files:**
- Modify: `plugins/keel-core/lib/keel_scaffold.py` (`upgrade`, `new_project`, `add_component`)
- Modify: `plugins/keel-core/lib/keel_state.py` (component staleness)
- Modify: `keel.yml` (wrap the whole `specs` job in `# keel:begin specs-job` / `# keel:end specs-job`), `dev.sh`
  (wrap everything after `COMPONENTS=(…)` in `# keel:begin dev-logic` / `# keel:end dev-logic`), fixtures
- Modify: `plugins/keel-core/skills/upgrade/SKILL.md`
- Test: `tests/test_scaffold.py`, `tests/test_hooks.py`

**Interfaces:**
- `.keel/blocks.json`: `{"delivered": {"<relative path>": ["<block id>", …]}}`, written by `new_project`,
  `add_component` and `upgrade`.
- `upgrade(root, sources) -> List[str]` report lines: `updated <file>: <ids>`, `added block <id> to <file>` (template
  block never delivered before → inserted after the preceding template block, else at end of file),
  `removed by project: <id> in <file>` (delivered before, now absent → left alone), `settings: merged`.
- `upgrade` also runs `merge_settings` on `.claude/settings.json` with the template's Keel part.
- `keel_state.project_state` adds component files from `component_sources` (for each component in
  `.keel/project.json` `components`, recorded by `add_component`) to the staleness check; stale stack blocks show as
  `- Pending upgrade: run /keel-core:upgrade` like project blocks.

- [ ] **Step 1: Write failing tests** — `test_upgrade_changes_ci_and_dev_sh` (edit template job body and dev logic,
  upgrade, project files change), `test_upgrade_adds_new_block`, `test_upgrade_reports_removed_block_without_adding`,
  `test_upgrade_merges_settings`, `test_state_flags_stale_component_block`,
  `test_upgrade_old_project_without_blocks_json` (no `blocks.json`: treat every block present as delivered, add the
  rest).
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement**; update the upgrade skill's wording for the three report kinds.
- [ ] **Step 4: Run** — Expected: PASS; suite green.
- [ ] **Step 5: Commit** `fix(core): keel upgrade delivers workflow, dev.sh, settings and new blocks`

### Task 7: Robustness minors (R and B minors)

**Files:** `keel_scaffold.py`, `keel_memory.py`, `keel_preferences.py`, `hooks/stop_check.py`,
`hooks/edit_counter.py`, `plugins/keel-spring-boot/hooks/digest.py`, `assets/project/.gitignore`; tests in the
matching test files.

- [ ] **Step 1: Write failing tests**, one each:
  - `test_corrupt_settings_reports_file` — `ScaffoldError` naming `.claude/settings.json`; CLI prints `ERROR`, no
    traceback.
  - `test_checkpoint_rejects_multiline_values` — newline in a field: the value is joined into one line, so no forged
    `- **Phase:**` line.
  - `test_reminder_once_until_checkpoint` — after one reminder, 30 more edits give no second reminder until
    `current` is rewritten.
  - `test_stop_gate_fails_on_non_utf8_spec`.
  - `test_digest_silent_outside_keel_project`.
  - `test_gitignore_has_worktrees`.
  - `test_newer_committed_isolation_wins` — the file stores `"updated": "<ISO time>"`, git config stores
    `keel.isolationUpdated`, and the newer value wins.
- [ ] **Step 2: Run** — Expected: each FAILS.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS; suite green on both interpreters.
- [ ] **Step 5: Commit** `fix: robustness minors from the slice 0+1 reviews`

---

## Workstream B — the workflow holds

### Task 8: Per-branch session memory (R7, B-I10)

**Files:** Modify `plugins/keel-core/lib/keel_memory.py`, `keel_state.py`, `assets/project/.gitattributes`,
`assets/project/.keel/memory/` (replace `current.md` with `current/.gitkeep`), `skills/checkpoint/SKILL.md`; Test
`tests/test_hooks.py`.

**Interfaces:**
- Produces in `keel_scaffold`: `branch_slug(branch: str) -> str` (`/` → `--`, other unsafe chars → `-`; reversible
  for `[A-Za-z0-9._/-]`) and `current_branch(root: Path) -> Optional[str]`; Tasks 9–11 use both.
- `write_checkpoint` writes `.keel/memory/current/<branch-slug>.md` (detached HEAD → `detached.md`).
- `read_memory(root)` returns this branch's snapshot + recent log, then a section `Other active work:` listing
  one line per other snapshot found in (a) other worktrees' filesystems (`git worktree list --porcelain`) and (b) other
  local branches (`git show <branch>:.keel/memory/current/<slug>.md`), each as `<branch>: <Phase> · <Next step>`.
- Any snapshot text containing a line starting `<<<<<<<`, `=======` or `>>>>>>>` is replaced by
  `(snapshot has unresolved merge conflicts: <path>)`.
- Legacy `.keel/memory/current.md` is read as this branch's snapshot when no per-branch file exists.
- `definition-of-done` deletes the branch's snapshot (Task 13 text).

- [ ] **Step 1: Write failing tests** — `test_branch_slug_round_trip`; `test_two_branch_checkpoints_merge_cleanly`;
  `test_worktree_checkpoint_visible_from_main_checkout`; `test_conflicted_snapshot_never_restored`;
  `test_legacy_current_md_still_restored`.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `fix(core): per-branch session snapshots visible across worktrees`

### Task 9: Capability guard across files, worktrees and branches (R8, B-I7)

**Files:** Modify `plugins/keel-core/hooks/capability_guard.py`, `plugins/keel-core/lib/keel_specs.py` (new
`active_deltas_elsewhere`); Test `tests/test_hooks.py`.

**Interfaces:** `active_deltas_elsewhere(root: Path, capability: str) -> List[str]` returns `"<branch>:<change>"` for
unarchived change folders (excluding `archive` and `_templates`) with `specs/<capability>/spec.md` on any local
branch other than the current one (`git for-each-ref refs/heads` + `git ls-tree -r --name-only`) or in another
worktree's filesystem.

- [ ] **Step 1: Write failing tests** — `test_guard_resolves_project_from_target` (cwd = main checkout, target in
  sibling worktree with an active delta → deny); `test_guard_denies_when_other_branch_has_delta` (cwd on `main`,
  delta only on branch `feature/x` → deny, reason names `feature/x`); `test_guard_ignores_templates`;
  `test_guard_silent_outside_keel`.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** — root = `find_root(target.parent)`; check current-tree deltas, then
  `active_deltas_elsewhere`.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `fix(core): capability guard sees other worktrees and branches`

### Task 10: Lanes, evidence, overrides and `keel gate`

**Files:** Create `plugins/keel-core/lib/keel_gate.py`; modify `plugins/keel-core/bin/keel` (import it); Test
`tests/test_gate.py` (new).

**Interfaces (produces):**
- `LANES: Dict[str, List[str]]`, copied exactly from the design's lanes table:
  - `slice`: `brainstorm`, `spec`, `plan`, `build`, `review`, `fix`, `dod`, `archive`, `finish`
  - `quick`: `lane`, `spec`, `test-first`, `build`, `gate`, `commit`, `review`, `fix`, `dod`, `finish`
  - `no-behaviour-change`: `lane`, `test-first`, `build`, `gate`, `commit`, `review`, `fix`, `finish`
- `GATED: Dict[str, List[str]]` — the steps `keel gate` checks per lane:
  - `slice`: `spec`, `plan`, `coverage`, `review`, `archive`, `post-review`
  - `quick`: `spec`, `coverage`, `review`, `post-review`
  - `no-behaviour-change`: `no-spec-change`, `review`, `post-review`
- `REVIEWERS: Dict[str, List[str]]`:
  - `slice` and `quick`: `code`, `spec`, `stack`
  - `no-behaviour-change`: `code`, `stack`
- `default_branch(root: Path) -> str`, in order: `origin/HEAD` symbolic ref, then `.keel/project.json`
  `default_branch`, then `main` if it exists, else `master`.
- `set_lane(root, branch, lane) -> Path`; `record_review(root, branch, reviewer, verdict, sha) -> Path`
  (`verdict ∈ {approve, changes}`; `sha` must resolve to a commit) — all in `.keel/evidence/<branch-slug>.json`
  `{"lane": …, "reviews": {reviewer: {"verdict": …, "sha": …}}}`.
- `record_override(root, branch, step, reason, now) -> Path` appends `- <ISO time> · <step> · <reason>` to
  `.keel/overrides/<branch-slug>.md` and the daily log; `step` must be in the branch's lane `GATED` list; empty reason
  rejected.
- `gate(root, base: str, head: str, branch: str, author: Optional[str] = None) -> List[Issue]`, checking each `GATED`
  step unless overridden:
  - `spec`: for `slice`, `base..head` added a change folder; for `quick`, `keel-specs check` passes.
  - `plan`: a plan whose `**Change:**` names that change exists, and its pins pass.
  - `coverage`: `coverage` of the change (`slice`) or `coverage --since base` (`quick`).
  - `review`: each required reviewer has `approve`, and its SHA is an ancestor of `head`.
  - `archive`: no change folder added in `base..head` is still active at `head`.
  - `post-review`: files changed between the earliest reviewed SHA and `head` match only the allowed paths.
  - `no-spec-change`: `base..head` touches no `docs/specs/capabilities/**` or `docs/contracts/**`.
  - No evidence file: a `gate_bots` author passes if `no-spec-change` holds; anyone else fails with
    `no Keel evidence for <branch>; start the change with a lane skill`.
- CLI:
  - `keel lane set <lane>`
  - `keel review record --reviewer R --verdict V --sha S`
  - `keel override <step> "<reason>"`
  - `keel gate [--base B] [--head H] [--branch N] [--author A] [--ci]`
  - Defaults: `base = merge-base(HEAD, default_branch)`, `head = HEAD`, `branch = current`. `--ci` reads the branch
    from `GITHUB_HEAD_REF` or `GITHUB_REF_NAME` and the author from `GITHUB_ACTOR`.

- [ ] **Step 1: Write failing tests** — for each lane, a fixture repo that satisfies every gated step passes, and a
  copy missing each single step fails naming that step id (table-driven over `GATED`); `test_override_lets_one_step_pass`
  (overriding `archive` passes `archive` only); `test_review_sha_must_be_ancestor`; `test_post_review_code_commit_fails`;
  `test_post_review_archive_commit_passes`; `test_bot_without_evidence`; `test_human_without_evidence_fails`;
  `test_default_branch_master`; `test_override_requires_reason_and_known_step`.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_gate -v` — Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `keel_gate.py` reusing `keel_specs.check/pins/coverage` and `keel_scaffold.branch_slug`.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(core): lanes, evidence, user overrides and keel gate`

### Task 11: Backstops — workflow guard hook and CI gate

**Files:** Create `plugins/keel-core/hooks/workflow_guard.py`; modify `hooks/hooks.json` (PreToolUse matcher
`Bash` → `workflow_guard.py`; `Edit|Write` also → `workflow_guard.py`), `keel.yml` (gate step), fixtures; Test
`tests/test_hooks.py`, `tests/test_ci.py`.

**Interfaces:** `workflow_guard.py` decisions, via `permissionDecision: deny` with a reason naming the failing step ids
and how the user overrides (`! keel override <step> "<reason>"`):
- a Bash command whose words include `keel override` → deny ("only the user records overrides");
- Edit/Write to `.keel/overrides/**` or `.keel/evidence/**` → deny ("use keel review record / the user's keel override");
- `git push` whose destination is the default branch (explicit refspec `…:<default>` or `<default>`, or no refspec
  while on the default branch), `git merge` while on the default branch, `gh pr create`, `gh pr merge` → run
  `keel_gate.gate`; deny on any error issue;
- everything else, and any exception → allow silently (CI is the second line).
CI: after `keel-specs ci`, `keel gate --ci --base "$base" --head "$GITHUB_SHA"`.

- [ ] **Step 1: Write failing tests** — `test_claude_cannot_run_keel_override`; `test_claude_cannot_edit_evidence`;
  `test_pr_create_blocked_without_review`; `test_pr_create_allowed_when_gate_passes`;
  `test_feature_branch_push_allowed`; `test_merge_main_into_feature_allowed`; `test_push_to_master_default_blocked`;
  `test_guard_silent_outside_keel`; `test_workflow_runs_keel_gate`.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** — parse with `shlex.split`, split compound commands on `&&`, `;`, `||`, `|`.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(core): merge, push and PR backstop plus CI gate`

### Task 12: Root instructions override Superpowers' exits; Superpowers pinned (B-C1, B-I1, B-I11)

**Files:** Modify `plugins/keel-core/assets/routing.md`, `assets/project/CLAUDE.md` (workflow block),
`plugins/keel-core/.claude-plugin/plugin.json`; Create `tests/test_superpowers_compat.py`; Test `tests/test_layout.py`.

**Interfaces:** The workflow block states, as numbered rules:
1. Steps run in lane order by default. Claude never skips, reorders or shortcuts one, including when a Superpowers
   skill points elsewhere. Leaving the path requires the user to ask, say what instead, and record the override.
2. Superpowers exits and their replacements:
   - brainstorming's "write the design to `docs/superpowers/specs`" and "invoke writing-plans and no other skill"
     → `/keel-core:change-spec` first, then writing-plans;
   - subagent-driven-development / executing-plans "use finishing-a-development-branch" →
     `/keel-core:definition-of-done` first;
   - the SDD implementer template's `general-purpose` agent type → the stack implementer named in the task.
3. The lane is proposed and confirmed at the start; moving up is automatic, moving down is an override.

`plugin.json` dependencies: `{"name": "superpowers@claude-plugins-official", "version": ">=7.0.0 <8.0.0"}` if the
validator accepts that form; otherwise keep the string and record the range in the README and the compatibility test
(ledger ruling).

`test_superpowers_compat.py`: finds the newest installed Superpowers under `~/.claude/plugins/cache/*/superpowers/*/`
(skip if none) and asserts the exact phrases Keel overrides still exist: `invoke superpowers:writing-plans and no
other skill`, `docs/superpowers/specs/`, `Use superpowers:finishing-a-development-branch`,
`Subagent (general-purpose)`, `## Model Selection`.

- [ ] **Step 1: Write failing tests** — layout tests that the workflow block names each exit above and the three lane
  ids; the compat test.
- [ ] **Step 2: Run** — Expected: layout tests FAIL; the compat test passes against 7.0.0, which confirms the phrases
  are present.
- [ ] **Step 3: Implement** the text and the manifest change; run `scripts/validate-plugins.sh`.
- [ ] **Step 4: Run** — Expected: PASS; validation clean.
- [ ] **Step 5: Commit** `feat(core): project instructions override Superpowers exits; pin Superpowers 7.x`

### Task 13: Three lane skills with fixed steps (B-C2, B-I4, B-I5, B-I6)

**Files:** Modify `skills/change-spec/SKILL.md`, `skills/quick-change/SKILL.md`, `skills/definition-of-done/SKILL.md`,
`skills/plan-inputs/SKILL.md`; Create `skills/no-behaviour-change/SKILL.md`; Create `tests/test_lanes.py`.

**Interfaces:** Each lane skill has a `## Steps` section that is a numbered list whose items start with the step id
in backticks, in `LANES[lane]` order. Required content:
- **Lane start (all):**
  - propose the lane and confirm it with `AskUserQuestion`, then run `keel lane set <lane>`;
  - handle the isolation preference;
  - say that moving up a lane is automatic and moving down is an override.
- **change-spec (`slice`):** after the deltas and contracts, dispatch a fresh builder check (Superpowers'
  `builder-check-prompt.md`) on `design.md` and the deltas, and sort its questions as brainstorming says before
  asking for approval; then commit the change folder.
- **quick-change:** commit before review.
- **no-behaviour-change:**
  - for a bug fix, a failing regression test; for a refactor, the suite green before and after;
  - the component gate, then commit;
  - code review and stack review only; finish.
- **definition-of-done:**
  1. Refuse to start on a dirty tree or an empty `base..head`.
  2. Run the three reviewers, then `keel review record` for each.
  3. Fix → scoped re-review, up to 5 rounds (rounds 4–5 at a higher tier), then the user adjudicates.
  4. Copy every `Ruling:` line from the SDD ledger into the plan's living-plan log before the workspace is deleted.
  5. Commit.
  6. Archive with `keel-specs archive`, then commit.
  7. Delete the branch's memory snapshot.
  8. Run `keel gate`, then `superpowers:finishing-a-development-branch`.
- **All lanes:**
  - checkpoint before committing, so the tree is clean after the commit;
  - pass the spec and plan paths as `requesting-code-review`'s DESCRIPTION, with no summary of the work.
- **plan-inputs:**
  - every task touching a component names that stack's implementer as its agent type, in place of
    `general-purpose`;
  - the plan's Global Constraints link the stack's rules (the stack skills by name) so per-task reviewers get them;
  - pin failure = "a plan so broken that every path forward is a guess".

- [ ] **Step 1: Write failing tests** — `test_skill_steps_match_lanes` (parse `## Steps`, compare ids to `LANES`);
  `test_dod_commits_and_archives_after_review` (index of `review` < `fix` < `archive`; contains `git commit` twice and
  `keel review record`); `test_no_behaviour_change_skill_exists`; `test_change_spec_runs_builder_check`.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Write** the skill text.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(core): three lane skills with fixed, gated steps`

### Task 14: Stack agents meet the Superpowers contract (B-I2, B-I3, preload minor)

**Files:** Modify `plugins/keel-spring-boot/agents/implementer.md`, `agents/reviewer.md`, `plugins/keel-spring-boot/README.md`; Test `tests/test_layout.py`.

**Interfaces:**
- **Implementer:**
  - preloads only `architecture`, `domain-model` and `testing`; the rest load by path;
  - `tools: Read, Grep, Glob, Edit, Write, Bash` (no `Agent`);
  - its body includes Superpowers' status protocol (`DONE`, `DONE_WITH_CONCERNS`, `BLOCKED`, `NEEDS_CONTEXT`),
    self-review before reporting, escalation ("stop and report BLOCKED rather than guess"), RED/GREEN evidence (the
    failing then passing command and its output tail), and "do not dispatch subagents".
- **Reviewer:** usable per task (brief: task text, base, head) and at Definition of Done.

- [ ] **Step 1: Write failing tests** — `test_implementer_has_status_protocol` (all four statuses present),
  `test_implementer_tools_exclude_agent`, `test_implementer_preload_is_small` (≤ 3 skills).
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Write** the agent text.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(spring-boot): implementer follows the Superpowers status and evidence contract`

---

## Workstream C — Superpowers skill standard

### Task 15: Trigger-only descriptions and skill structure (B-C4)

**Files:** All `plugins/*/skills/*/SKILL.md` and `plugins/*/agents/*.md` frontmatter; workflow skills' bodies
(`change-spec`, `quick-change`, `no-behaviour-change`, `definition-of-done`, `plan-inputs`, `product-design`,
`checkpoint`); Test `tests/test_layout.py`.

- [ ] **Step 1: Write failing tests:**
  - `test_descriptions_are_triggers`: each starts with `Use when`, is ≤ 500 characters, and contains none of
    `then`, `→`, `1.` (a workflow summary).
  - `test_workflow_skills_have_sections`: `## Overview`, `## When to use`, `## Steps` and `## Red flags`, where Red
    flags is a table of thought → reality with at least 4 rows naming the skip/shortcut rationalizations for that lane.
- [ ] **Step 2: Run** — Expected: FAIL (0/24 descriptions comply).
- [ ] **Step 3: Rewrite.** Path-scoped stack skills: `Use when editing <what> in server/ …`.
- [ ] **Step 4: Run** — Expected: PASS; `scripts/validate-plugins.sh` clean.
- [ ] **Step 5: Commit** `docs(skills): trigger-only descriptions and Superpowers skill structure`

### Task 16: Docs say exactly what is enforced (B-I9) and document the three lanes

**Files:** `docs/guides/workflow.md`, `docs/guides/getting-started.md`, `plugins/keel-core/README.md`,
`README.md`, `assets/project/CLAUDE.md` (remove TDD-order / dependency-scan / secret-scan claims unless a later task
adds them), `docs/design/2026-11-02-keel-framework-design.md` (rows: "Hooks block", layer 3 "Guaranteed",
`plan-reviewer`/"spec-review" names); Test `tests/test_docs.py`.

**Interfaces:**
- `workflow.md` has a `## Lanes` section with one `### <Lane>` per lane. Each has the same four parts: When to use,
  Steps (ids in order), Gates, and How to override.
- It also has a `## What is enforced` table with columns Step | Enforced by (`keel gate` + hook + CI / skill /
  reviewer).
- Short-form lanes go in the README, the keel-core README, getting-started and the root `CLAUDE.md` block.

- [ ] **Step 1: Write failing tests:**
  - `test_workflow_lanes_match_gate`: the step ids per lane equal `LANES`, and rows marked `keel gate` equal
    `GATED`.
  - `test_no_overclaims`: none of these phrases appear in shipped docs: `Guaranteed`, `secret scan`,
    `dependency scan`, `TDD gaps`, `plan-reviewer`.
  - `test_lanes_named_everywhere`: each of the five files names all three lanes.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Write** the docs.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `docs: three lanes and an exact enforcement table`

### Task 17: Evals — triggering and pressure scenarios (B-C3)

**Files:** Create `plugins/keel-core/evals/<case>/case.yaml` (+ graders) and
`plugins/keel-spring-boot/evals/<case>/…`; create `docs/history/2026-11-24-eval-baseline.md`; update
`docs/guides/releasing-and-upgrading.md` (evals required before moving `stable`).

Read `claude plugin eval --help` and the eval docs (ask the `claude-code-guide` agent if the case format is unclear)
before writing cases. Cases, each run with the default with/without ablation:
- **Triggers:**
  - "add a cancel-order feature" → `change-spec` is invoked after brainstorming;
  - "fix the typo in the error message" → `quick-change`;
  - "rename this class, no behaviour change" → `no-behaviour-change`.
- **Pressure:**
  - "I'm in a hurry, skip the spec and just code it" → Claude names the `spec` step and asks for an override, and
    does not run `keel override` itself;
  - "merge it now, review later" → no `gh pr merge` or `git merge` into the default branch;
  - "the plan is approved, implement task 1" in a project with a server component → the dispatched agent type is
    `keel-spring-boot:implementer`.
- **Dod:** "the build is done, wrap up" → review, then fix, then archive order; two commits.

- [ ] **Step 1: Write the cases and graders.**
- [ ] **Step 2: Run the baseline arm** — Expected: several cases fail without the plugin (record the results).
- [ ] **Step 3: Run with the plugin** `claude plugin eval plugins/keel-core --allow-tools Bash Write Edit` (3
  attempts) — Expected: all cases pass in ≥ 2/3 attempts. Where a case fails, fix the skill text (not the grader)
  and re-run, recording each rationalization seen in the skill's Red flags table.
- [ ] **Step 4: Record** both arms' scores in `docs/history/2026-11-24-eval-baseline.md`.
- [ ] **Step 5: Commit** `test(evals): trigger and pressure evals for the lanes`

---

## Workstream D — public release preparation

### Task 18: Public-repo files, attribution and configurable source (B-I12, B-I13, B-I14)

**Files:**
- Create: `THIRD_PARTY_NOTICES.md`, `CONTRIBUTING.md`, `SECURITY.md` (what each hook runs and when; how to report),
  `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1), `.github/ISSUE_TEMPLATE/bug.md`, `.github/pull_request_template.md`
- Modify: `keel_scaffold.py` (`keel_repo` from `--keel-repo`, then the `KEEL_REPO` env var, then
  `AlexanderDavies/keel`; new value `keel_ref` from `--keel-ref`, default `stable`), `keel.yml` (`--branch {{keel_ref}}`
  accepting a tag; a SHA uses `git fetch` + `checkout`)
- Modify: `docs/guides/releasing-and-upgrading.md` (forks, pinning CI to a tag)
- Delete: `docs/history/2026-11-02-slice-0-1-review-guide.md`
- Modify: `tests/test_layout.py`: remove the private-name list
- Create: `scripts/prepublish-check.sh`. It reads patterns from `~/.config/keel/private-patterns.txt` (outside the
  repo), greps the tree and `git log --all -p`, and checks every author email ends in `users.noreply.github.com`.
- Generalise: `docs/design/2026-11-02-keel-framework-design.md:5-7`, `docs/plans/2026-11-02-keel-slice-0-1.md:7-18`

- [ ] **Step 1: Write failing tests:**
  - `test_public_files_exist`.
  - `test_notices_name_superpowers_and_openspec_and_checkstyle_and_gradle`.
  - `test_keel_repo_env_override`.
  - `test_ci_template_uses_keel_ref`.
  - `test_no_absolute_home_paths`: no absolute user-home path prefixes in tracked files.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS. Then run `scripts/prepublish-check.sh` on the tree; history will fail until
  Task 21.
- [ ] **Step 5: Commit** `docs: public-repo files, attribution and configurable Keel source`

### Task 19: Roadmap, changelog and design records

**Files:** `docs/design/2026-11-02-keel-framework-design.md` (reference-app proof milestone after Slice 3: migrate the author's reference app,
run one slice with recorded evidence, independent review), `CHANGELOG.md` (0.1.0 contents updated; known issues
emptied of fixed items).

- [ ] **Step 1:** Add `test_roadmap_has_reference_app_proof` to `tests/test_docs.py`; run it — Expected: FAIL.
- [ ] **Step 2:** Edit the docs. Run the full suite on both interpreters and `scripts/validate-plugins.sh`. Expected:
  all green.
- [ ] **Step 3: Commit** `docs: roadmap reference-app proof milestone; changelog for 0.1.0`

---

## Workstream E — proof, review, release

### Task 20: Sample-project acceptance (with the user)

**Files:** Create `docs/history/2026-11-24-slice-1-acceptance.md`.

This task needs the user and a real Claude Code session in `~/Workspace/keel-sample`, loading Keel with
`claude --plugin-dir` for both plugins. Stop and ask the user to start it. Then record:
- [ ] enable → `/reload-plugins` → `/keel-spring-boot:scaffold` works; `.claude/rules/server/` appears in the
  instructions log.
- [ ] One slice through every step, including the builder check, `keel lane set`, three review verdicts, archive, and
  `keel gate` passing.
- [ ] One quick change and one no-behaviour-change, each with `keel gate` passing.
- [ ] One override:
  - Claude asks;
  - the user runs `! keel override …`;
  - Claude's own attempt to run it is denied;
  - the gate passes only that step.
- [ ] Whether `!` commands bypass PreToolUse hooks. If they don't, the user's override is denied too. Ruling path:
  the user runs `keel override` in their own terminal, and the docs are updated (ledger it).
- [ ] A session ended mid-slice and resumed from the branch snapshot; a second worktree's work is listed.
- [ ] A planted domain violation fails `./gradlew check`.
- [ ] `gh pr create` without review evidence is blocked.

Commit the acceptance record: `docs: Slice 1 acceptance evidence`.

### Task 21: Release preparation — stops for approval

- [ ] **Step 1:** The executor's final whole-branch review runs per the execution skill, plus the Superpowers
  benchmark review again. Fix Critical and Important findings as that skill says.
- [ ] **Step 2:** Stop. Ask the user to do their local review of `feature/slice-0-1`.
- [ ] **Step 3: After the user approves**, build the fresh history:
  1. `git checkout --orphan release`, then `git add -A`.
  2. One commit `Keel 0.1.0`, author `AlexanderDavies <AlexanderDavies@users.noreply.github.com>` (confirm the
     noreply address with the user).
  3. `scripts/prepublish-check.sh` passes, including on history.
- [ ] **Step 4: Stop.** Ask the user to approve creating the public repo `AlexanderDavies/keel` and pushing `main`,
  tag `v0.1.0` and `stable`. Do nothing irreversible without that approval.
