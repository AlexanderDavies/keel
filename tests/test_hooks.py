"""Tests for keel_memory, keel_state and the keel-core hook scripts (run as subprocesses with JSON on stdin)."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "plugins" / "keel-core"
sys.path.insert(0, str(CORE / "lib"))

import keel_memory as memory  # noqa: E402
import keel_scaffold as sc  # noqa: E402
import keel_state as state  # noqa: E402

VALUES = {"app_name": "orders", "AppName": "Orders", "base_pkg": "com.example.orders",
          "keel_repo": "AlexanderDavies/keel", "keel_ref": "stable"}
CHANGE = "docs/specs/changes/2026-01-02-cancel"
BAD_CAPABILITY = "# orders Specification\n\n## Purpose\nX.\n\n## Requirements\n### Requirement: A\nNo shall here.\n"


def run_keel(*argv):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = sc.main(list(argv))
    return code, buffer.getvalue().strip()


class HookTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.root = self.tmp / "app"
        self.root.mkdir()
        self.data = self.tmp / "data"

    def tearDown(self):
        self._tmp.cleanup()

    def keel_project(self):
        sc.new_project(self.root, dict(VALUES), CORE / "assets")
        return self.root

    def add_change(self, capability="orders"):
        path = self.root / CHANGE / "specs" / capability / "spec.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("## ADDED Requirements\n")

    def hook(self, script, payload):
        env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(CORE), CLAUDE_PLUGIN_DATA=str(self.data))
        result = subprocess.run([sys.executable, str(CORE / "hooks" / script)], input=json.dumps(payload),
                                capture_output=True, text=True, env=env, cwd=str(self.tmp))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout) if result.stdout.strip() else None

    def context(self, payload=None):
        out = self.hook("session_start.py", payload or {"cwd": str(self.root), "source": "startup"})
        return out["hookSpecificOutput"]["additionalContext"] if out else None


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args], cwd=str(cwd), check=True,
                          capture_output=True, text=True).stdout


class BranchMemoryTests(HookTest):
    def repo(self):
        self.keel_project()
        git(self.root, "init", "-b", "main")
        (self.root / ".gitattributes").write_text(".keel/memory/[0-9]*.md merge=union\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-m", "init")
        return self.root

    def test_branch_slug_round_trip(self):
        for name in ["main", "feature/x", "a/b/c", "v1.2_rc-3", "fix/a.b"]:
            slug = sc.branch_slug(name)
            self.assertRegex(slug, r"^[A-Za-z0-9._-]+$")
            self.assertEqual(slug.replace("--", "/"), name)
        self.assertEqual(sc.branch_slug("feature/x"), "feature--x")
        self.assertTrue(sc.branch_slug("we ird:name").startswith("we-ird-name-"))

    def test_branch_slug_never_collides(self):
        names = ["a/b", "a--b", "we ird", "we-ird", "café", "caf-", "detached", "feature/x", "feature--x"]
        slugs = [sc.branch_slug(n) for n in names] + ["detached"]  # the detached-HEAD file name
        self.assertEqual(len(set(slugs)), len(slugs))
        for slug in slugs:
            self.assertRegex(slug, r"^[A-Za-z0-9._-]+$")
        self.assertEqual(sc.branch_slug("feature/x"), "feature--x")

    def test_new_project_points_to_product_design(self):
        self.repo()
        self.assertIn("No snapshot yet — start with /keel-core:product-design", memory.read_memory(self.root))
        memory.write_checkpoint(self.root, {"phase": "feature"}, "n", datetime.now())
        self.assertNotIn("No snapshot yet", memory.read_memory(self.root))
        (self.root / ".keel/memory/current/main.md").unlink()
        product = self.root / "docs/specs/product.md"
        product.write_text(product.read_text().replace("<!-- What the product is, who it serves, what makes it different. -->",
                                                       "A tool for sailors."))
        self.assertNotIn("No snapshot yet", memory.read_memory(self.root))

    def test_current_branch_unborn_and_detached(self):
        git(self.tmp, "init", "-b", "trunk", str(self.root))
        self.assertEqual(sc.current_branch(self.root), "trunk")
        (self.root / "f").write_text("x")
        git(self.root, "add", "f")
        git(self.root, "commit", "-m", "c")
        git(self.root, "checkout", "--detach")
        self.assertIsNone(sc.current_branch(self.root))
        self.assertIsNone(sc.current_branch(self.tmp / "nowhere-git"))

    def test_checkpoint_for_default_branch_lands_with_the_merge(self):
        # Acceptance F7: the default branch's next step is written on the branch, so the merge carries it.
        self.repo()
        git(self.root, "checkout", "-b", "feature/a")
        current, _ = memory.write_checkpoint(self.root, {"phase": "feature", "next": "feature 2"}, "done",
                                             datetime(2026, 1, 2, 9, 0), branch="main")
        self.assertEqual(current, self.root / ".keel/memory/current/main@feature--a.md")
        self.assertFalse((self.root / ".keel/memory/current/feature--a.md").exists())
        git(self.root, "add", "-A")
        git(self.root, "commit", "-m", "a")
        git(self.root, "checkout", "main")
        git(self.root, "merge", "--ff-only", "feature/a")
        self.assertIn("feature 2", memory.read_memory(self.root))
        self.assertEqual(git(self.root, "status", "--porcelain"), "")

    def test_two_branches_handing_off_to_main_merge_without_conflict(self):
        # Final review I2: every finished branch writes main's next step; they must not collide.
        self.repo()
        for name, hour, nxt in (("feature/a", 9, "after a"), ("feature/b", 10, "after b")):
            git(self.root, "checkout", "-q", "-b", name, "main")
            memory.write_checkpoint(self.root, {"phase": "feature", "next": nxt}, name, datetime(2026, 1, 2, hour, 0),
                                    branch="main")
            git(self.root, "add", "-A")
            git(self.root, "commit", "-m", name)
        git(self.root, "checkout", "-q", "main")
        git(self.root, "merge", "-q", "--no-edit", "feature/b")
        git(self.root, "merge", "-q", "--no-edit", "feature/a")  # raises on a conflict
        text = memory.read_memory(self.root)
        self.assertIn("after b", text)  # the newest hand-off wins
        self.assertNotIn("after a", text.split("Recent log")[0])

    def test_a_new_hand_off_replaces_older_ones(self):
        self.repo()
        old = self.root / ".keel/memory/current/main@feature--old.md"
        old.parent.mkdir(parents=True, exist_ok=True)
        old.write_text("# Current state\n\n- **Updated:** 2026-01-01T09:00\n- **Next step:** stale\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-m", "old hand-off")
        git(self.root, "checkout", "-q", "-b", "feature/new")
        memory.write_checkpoint(self.root, {"phase": "feature", "next": "fresh"}, "n", datetime(2026, 1, 2, 9, 0),
                                branch="main")
        self.assertFalse(old.exists())

    def test_checkpoint_cli_for_branch(self):
        self.repo()
        code, out = run_keel("checkpoint", "--phase", "feature", "--next", "feature 2", "--note", "n",
                             "--for-branch", "main", "--root", str(self.root))
        self.assertEqual(code, 0, out)
        self.assertIn("feature 2", (self.root / ".keel/memory/current/main@main.md").read_text())

    def test_two_branch_checkpoints_merge_cleanly(self):
        self.repo()
        now = datetime(2026, 1, 2, 9, 0)
        git(self.root, "checkout", "-b", "feature/a")
        memory.write_checkpoint(self.root, {"phase": "feature", "next": "a-next"}, "note a", now)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-m", "a")
        git(self.root, "checkout", "main")
        git(self.root, "checkout", "-b", "feature/b")
        memory.write_checkpoint(self.root, {"phase": "feature", "next": "b-next"}, "note b", now)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-m", "b")
        git(self.root, "merge", "feature/a", "-m", "merge")
        snaps = sorted(p.name for p in (self.root / ".keel/memory/current").glob("*.md"))
        self.assertEqual(snaps, ["feature--a.md", "feature--b.md"])
        log = (self.root / ".keel/memory/2026-01-02.md").read_text()
        self.assertIn("note a", log)
        self.assertIn("note b", log)
        self.assertIn("feature/a: feature · a-next", memory.read_memory(self.root))

    def test_worktree_checkpoint_visible_from_main_checkout(self):
        self.repo()
        wt = self.tmp / "wt"
        git(self.root, "worktree", "add", "-b", "feature/wt", str(wt))
        memory.write_checkpoint(wt, {"phase": "feature", "next": "wt-next"}, "n", datetime.now())
        memory.write_checkpoint(self.root, {"phase": "small change", "next": "main-next"}, "n", datetime.now())
        main_text = memory.read_memory(self.root)
        self.assertIn("**Next step:** main-next", main_text)
        self.assertIn("Other active work:", main_text)
        self.assertIn("feature/wt: feature · wt-next", main_text)
        self.assertNotIn("main: small change", main_text)
        self.assertIn("main: small change · main-next", memory.read_memory(wt))

    def test_conflicted_snapshot_never_restored(self):
        self.repo()
        git(self.root, "branch", "other")
        snap = memory.snapshot_path(self.root, "main")
        snap.parent.mkdir(parents=True, exist_ok=True)
        snap.write_text("# Current state\n<<<<<<< HEAD\n- **Phase:** feature\n=======\n- **Phase:** x\n>>>>>>> b\n")
        text = memory.read_memory(self.root)
        self.assertIn("unresolved merge conflicts", text)
        self.assertNotIn("<<<<<<<", text)
        self.assertNotIn("- **Phase:** x", text)

    def test_legacy_current_md_still_restored(self):
        self.repo()
        (self.root / ".keel/memory/current.md").write_text("# Current state\n\n- **Next step:** legacy-next\n")
        self.assertIn("legacy-next", memory.read_memory(self.root))
        memory.write_checkpoint(self.root, {"phase": "feature", "next": "new-next"}, "n", datetime.now())
        text = memory.read_memory(self.root)
        self.assertIn("new-next", text)
        self.assertNotIn("legacy-next", text)

    def test_no_commits_and_detached_head(self):
        git(self.tmp, "init", "-b", "main", str(self.root))
        path, _ = memory.write_checkpoint(self.root, {"phase": "feature"}, "n", datetime.now())
        self.assertEqual(path.name, "main.md")
        self.assertIn("Phase:** feature", memory.read_memory(self.root))
        (self.root / "f").write_text("x")
        git(self.root, "add", "f")
        git(self.root, "commit", "-m", "c")
        git(self.root, "checkout", "--detach")
        path, _ = memory.write_checkpoint(self.root, {"phase": "feature"}, "n", datetime.now())
        self.assertEqual(path.name, "detached.md")


class MemoryTests(HookTest):
    def test_checkpoint_overwrites_snapshot_and_appends_log(self):
        memory.write_checkpoint(self.root, {"phase": "feature", "step": "spec"}, "Spec drafted.", datetime(2026, 1, 2, 9, 5))
        memory.write_checkpoint(self.root, {"phase": "feature", "step": "plan", "next": "execute"}, "Plan written.",
                                datetime(2026, 1, 2, 10, 30))
        current = (self.root / ".keel/memory/current/detached.md").read_text()
        self.assertIn("**Current step:** plan", current)
        self.assertNotIn("**Current step:** spec", current)
        log = (self.root / ".keel/memory/2026-01-02.md").read_text()
        self.assertIn("## 09:05 — feature", log)
        self.assertIn("## 10:30 — feature", log)
        self.assertIn("Plan written.", log)

    def test_checkpoint_rejects_multiline_values(self):
        self.keel_project()
        memory.write_checkpoint(self.root, {"phase": "feature", "next": "a\n- **Phase:** forged\r\nb"}, "n",
                                datetime.now())
        text = (self.root / ".keel/memory/current/detached.md").read_text()
        self.assertEqual(len([l for l in text.splitlines() if l.startswith("- **Phase:**")]), 1)
        self.assertEqual(len([l for l in text.splitlines() if l.startswith("- **Next step:**")]), 1)
        self.assertIn("forged", text)

    def test_checkpoint_omits_empty_sections_and_creates_dir(self):
        memory.write_checkpoint(self.root, {"phase": "small change", "questions": ""}, "n", datetime(2026, 1, 2, 9, 0))
        current = (self.root / ".keel/memory/current/detached.md").read_text()
        self.assertIn("**Phase:** small change", current)
        self.assertNotIn("Open questions", current)

    def test_read_memory_includes_snapshot_and_recent_entries(self):
        for minute in range(5):
            memory.write_checkpoint(self.root, {"phase": "feature", "next": f"n{minute}"}, f"entry {minute}",
                                    datetime(2026, 1, 2, 9, minute))
        text = memory.read_memory(self.root, entries=3)
        self.assertIn("**Next step:** n4", text)
        self.assertIn("entry 4", text)
        self.assertNotIn("entry 1", text)

    def test_edit_counter_counts_since_checkpoint(self):
        memory.write_checkpoint(self.root, {"phase": "feature"}, "n", datetime.now())
        time.sleep(0.01)
        for _ in range(3):
            memory.record_edit(self.data, "s1", time.time())
        self.assertEqual(memory.edits_since_checkpoint(self.root, self.data, "s1"), 3)

    def test_cli_checkpoint(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sc.main(["checkpoint", "--phase", "feature", "--next", "write plan", "--note", "Spec approved.",
                            "--root", str(self.root)])
        self.assertEqual(code, 0, buffer.getvalue())
        self.assertIn("**Next step:** write plan", (self.root / ".keel/memory/current/detached.md").read_text())


class StateTests(HookTest):
    def test_project_state_reads_changes_roadmap_and_upgrades(self):
        self.keel_project()
        self.add_change()
        roadmap = self.root / "docs/specs/roadmap.md"
        roadmap.write_text("| Feature | Goal | Acceptance | Change | Status |\n|---|---|---|---|---|\n"
                           "| 0 | Walking skeleton | x | y | ✅ |\n| 1 | Place orders | x | | ⬜ |\n")
        s = state.project_state(self.root, CORE)
        self.assertTrue(s.is_keel_project)
        self.assertEqual(s.active_changes, ["2026-01-02-cancel"])
        self.assertEqual(s.next_feature, "1 — Place orders")
        self.assertEqual(s.pending_upgrade, [])

    def test_state_flags_stale_component_block(self):
        self.keel_project()
        spring = ROOT / "plugins" / "keel-spring-boot" / "assets" / "component"
        sc.add_component(self.root, "server", "keel-spring-boot@keel", spring, sc.load_values(self.root))
        self.assertEqual(state.project_state(self.root, CORE).pending_upgrade, [])
        claude = self.root / "server/CLAUDE.md"
        text = claude.read_text()
        content = next(iter(sc.blocks(text).values()))
        claude.write_text(text.replace(content, content + "tampered\n", 1))
        pending = state.project_state(self.root, CORE).pending_upgrade
        self.assertEqual(len(pending), 1)
        self.assertIn("server", pending[0])
        self.assertIn("run /keel-core:upgrade", state.router_text(state.project_state(self.root, CORE), ""))

    def test_router_text_lists_components(self):
        self.keel_project()
        values = json.loads((self.root / ".keel/project.json").read_text())
        values.update(components={"api": "keel-spring-boot@keel"}, stacks={"api": {"kind": "spring-boot"}},
                      wiring={"api": None})
        (self.root / ".keel/project.json").write_text(json.dumps(values))
        text = state.router_text(state.project_state(self.root, CORE), "R")
        self.assertIn("Components:", text)
        self.assertIn("- `api/` keel-spring-boot@keel (spring-boot), just the component", text)
        self.assertIn("Work in a component's folder loads that stack's skills; its `.claude/rules/<folder>/` file lists which.", text)

    def test_router_text_has_no_components_section_without_components(self):
        self.assertNotIn("Components:", state.router_text(state.State(is_keel_project=True), "R"))

    def test_keel_state_cli_prints_router_text(self):
        self.keel_project()
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sc.main(["state", "--root", str(self.root)])
        self.assertEqual(code, 0)
        self.assertEqual(buffer.getvalue().strip(), self.context().strip())


class SessionStartTests(HookTest):
    def test_session_start_reports_routing_and_state(self):
        self.keel_project()
        self.add_change()
        text = self.context()
        self.assertIn("/keel-core:small-change", text)
        self.assertIn("Active changes: 2026-01-02-cancel", text)

    def test_session_start_outside_keel_project_is_silent(self):
        self.assertIsNone(self.hook("session_start.py", {"cwd": str(self.root), "source": "startup"}))

    def test_session_start_survives_malformed_specs(self):
        self.keel_project()
        (self.root / "docs/specs/roadmap.md").write_bytes(b"\xff\xfe garbage | |\n")
        (self.root / "docs/specs/capabilities/orders").mkdir(parents=True)
        (self.root / "docs/specs/capabilities/orders/spec.md").write_text("### Requirement: \n")
        self.assertIn("/keel-core:help", self.context())

    def test_session_start_flags_pending_upgrade(self):
        self.keel_project()
        claude = self.root / "CLAUDE.md"
        claude.write_text(claude.read_text().replace("Ask, never assume.", "Ask sometimes."))
        self.assertIn("out of date", self.context())

    def test_session_start_restores_memory(self):
        self.keel_project()
        memory.write_checkpoint(self.root, {"phase": "feature", "next": "write plan"}, "Spec approved.", datetime.now())
        text = self.context({"cwd": str(self.root), "source": "resume"})
        self.assertIn("**Next step:** write plan", text)
        self.assertIn("Spec approved.", text)

    def test_session_start_with_missing_or_garbled_memory(self):
        self.keel_project()
        (self.root / ".keel/memory/current/detached.md").write_bytes(b"\x00\xff\xfe binary")
        self.assertIn("/keel-core:help", self.context())
        import shutil
        shutil.rmtree(self.root / ".keel/memory")
        self.assertIn("/keel-core:help", self.context())

    def test_session_start_from_subfolder_finds_project(self):
        self.keel_project()
        (self.root / "server").mkdir()
        self.assertIn("/keel-core:help", self.context({"cwd": str(self.root / "server"), "source": "startup"}))


class ReviewFixTests(HookTest):
    """Final-review findings: corrupt project.json, tools run from a subfolder, digest per subagent."""

    def run_keel(self, *argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sc.main(list(argv))
        return code, buffer.getvalue()

    def in_dir(self, path):
        previous = os.getcwd()
        os.chdir(path)
        self.addCleanup(os.chdir, previous)

    def test_corrupt_project_json_still_emits_routing_with_problem(self):
        self.keel_project()
        (self.root / ".keel/project.json").write_text("{bad")
        text = self.context()
        self.assertIn("/keel-core:help", text)
        self.assertIn("Problem:", text)
        self.assertIn("project.json", text)

    def test_non_dict_project_json_is_a_scaffold_error(self):
        self.keel_project()
        (self.root / ".keel/project.json").write_text("[1]")
        with self.assertRaises(sc.ScaffoldError):
            sc.load_values(self.root)

    def test_keel_state_with_corrupt_project_json_has_no_traceback(self):
        self.keel_project()
        (self.root / ".keel/project.json").write_text("{bad")
        code, out = self.run_keel("state", "--root", str(self.root))
        self.assertEqual(code, 0)
        self.assertIn("/keel-core:help", out)

    def test_checkpoint_from_subfolder_writes_project_memory(self):
        self.keel_project()
        (self.root / "server").mkdir()
        self.in_dir(self.root / "server")
        code, _ = self.run_keel("checkpoint", "--phase", "feature", "--next", "x", "--note", "n")
        self.assertEqual(code, 0)
        self.assertIn("**Next step:** x", (self.root / ".keel/memory/current/detached.md").read_text())
        self.assertFalse((self.root / "server/.keel").exists())

    def test_keel_commands_outside_project_report_error(self):
        self.in_dir(self.tmp)
        code, out = self.run_keel("checkpoint", "--phase", "feature", "--note", "n")
        self.assertEqual(code, 1)
        self.assertIn("not inside a Keel project", out)

    def test_keel_specs_from_subfolder_uses_project_root(self):
        import keel_specs
        self.keel_project()
        bad = self.root / "docs/specs/capabilities/orders/spec.md"
        bad.parent.mkdir(parents=True)
        bad.write_text(BAD_CAPABILITY)
        (self.root / "server").mkdir()
        self.in_dir(self.root / "server")
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = keel_specs.main(["check"])
        self.assertEqual(code, 1, buffer.getvalue())

    def test_keel_specs_check_outside_project_fails(self):
        import keel_specs
        self.in_dir(self.tmp)
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = keel_specs.main(["check"])
        self.assertEqual(code, 1)
        self.assertIn("docs/specs", buffer.getvalue())


class GuardTests(HookTest):
    def edit(self, file_path, cwd=None):
        return self.hook("capability_guard.py", {"cwd": str(cwd or self.root), "tool_name": "Edit",
                                                 "tool_input": {"file_path": str(file_path)}})

    def test_guard_denies_capability_with_active_delta(self):
        self.keel_project()
        self.add_change()
        out = self.edit(self.root / "docs/specs/capabilities/orders/spec.md")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("2026-01-02-cancel", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_guard_runs_for_every_file_editing_tool(self):
        # Final review M11: MultiEdit edits a capability spec as surely as Edit does.
        hooks = json.loads((CORE / "hooks/hooks.json").read_text())["hooks"]["PreToolUse"]
        matcher = next(m["matcher"] for m in hooks if any("capability_guard.py" in h["args"][0] for h in m["hooks"]))
        for tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
            self.assertIn(tool, matcher.split("|"), tool)
        self.keel_project()
        self.add_change()
        spec = str(self.root / "docs/specs/capabilities/orders/spec.md")
        for tool, tool_input in (("MultiEdit", {"file_path": spec, "edits": []}),
                                 ("NotebookEdit", {"notebook_path": spec, "new_source": "x"})):
            with self.subTest(tool=tool):
                out = self.hook("capability_guard.py", {"cwd": str(self.root), "tool_name": tool,
                                                        "tool_input": tool_input})
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_guard_allows_capability_without_active_delta(self):
        self.keel_project()
        self.add_change("billing")
        self.assertIsNone(self.edit(self.root / "docs/specs/capabilities/orders/spec.md"))

    def test_guard_handles_absolute_and_relative_paths(self):
        self.keel_project()
        self.add_change()
        self.assertIsNotNone(self.edit("docs/specs/capabilities/orders/spec.md"))
        self.assertIsNotNone(self.edit("./docs/specs/capabilities/orders/spec.md"))
        self.assertIsNotNone(self.edit("../docs/specs/capabilities/orders/spec.md", cwd=self.root / "docs"))

    def test_guard_ignores_files_outside_project(self):
        self.keel_project()
        self.add_change()
        self.assertIsNone(self.edit(self.tmp / "elsewhere/docs/specs/capabilities/orders/spec.md"))
        self.assertIsNone(self.edit(self.root / "server/Foo.java"))

    def repo_with_project(self):
        self.keel_project()
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "init")

    def test_guard_resolves_project_from_target(self):
        self.repo_with_project()
        wt = self.tmp / "wt"
        git(self.root, "worktree", "add", "-q", "-b", "feature/y", str(wt))
        path = wt / CHANGE / "specs" / "orders" / "spec.md"
        path.parent.mkdir(parents=True)
        path.write_text("## ADDED Requirements\n")
        out = self.edit(wt / "docs/specs/capabilities/orders/spec.md", cwd=self.root)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_guard_denies_when_other_branch_has_delta(self):
        self.repo_with_project()
        git(self.root, "checkout", "-q", "-b", "feature/x")
        self.add_change()
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "delta")
        git(self.root, "checkout", "-q", "main")
        out = self.edit(self.root / "docs/specs/capabilities/orders/spec.md")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        reason = out["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("feature/x", reason)
        self.assertTrue(reason.endswith("If feature/x is already merged, delete it (git branch -d feature/x) "
                                        "or archive the change there."), reason)

    def test_guard_denies_when_other_worktree_has_delta(self):
        self.repo_with_project()
        wt = self.tmp / "wt"
        git(self.root, "worktree", "add", "-q", "-b", "feature/z", str(wt))
        path = wt / CHANGE / "specs" / "orders" / "spec.md"
        path.parent.mkdir(parents=True)
        path.write_text("## ADDED Requirements\n")
        out = self.edit(self.root / "docs/specs/capabilities/orders/spec.md")
        self.assertIn("feature/z", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_guard_denies_other_branch_delta_in_nested_project(self):
        sub = self.root / "sub"
        sub.mkdir()
        sc.new_project(sub, dict(VALUES), CORE / "assets")
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "init")
        git(self.root, "checkout", "-q", "-b", "feature/x")
        path = sub / CHANGE / "specs" / "orders" / "spec.md"
        path.parent.mkdir(parents=True)
        path.write_text("## ADDED Requirements\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "delta")
        git(self.root, "checkout", "-q", "main")
        out = self.edit(sub / "docs/specs/capabilities/orders/spec.md", cwd=sub)
        self.assertIn("feature/x", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_guard_ignores_branch_already_merged(self):
        self.repo_with_project()
        git(self.root, "checkout", "-q", "-b", "feature/x")
        self.add_change()
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "delta")
        git(self.root, "checkout", "-q", "main")
        git(self.root, "merge", "-q", "--ff-only", "feature/x")
        (self.root / CHANGE / "specs" / "orders" / "spec.md").unlink()
        self.assertIsNone(self.edit(self.root / "docs/specs/capabilities/orders/spec.md"))

    def test_guard_ignores_templates(self):
        self.repo_with_project()
        path = self.root / "docs/specs/changes/_templates/specs/orders/spec.md"
        path.parent.mkdir(parents=True)
        path.write_text("x\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "tpl")
        self.assertIsNone(self.edit(self.root / "docs/specs/capabilities/orders/spec.md"))

    def test_guard_silent_outside_keel(self):
        plain = self.tmp / "plain"
        (plain / "docs/specs/capabilities/orders").mkdir(parents=True)
        self.assertIsNone(self.edit(plain / "docs/specs/capabilities/orders/spec.md", cwd=plain))
        self.assertIsNone(self.hook("capability_guard.py", {"tool_input": {"file_path": "docs/specs/capabilities/orders/spec.md"}}))


class WorkflowGuardTests(HookTest):
    """workflow_guard.py: only the user records overrides; merges, default-branch pushes and PRs run keel gate."""

    def bash(self, command, cwd=None, payload_cwd=True):
        data = {"tool_name": "Bash", "tool_input": {"command": command}}
        if payload_cwd:
            data["cwd"] = str(cwd or self.root)
        return self.hook("workflow_guard.py", data)

    def write(self, file_path, tool="Write", cwd=None):
        return self.hook("workflow_guard.py", {"cwd": str(cwd or self.root), "tool_name": tool,
                                               "tool_input": {"file_path": str(file_path), "content": "x"}})

    def denied(self, out):
        self.assertIsNotNone(out, "expected a deny")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        return out["hookSpecificOutput"]["permissionDecisionReason"]

    def repo(self, default="main"):
        self.keel_project()
        git(self.root, "init", "-q", "-b", default)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "scaffold")
        git(self.root, "update-ref", f"refs/remotes/origin/{default}", "HEAD")
        git(self.root, "checkout", "-q", "-b", "feature/x")
        (self.root / "server").mkdir()
        (self.root / "server" / "Tidy.java").write_text("class Tidy {}\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "refactor")
        return self.root

    def record(self, reviewed=True):
        import keel_gate
        sha = git(self.root, "rev-parse", "HEAD").strip()
        keel_gate.set_lane(self.root, "feature/x", "no-behaviour-change")
        if reviewed:
            for reviewer in keel_gate.REVIEWERS["no-behaviour-change"]:
                keel_gate.record_review(self.root, "feature/x", reviewer, "approve", sha)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "evidence")

    def test_claude_cannot_run_keel_override(self):
        self.repo()
        for command in ('keel override review "reviewer away"',
                        'cd server && /opt/keel/bin/keel override review "x"',
                        'git status; KEEL=1 keel override post-review "typo"',
                        'bash -c "keel override review x"',
                        'python3 /p/bin/keel override review x'):
            with self.subTest(command=command):
                self.assertIn("only the user records overrides", self.denied(self.bash(command)))
        for command in ('echo hi > .keel/overrides/feature--x.md', 'tee -a .keel/overrides/feature--x.md',
                        'cp /tmp/x .keel/evidence/feature--x.json'):
            with self.subTest(command=command):
                self.denied(self.bash(command))
        for command in ("keel gate", "git add .keel/evidence .keel/overrides", "cat .keel/overrides/feature--x.md",
                        'echo "keel override is for the user"'):
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command))

    def test_claude_cannot_lower_the_recorded_lane(self):
        import keel_gate
        self.repo()
        self.assertIsNone(self.bash("keel lane set feature"))            # first set
        keel_gate.set_lane(self.root, "feature/x", "feature")
        for command in ("keel lane set small-change", "keel lane set no-behaviour-change", "cd server && keel lane set small-change",
                        "/opt/keel/bin/keel lane set small-change --branch feature/x"):
            with self.subTest(command=command):
                reason = self.denied(self.bash(command))
                self.assertIn("only the user can move down", reason)
                self.assertIn("! keel lane set", reason)
        self.assertIsNone(self.bash("keel lane set feature"))            # same lane
        keel_gate.set_lane(self.root, "feature/x", "no-behaviour-change", lower_ok=True)
        self.assertIsNone(self.bash("keel lane set small-change"))            # raising
        self.assertIsNone(self.bash("keel lane set feature"))

    def test_lane_lowering_is_caught_anywhere_in_the_line(self):
        import keel_gate
        self.repo()
        keel_gate.set_lane(self.root, "feature/x", "feature")
        for command in ("gh pr merge 99999 ; keel lane set small-change", "keel lane set --branch=feature/x small-change",
                        "keel lane set small-change --branch=feature/x", "keel lane set small-change --root=" + str(self.root),
                        "true || keel lane set no-behaviour-change"):
            with self.subTest(command=command):
                self.assertIn("only the user can move down", self.denied(self.bash(command)))
        for command in ("git checkout -b other && keel lane set small-change", "git switch -c other; keel lane set small-change"):
            with self.subTest(command=command):
                self.assertIn("on its own", self.denied(self.bash(command)))
        self.assertIsNone(self.bash("git status && keel lane set feature"))

    def test_claude_cannot_edit_evidence(self):
        self.repo()
        for path, tool in ((self.root / ".keel/evidence/feature--x.json", "Edit"),
                           (self.root / ".keel/overrides/feature--x.md", "Write"),
                           (".keel/overrides/feature--x.md", "Write"),
                           (self.root / "server/../.keel/evidence/new.json", "Write")):
            with self.subTest(path=path):
                self.assertIn("keel review record", self.denied(self.write(path, tool)))
        self.assertIsNone(self.write(self.root / ".keel/memory/current/feature--x.md"))
        self.assertIsNone(self.write(self.root / "server/Tidy.java", "Edit"))

    def test_pr_create_blocked_without_review(self):
        self.repo()
        self.record(reviewed=False)
        reason = self.denied(self.bash("gh pr create --fill"))
        self.assertIn("review", reason)
        self.assertIn('! keel override <step> "<reason>"', reason)
        self.denied(self.bash("git push -u origin feature/x && gh pr create --title t --body b"))
        self.denied(self.bash("gh pr merge --squash"))
        self.denied(self.bash("gh pr merge feature/x --merge"))

    def test_keel_hidden_in_a_variable_cannot_override_or_lower_a_lane(self):
        # Final review M1: the command word is resolved only at run time, so the guard can't see it is keel.
        import keel_gate
        self.repo()
        keel_gate.set_lane(self.root, "feature/x", "feature")
        for command in ("K=keel; $K override review x", 'k=keel; "$k" override review x',
                        "$(echo keel) override review x", "`echo keel` override review x",
                        "${K} lane set no-behaviour-change", "K=keel; $K lane set small-change"):
            with self.subTest(command=command):
                self.assertIn("variable", self.denied(self.bash(command)))
        for command in ('echo "$HOME" override', "$EDITOR notes.md", "K=keel; $K gate", "ls $PWD"):
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command))

    def test_pr_create_without_lane_says_start_a_lane_not_override(self):
        # Acceptance F3: with no lane there is nothing to override; the advice must not suggest one.
        self.repo()
        reason = self.denied(self.bash("gh pr create --fill"))
        self.assertIn("evidence", reason)
        self.assertIn("keel lane set", reason)
        self.assertNotIn("keel override", reason)

    def test_corrupt_evidence_is_not_reported_as_no_lane(self):
        # Final review M8: only missing evidence means "no lane".
        self.repo()
        self.record()
        path = self.root / ".keel/evidence/feature--x.json"
        path.write_text("<<<<<<< ours\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "broken evidence")
        reason = self.denied(self.bash("gh pr create --fill"))
        self.assertIn("evidence", reason)
        self.assertNotIn("no lane", reason)

    def test_gate_that_cannot_run_denies(self):
        # Final review M7: a gate error (here git cannot read a tree the gate needs) denies; it never allows.
        self.repo()
        self.record()
        tree = git(self.root, "rev-parse", "HEAD:server").strip()
        (self.root / ".git/objects" / tree[:2] / tree[2:]).unlink()
        reason = self.denied(self.bash("gh pr create --fill"))
        self.assertIn("keel gate could not check", reason)
        self.assertIn("failed", reason)

    def test_pr_create_allowed_when_gate_passes(self):
        self.repo()
        self.record()
        self.assertIsNone(self.bash("gh pr create --fill"))
        self.assertIsNone(self.bash("gh pr merge --merge"))
        git(self.root, "checkout", "-q", "main")
        self.assertIsNone(self.bash("git merge --no-ff feature/x"))  # gated in a temporary worktree
        self.assertEqual(len(git(self.root, "worktree", "list").splitlines()), 1)

    def test_feature_branch_push_allowed(self):
        self.repo()
        for command in ("git push -u origin feature/x", "git push origin HEAD", "git push",
                        "git push --force origin feature/x", "git push origin feature/x:feature/x",
                        "git push origin --tags", "git push origin --delete old", "git fetch origin main",
                        "git push --all origin"):  # main has nothing new for origin/main
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command))

    def test_merge_main_into_feature_allowed(self):
        self.repo()
        self.assertIsNone(self.bash("git merge main"))
        self.assertIsNone(self.bash("git merge --no-edit origin/main && git push"))

    def test_push_to_master_default_blocked(self):
        self.repo(default="master")
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        for command in ("git push origin HEAD:master", "git push origin feature/x:refs/heads/master",
                        "git push --force origin +feature/x:master", "GIT_TRACE=0 git push origin HEAD:master",
                        f'git -C "{self.root}" push origin HEAD:master', "git status && git push origin HEAD:master",
                        "true || git push origin HEAD:master", "git log | git push origin HEAD:master",
                        "git push origin HEAD:master # ship it", "git -c push.default=current push origin HEAD:master"):
            with self.subTest(command=command):
                self.assertIn("evidence", self.denied(self.bash(command, cwd=elsewhere if "-C" in command else None)))
        git(self.root, "checkout", "-q", "master")
        (self.root / "server").mkdir()
        (self.root / "server" / "Direct.java").write_text("class Direct {}\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "direct")
        for command in ("git push", "git push origin master", "git push --force origin master",
                        "git push --all origin", "git merge feature/x"):
            with self.subTest(command=command):
                self.denied(self.bash(command))
        self.assertIsNone(self.bash("git push origin master:main"))  # main is not this repo's default
        self.assertIsNone(self.bash('git push origin HEAD:master "'))  # unparseable: allowed, CI is the backstop

    def test_first_push_of_scaffold_allowed(self):
        self.keel_project()
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "scaffold")
        self.assertIsNone(self.bash("git push -u origin main"))

    def test_fetch_moves_refs(self):
        self.repo()
        git(self.root, "checkout", "-q", "main")
        for command in ("git fetch origin && git merge origin/feature/x", "git fetch origin feature/x:feature/x && "
                        "git merge feature/x", "git fetch && git merge --no-ff feature/x && git push origin main"):
            with self.subTest(command=command):
                self.assertIn("on its own", self.denied(self.bash(command)))
        git(self.root, "checkout", "-q", "feature/x")
        for command in ("git fetch && git rebase origin/main", "git fetch && git push origin feature/x"):
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command))

    def test_pull_and_rebase_on_default_branch(self):
        self.repo()
        git(self.root, "checkout", "-q", "main")
        for command in ("git pull origin feature/x", "git pull --no-rebase origin feature/x", "git pull origin main:main",
                        "git pull upstream main", "git rebase feature/x", "git rebase --onto feature/x main",
                        "git pull origin main feature/x"):
            with self.subTest(command=command):
                self.assertIn("fetch, then merge as a separate command", self.denied(self.bash(command)))
        for command in ("git pull", "git pull --rebase", "git pull origin", "git pull origin main", "git rebase",
                        "git rebase origin/main", "git rebase @{u}", "git rebase --continue", "git pull --ff-only"):
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command))
        git(self.root, "checkout", "-q", "feature/x")
        self.assertIn("fetch, then merge", self.denied(self.bash("git checkout main && git pull origin feature/x")))
        for command in ("git pull origin feature/x", "git pull origin main", "git rebase main"):
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command))  # not on the default branch

    def test_read_only_git_output_option_is_a_write(self):
        self.repo()
        for command in ("git show --output=.keel/overrides/feature--x.md HEAD:README.md",
                        "git diff --output .keel/evidence/feature--x.json", "git log -o .keel/evidence/x.json",
                        "ls -d .keel/evidence/* | xargs -I{} cp /tmp/forged {}", "ls .keel/evidence | xargs rm",
                        "find .keel/evidence -name '*.json' | xargs -n1 tee",
                        "cp /tmp/x {.keel,x}/evidence/f.json", "cp /tmp/x x/{.keel/evidence,y}/f.json",
                        "D=.keel; cp /tmp/x $D/evidence/f.json", "cp /tmp/x .k*/evidence/f.json",
                        "find .keel -name '*.json' -delete", "find .keel/evidence -exec rm {} +",
                        "sed -i '' s/a/b/ .keel/evidence/f.json", "sed -n '1w.keel/evidence/f.json' x",
                        "echo x > .keel/evidence/f.json", 'printf "%s" x >> .keel/overrides/f.md'):
            with self.subTest(command=command):
                self.denied(self.bash(command))

    def test_read_only_tools_allowed(self):
        self.repo()
        self.record()  # so gh pr create passes its gate and only the write check is under test
        for command in ("jq . .keel/evidence/x.json", "sed -n 1p .keel/evidence/x.json", "find .keel -name '*.json'",
                        'echo "see .keel/evidence" > notes.md', 'gh pr create --body "lists .keel/evidence" --dry-run',
                        "du -sh .keel/evidence", "file .keel/evidence/x.json", "stat .keel/evidence",
                        "diff .keel/evidence/a.json .keel/evidence/b.json", "gh pr view --json body",
                        "mkdir -p .keel/cache", "git -C .keel/evidence log", "cd /tmp && cp x f.json",
                        'git commit -m "update .keel/evidence"'):
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command), command)

    def test_redirect_to_dev_null_is_not_a_write(self):
        self.repo()
        for command in ("ls .keel 2>/dev/null", "ls -R docs .keel 2>/dev/null | head", "cat .keel/evidence/x.json > /dev/null",
                        "ls .keel/evidence &>/dev/null", "ls .keel/overrides 2> /dev/null; echo done"):
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command), command)
        for command in ("ls .keel 2>/dev/null > .keel/evidence/x", "echo x > .keel/evidence/x 2>/dev/null"):
            with self.subTest(command=command):
                self.denied(self.bash(command))

    def test_clustered_sed_in_place_is_a_write(self):
        self.repo()
        for command in ("sed -Ei 's/a/b/' .keel/evidence/f.json", "sed -ni 's/a/b/p' .keel/evidence/f.json",
                        "ls .keel/evidence | xargs sed -Ei s/a/b/", "sed --in-place=.bak s/a/b/ .keel/evidence/f.json",
                        "sed -E -i 's/a/b/' .keel/evidence/f.json"):
            with self.subTest(command=command):
                self.denied(self.bash(command))
        self.assertIsNone(self.bash("sed -En 's/a/b/p' .keel/evidence/f.json"))
        self.denied(self.bash("""find .keel/evidence -name '*.json' | while read f; do cp /tmp/x "$f"; done"""))
        self.assertIsNone(self.bash("ls .keel/evidence | xargs -n1 basename"))

    def test_writes_into_a_project_from_outside_it(self):
        self.repo()
        outside = self.tmp / "outside"
        outside.mkdir()
        root, name = self.root, self.root.name
        for cwd, command in ((root, f"cd {outside} && cp x {root}/.keel/evidence/f.json"),
                             (root, f"cd / && echo x > {root}/.keel/overrides/f.md"),
                             (self.tmp, f"cp /tmp/x {name}/.keel/evidence/f.json"),
                             (self.tmp, f"sed -i '' s/a/b/ {root}/.keel/evidence/f.json"),
                             (outside, f"python3 -c \"open('{root}/.keel/overrides/f.md','w')\"")):
            with self.subTest(command=command):
                self.denied(self.bash(command, cwd=cwd))
        self.denied(self.write(root / ".keel/evidence/f.json", cwd=self.tmp))  # Bash and Write agree
        self.assertIsNone(self.bash(f"cp /tmp/x {outside}/.keel/evidence/f.json", cwd=outside))  # not a project

    def test_bsd_sed_in_place_is_a_write(self):
        self.repo()
        for command in ("sed -I '' 's/a/b/' .keel/evidence/f.json", "sed -I.bak 's/a/b/' .keel/evidence/f.json",
                        "sed -EI 's/a/b/' .keel/evidence/f.json", "sed -E -I '' s/a/b/ .keel/overrides/f.md"):
            with self.subTest(command=command):
                self.denied(self.bash(command))
        for command in ("sed -es/a/i/ .keel/evidence/f.json", "sed -n -es/I/x/p .keel/evidence/f.json"):
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command))

    def test_loop_variable_denial_names_the_cause(self):
        self.repo()
        reason = self.denied(self.bash("""find .keel/evidence -name '*.json' | while read f; do cp /tmp/x "$f"; done"""))
        self.assertIn("run it as a separate command", reason)
        self.assertIn("can't tell where `$", reason)
        self.assertIn("keel lane set", self.denied(self.bash("cp /tmp/x .keel/evidence/f.json")))

    def test_home_relative_write_target_is_expanded(self):
        self.repo()
        outside = self.tmp / "outside"
        outside.mkdir()
        with mock.patch.dict(os.environ, HOME=str(self.tmp)):
            self.denied(self.bash(f"cp /tmp/x ~/{self.root.name}/.keel/evidence/f.json", cwd=outside))
            self.denied(self.bash(f"echo x > ~/{self.root.name}/.keel/overrides/f.md", cwd=outside))
            self.denied(self.bash(f"cp /tmp/x $HOME/{self.root.name}/.keel/evidence/f.json", cwd=outside))
            self.assertIsNone(self.bash("cp /tmp/x ~/outside/.keel/evidence/f.json", cwd=outside))

    def test_option_values_and_false_positives(self):
        self.repo()
        git(self.root, "checkout", "-q", "main")
        self.assertIn("fetch, then merge", self.denied(self.bash("git rebase --rebase-merges feature/x")))
        for command in ("git pull -S origin main", "git pull origin HEAD",
                        "git diff --output-indicator-new=+ .keel/evidence/a.json"):
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command))

    def test_write_checks_silent_outside_keel(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        self.assertIsNone(self.bash("cp /tmp/x .keel/evidence/f.json", cwd=plain))
        self.assertIsNone(self.bash("echo x > .keel/overrides/f.md", payload_cwd=False))

    def test_more_hidden_forms(self):
        self.repo()
        for command in ("time -p git push origin HEAD:main", 'bash -c -e "git push origin HEAD:main"',
                        'bash -e -x -c -- "git push origin HEAD:main"', "time git push origin HEAD:main"):
            with self.subTest(command=command):
                self.denied(self.bash(command))

    def test_guard_silent_outside_keel(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        git(plain, "init", "-q", "-b", "main")
        git(plain, "commit", "-q", "--allow-empty", "-m", "x")
        for command in ("git push origin main", "gh pr create --fill", "git merge other"):
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command, cwd=plain))
                self.assertIsNone(self.bash(command, payload_cwd=False))
        self.assertIsNone(self.write(plain / ".keel/evidence/x.json", cwd=plain))
        self.assertIsNone(self.hook("workflow_guard.py", {"tool_name": "Write",
                                                          "tool_input": {"file_path": ".keel/evidence/x.json"}}))
        for data in ({}, {"tool_name": "Bash"}, {"tool_name": "Bash", "tool_input": {"command": 7}},
                     {"tool_name": "Edit", "tool_input": None}):
            with self.subTest(data=data):
                self.assertIsNone(self.hook("workflow_guard.py", data))


    def on_main_with_clean_tree(self):
        self.repo()
        git(self.root, "checkout", "-q", "main")
        (self.root / "server").mkdir(exist_ok=True)
        (self.root / "server" / "Direct.java").write_text("class Direct {}\n")  # uncommitted

    def test_compound_commands_that_move_refs_are_denied(self):
        self.on_main_with_clean_tree()
        reason = self.denied(self.bash('git add -A && git commit -m "direct" && git push'))
        self.assertIn("run `git push` on its own so keel gate sees the result", reason)
        self.denied(self.bash("git reset --hard feature/x && git push"))
        git(self.root, "checkout", "-q", "feature/x")
        (self.root / "server" / "Direct.java").unlink()
        for command in ("git checkout main && git merge feature/x", "git switch main && git merge feature/x && git push",
                        "git checkout main; git reset --hard feature/x; git push origin main",
                        "git commit -am x && gh pr create --fill", "git stash && gh pr merge"):
            with self.subTest(command=command):
                self.assertIn("on its own", self.denied(self.bash(command)))
        for command in ('git add -A && git commit -m x && git push -u origin feature/x',  # feature push stays free
                        "git push origin feature/x && git checkout main", "git commit -m x && git status"):
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command))

    def test_bot_authored_direct_push_denied(self):
        self.repo()
        git(self.root, "checkout", "-q", "main")
        (self.root / "server").mkdir(exist_ok=True)
        (self.root / "server" / "Evil.java").write_text("class Evil {}\n")
        git(self.root, "add", "-A")
        git(self.root, "-c", "user.name=dependabot[bot]", "commit", "-q", "-m", "bump")
        self.assertIn("no Keel evidence", self.denied(self.bash("git push")))

    def test_bash_writes_to_overrides_and_evidence_denied(self):
        self.repo()
        for command in ("""python3 -c "open('.keel/overrides/feature--x.md','a').write('x')" """,
                        "cd .keel && cp /tmp/x evidence/feature--x.json",
                        "cd .keel/evidence && echo x > feature--x.json",
                        "cd .keel/evidence && python3 -c 'open(\"f.json\",\"w\")'",
                        "perl -pi -e s/a/b/ .keel/evidence/feature--x.json",
                        "dd of=.keel/evidence/feature--x.json", "patch .keel/evidence/feature--x.json /tmp/p",
                        "git checkout other -- .keel/evidence/feature--x.json", "mv /tmp/x .keel/over*/feature--x.md",
                        "git show x:f > .keel/evidence/feature--x.json", "awk '{print}' a > .keel/evidence/f.json",
                        "echo x > $PWD/.keel/overrides/f.md", "ln -s /tmp .keel/overrides", "rm -rf .keel/overrides",
                        "grep x .keel/evidence/f.json > out.txt",
                        "python3 -m keel_scaffold override review r", "python3 -m keel_gate override review r",
                        "keel  --root . override review r"):
            with self.subTest(command=command):
                self.denied(self.bash(command))
        for command in ("cat .keel/evidence/feature--x.json", "git diff .keel/overrides", "ls .keel/evidence",
                        "git log -- .keel/evidence", "grep -r approve .keel/evidence | wc -l",
                        "git add .keel/evidence/feature--x.json && git commit -m evidence",
                        'git commit -m "record .keel/evidence for review" .keel/evidence/feature--x.json',
                        "keel review record --reviewer code --verdict approve --sha HEAD",
                        "tail -n 3 .keel/overrides/feature--x.md < /dev/null"):
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command))

    def test_hidden_commands_are_found(self):
        self.repo()
        for command in ("if true; then git push origin HEAD:main; fi", "for i in 1; do git push origin HEAD:main; done",
                        "if false; then :; else git push origin HEAD:main; fi", "!git push origin HEAD:main",
                        "! git push origin HEAD:main", "nice -n 5 git push origin HEAD:main",
                        "timeout 30 git push origin HEAD:main", "timeout -s KILL 30 git push origin HEAD:main",
                        "sudo git push origin HEAD:main", "sudo -u me git push origin HEAD:main",
                        'bash -c -- "git push origin HEAD:main"', "gh --repo o/r pr create --fill",
                        "gh -R o/r pr merge feature/x", "git push --repo=origin HEAD:main",
                        "git push --repo origin HEAD:main", "echo HEAD:main | xargs git push origin",
                        "xargs -n 1 git push origin < refs.txt"):
            with self.subTest(command=command):
                self.denied(self.bash(command))

    def test_push_destination_with_variables_denied(self):
        self.repo()
        for command in ("B=main; git push origin HEAD:$B", 'git push origin HEAD:"${B:-main}"',
                        "git push origin $(git rev-parse HEAD):main", "git push origin `echo HEAD:main`"):
            with self.subTest(command=command):
                self.denied(self.bash(command))
        self.assertIn("push without variables", self.denied(self.bash("git push origin HEAD:$B")))

    def test_notebook_and_multiedit_writes_denied(self):
        self.repo()
        out = self.hook("workflow_guard.py", {"cwd": str(self.root), "tool_name": "NotebookEdit",
                                              "tool_input": {"notebook_path": ".keel/evidence/x.ipynb"}})
        self.denied(out)
        self.denied(self.write(self.root / ".keel/overrides/feature--x.md", tool="MultiEdit"))


class StopTests(HookTest):
    def stop(self, active=False, session="s1"):
        return self.hook("stop_check.py", {"cwd": str(self.root), "session_id": session, "stop_hook_active": active})

    def test_stop_blocks_on_check_errors(self):
        self.keel_project()
        path = self.root / "docs/specs/capabilities/orders/spec.md"
        path.parent.mkdir(parents=True)
        path.write_text(BAD_CAPABILITY)
        out = self.stop()
        self.assertEqual(out["decision"], "block")
        self.assertIn("keel-specs check", out["reason"])

    def test_stop_hook_does_not_block_twice(self):
        self.keel_project()
        path = self.root / "docs/specs/capabilities/orders/spec.md"
        path.parent.mkdir(parents=True)
        path.write_text(BAD_CAPABILITY)
        self.assertIsNone(self.stop(active=True))

    def test_edit_counter_and_stop_reminder_ask_once(self):
        self.keel_project()
        memory.write_checkpoint(self.root, {"phase": "feature"}, "n", datetime.now())
        time.sleep(0.01)
        for _ in range(15):
            self.hook("edit_counter.py", {"cwd": str(self.root), "session_id": "s1", "tool_name": "Edit",
                                          "tool_input": {"file_path": str(self.root / "x.txt")}})
        out = self.stop()
        self.assertEqual(out["decision"], "block")
        self.assertIn("edits since the last checkpoint", out["reason"])
        self.assertIsNone(self.stop())

    def test_reminder_once_until_checkpoint(self):
        self.keel_project()
        memory.write_checkpoint(self.root, {"phase": "feature"}, "n", datetime.now())
        time.sleep(0.01)
        edit = {"cwd": str(self.root), "session_id": "s1", "tool_name": "Edit",
                "tool_input": {"file_path": str(self.root / "x.txt")}}
        for _ in range(15):
            self.hook("edit_counter.py", edit)
        self.assertEqual(self.stop()["decision"], "block")
        for _ in range(30):
            self.hook("edit_counter.py", edit)
        self.assertIsNone(self.stop())
        time.sleep(0.01)
        memory.write_checkpoint(self.root, {"phase": "feature"}, "n", datetime.now())
        time.sleep(0.01)
        for _ in range(15):
            self.hook("edit_counter.py", edit)
        self.assertEqual(self.stop()["decision"], "block")

    def test_stop_gate_fails_on_non_utf8_spec(self):
        self.keel_project()
        path = self.root / "docs/specs/capabilities/orders/spec.md"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"# Orders\n\xff\xfe broken\n")
        out = self.stop()
        self.assertEqual(out["decision"], "block")
        self.assertIn("UTF-8", out["reason"])

    def test_checkpoint_resets_reminder_count(self):
        self.keel_project()
        for _ in range(15):
            memory.record_edit(self.data, "s1", time.time())
        time.sleep(0.01)
        memory.write_checkpoint(self.root, {"phase": "feature"}, "n", datetime.now())
        self.assertEqual(memory.edits_since_checkpoint(self.root, self.data, "s1"), 0)
        self.assertIsNone(self.stop())

    def test_stop_outside_keel_project_is_silent(self):
        self.assertIsNone(self.stop())


class HooksJsonTests(unittest.TestCase):
    def test_hooks_json_references_existing_scripts(self):
        config = json.loads((CORE / "hooks" / "hooks.json").read_text())["hooks"]
        self.assertEqual(set(config), {"SessionStart", "PreToolUse", "PostToolUse", "Stop"})
        for matchers in config.values():
            for matcher in matchers:
                for handler in matcher["hooks"]:
                    self.assertEqual(handler["command"], "python3")
                    script = handler["args"][0].replace("${CLAUDE_PLUGIN_ROOT}", str(CORE))
                    self.assertTrue(Path(script).exists(), script)

    def test_workflow_guard_wired_for_bash_and_edits(self):
        pre = json.loads((CORE / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"]
        wired = {m["matcher"]: [h["args"][0] for h in m["hooks"]] for m in pre}
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/hooks/workflow_guard.py", wired["Bash"])
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/hooks/workflow_guard.py", wired["Edit|Write|MultiEdit|NotebookEdit"])
        self.assertEqual(len(wired), len(pre), "one entry per matcher")



SPRING = ROOT / "plugins" / "keel-spring-boot"


class DigestTests(HookTest):
    def setUp(self):
        super().setUp()
        (self.root / ".keel").mkdir()
        (self.root / ".keel/project.json").write_text(json.dumps({"components": {"server": "keel-spring-boot@keel"}}))

    def digest(self, path, session="s1"):
        env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(SPRING), CLAUDE_PLUGIN_DATA=str(self.data))
        payload = {"cwd": str(self.root), "session_id": session, "tool_name": "Edit",
                   "tool_input": {"file_path": str(path)}}
        result = subprocess.run([sys.executable, str(SPRING / "hooks" / "digest.py")], input=json.dumps(payload),
                                capture_output=True, text=True, env=env)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_digest_silent_outside_keel_project(self):
        plain = self.tmp / "plain"
        (plain / "server").mkdir(parents=True)
        self.root = plain
        self.assertIsNone(self.digest(plain / "server/A.java"))

    def test_digest_silent_for_a_file_outside_any_project(self):
        outside = self.tmp / "elsewhere"
        outside.mkdir()
        self.assertIsNone(self.digest(outside / "server/A.java"))

    def test_digest_silent_for_unreadable_project_json(self):
        for text in ("{", "[]", '{"components": []}'):
            (self.root / ".keel/project.json").write_text(text)
            self.assertIsNone(self.digest(self.root / "server/A.java"), text)

    def test_digest_emits_once_per_session(self):
        first = self.digest(self.root / "server/src/main/java/A.java")
        text = first["hookSpecificOutput"]["additionalContext"]
        self.assertIn("keel-spring-boot", text)
        self.assertLessEqual(len(text.splitlines()), 14)
        self.assertIsNone(self.digest(self.root / "server/src/main/java/B.java"))
        self.assertIsNotNone(self.digest(self.root / "server/src/main/java/B.java", session="s2"))

    def test_digest_emits_once_per_subagent(self):
        self.assertIsNotNone(self.digest(self.root / "server/A.java"))
        env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(SPRING), CLAUDE_PLUGIN_DATA=str(self.data))
        payload = {"cwd": str(self.root), "session_id": "s1", "agent_id": "agent-7", "tool_name": "Edit",
                   "tool_input": {"file_path": str(self.root / "server/B.java")}}
        result = subprocess.run([sys.executable, str(SPRING / "hooks" / "digest.py")], input=json.dumps(payload),
                                capture_output=True, text=True, env=env)
        self.assertIn("additionalContext", result.stdout)

    def test_digest_ignores_non_server_paths(self):
        self.assertIsNone(self.digest(self.root / "docs/specs/product.md"))
        config = json.loads((SPRING / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"]
        conditions = {h.get("if") for m in config for h in m["hooks"]}
        self.assertEqual(conditions, {None})
        self.assertEqual([m["matcher"] for m in config], ["Edit|Write|MultiEdit"])

    def components(self, mapping):
        (self.root / ".keel/project.json").write_text(json.dumps({"components": mapping}))

    def test_digest_fires_for_a_renamed_component(self):
        self.components({"api": "keel-spring-boot@keel"})
        text = self.digest(self.root / "api/src/x.java")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("in this component", text)
        self.assertNotIn("server/", text)
        self.assertIsNone(self.digest(self.root / "docs/x.md", session="s2"))
        self.assertIsNone(self.digest(self.root / "server/x.java", session="s3"))

    def test_digest_ignores_components_of_other_plugins(self):
        self.components({"api": "keel-spring-boot@keel", "db": "keel-postgres@keel"})
        self.assertIsNone(self.digest(self.root / "db/x.sql"))

    def test_digest_fires_for_server_in_existing_project(self):
        self.components({"server": "keel-spring-boot@keel"})
        self.assertIsNotNone(self.digest(self.root / "server/x.java"))


if __name__ == "__main__":
    unittest.main()
