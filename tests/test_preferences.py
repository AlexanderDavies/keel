"""The project's worktree-or-branch preference: stored once, visible from every checkout, respected by the workflow."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "plugins" / "keel-core"
sys.path.insert(0, str(CORE / "lib"))

import keel_preferences as prefs  # noqa: E402
import keel_scaffold as sc  # noqa: E402
import keel_state as state  # noqa: E402

VALUES = {"app_name": "orders", "AppName": "Orders", "base_pkg": "com.example.orders",
          "keel_repo": "AlexanderDavies/keel", "keel_ref": "stable"}


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), "-c", "commit.gpgsign=false", "-c", "user.email=t@example.com",
                           "-c", "user.name=T", *args], check=True, capture_output=True, text=True).stdout.strip()


def run_cli(*argv):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = sc.main(list(argv))
    return code, buffer.getvalue().strip()


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.root = self.tmp / "app"
        self.root.mkdir()
        sc.new_project(self.root, dict(VALUES), CORE / "assets")

    def tearDown(self):
        self._tmp.cleanup()

    def repo(self):
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "init")

    def test_isolation_is_unset_on_a_new_project(self):
        self.assertEqual(run_cli("preference", "get", "isolation", "--root", str(self.root)), (0, "unset"))

    def test_set_persists_in_a_committable_project_file(self):
        self.assertEqual(run_cli("preference", "set", "isolation", "worktree", "--root", str(self.root))[0], 0)
        stored = json.loads((self.root / ".keel/preferences.json").read_text())
        self.assertEqual(stored["isolation"], "worktree")
        self.assertEqual(set(stored), {"isolation", "updated"})
        self.assertEqual(run_cli("preference", "get", "isolation", "--root", str(self.root)), (0, "worktree"))

    def test_invalid_value_is_rejected_and_nothing_is_written(self):
        code, out = run_cli("preference", "set", "isolation", "sometimes", "--root", str(self.root))
        self.assertEqual(code, 1)
        self.assertIn("worktree", out)
        self.assertFalse((self.root / ".keel/preferences.json").exists())

    def test_choice_made_in_one_worktree_is_visible_in_another_before_merge(self):
        self.repo()
        first, second = self.tmp / "first", self.tmp / "second"
        git(self.root, "worktree", "add", "-q", "-b", "feature/one", str(first))
        git(self.root, "worktree", "add", "-q", "-b", "feature/two", str(second))
        run_cli("preference", "set", "isolation", "branch", "--root", str(first))
        self.assertEqual(run_cli("preference", "get", "isolation", "--root", str(second))[1], "branch")
        self.assertEqual(run_cli("preference", "get", "isolation", "--root", str(self.root))[1], "branch")

    def test_committed_choice_is_read_on_a_fresh_clone(self):
        self.repo()
        run_cli("preference", "set", "isolation", "worktree", "--root", str(self.root))
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "preference")
        clone = self.tmp / "clone"
        subprocess.run(["git", "clone", "-q", str(self.root), str(clone)], check=True)
        self.assertEqual(run_cli("preference", "get", "isolation", "--root", str(clone))[1], "worktree")

    def test_changing_the_choice_wins_over_a_stale_file_in_another_worktree(self):
        self.repo()
        run_cli("preference", "set", "isolation", "worktree", "--root", str(self.root))
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "preference")
        other = self.tmp / "other"
        git(self.root, "worktree", "add", "-q", "-b", "feature/other", str(other))
        run_cli("preference", "set", "isolation", "branch", "--root", str(self.root))
        self.assertEqual(run_cli("preference", "get", "isolation", "--root", str(other))[1], "branch")

    def test_newer_committed_isolation_wins(self):
        self.repo()
        git(self.root, "config", "--local", "keel.isolation", "branch")
        git(self.root, "config", "--local", "keel.isolationUpdated", "2026-01-01T00:00:00+00:00")
        (self.root / ".keel/preferences.json").write_text(
            json.dumps({"isolation": "worktree", "updated": "2026-02-01T00:00:00+00:00"}))
        self.assertEqual(prefs.get_isolation(self.root), "worktree")
        (self.root / ".keel/preferences.json").write_text(
            json.dumps({"isolation": "worktree", "updated": "2025-12-01T00:00:00+00:00"}))
        self.assertEqual(prefs.get_isolation(self.root), "branch")

    def test_corrupt_file_reports_error_without_traceback(self):
        (self.root / ".keel/preferences.json").write_text("{bad")
        code, out = run_cli("preference", "get", "isolation", "--root", str(self.root))
        self.assertEqual(code, 1)
        self.assertIn("preferences.json", out)

    def test_state_shows_the_choice_or_that_it_must_be_asked(self):
        current = state.project_state(self.root, CORE)
        self.assertIn("not set", state.router_text(current, "R"))
        prefs.set_isolation(self.root, "branch")
        current = state.project_state(self.root, CORE)
        self.assertIn("Change isolation: branches", state.router_text(current, "R"))

    def test_corrupt_file_keeps_routing_and_reports_a_problem(self):
        (self.root / ".keel/preferences.json").write_text("{bad")
        text = state.context_for(self.root, CORE)
        self.assertIn("/keel-core:help", text)
        self.assertIn("Problem:", text)


class WorkflowTextTests(unittest.TestCase):
    def test_every_change_entry_point_checks_the_preference(self):
        for name in ("change-spec", "small-change"):
            text = (CORE / "skills" / name / "SKILL.md").read_text()
            self.assertIn("keel preference get isolation", text, name)
            self.assertIn("AskUserQuestion", text, name)
            self.assertIn("keel preference set isolation", text, name)

    def test_shared_instructions_no_longer_mandate_worktrees(self):
        self.assertNotIn("in a worktree", (CORE / "assets/project/CLAUDE.md").read_text())
        routing = (CORE / "assets/routing.md").read_text()
        self.assertIn("keel preference get isolation", routing)
        implementing = next(l for l in routing.splitlines() if l.startswith("| Implementing a plan"))
        self.assertNotIn("using-git-worktrees`,", implementing)


if __name__ == "__main__":
    unittest.main()
