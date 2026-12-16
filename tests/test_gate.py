"""Tests for keel_gate: lanes, evidence, user overrides and `keel gate`, on real temporary git repositories."""
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "plugins" / "keel-core" / "lib"))
sys.path.insert(0, str(HERE))

import keel_gate as gate  # noqa: E402
import keel_scaffold  # noqa: E402
import keel_specs as specs  # noqa: E402
from test_specs import (ADD_CANCEL_DELTA, CAP, JAVA_TEST, VALID_CAPABILITY, VALID_DESIGN, TempDirTest,  # noqa: E402
                        errors, git, messages, plan_text, write_tree)

BRANCH = "feature/cancel"
CHANGE_NAME = "2026-01-02-cancel"
CHANGE_DIR = f"docs/specs/changes/{CHANGE_NAME}"
PLAN = "docs/plans/2026-01-03-cancel.md"
TEST_FILE = "server/src/test/java/x/CancelTest.java"
CODE_FILE = "server/src/main/java/x/Cancel.java"
REFUND = ("\n### Requirement: Refund order\nThe system SHALL refund paid orders.\n\n#### Scenario: Refund paid\n"
          "- **WHEN** a paid order is refunded\n- **THEN** its status is refunded\n")
REFUND_TEST = '@Test @Tag("spec:orders/refund-paid")\nvoid paidOrder_isRefunded() {}\n'
NOW = datetime(2026, 11, 24, 9, 30, 0)


def failed_steps(issues):
    return {i.path for i in errors(issues)}


class GateTest(TempDirTest):
    def repo(self, name="repo", default="main", **project):
        root = Path(self.tmp) / name
        values = dict({"app_name": "orders"}, **project)
        write_tree(root, {CAP: VALID_CAPABILITY, ".keel/project.json": json.dumps(values) + "\n",
                          "README.md": "orders\n"})
        git(root, "init", "-q", "-b", default)
        git(root, "config", "user.email", "test@example.com")
        git(root, "config", "user.name", "Test")
        self.commit(root, "base")
        git(root, "checkout", "-q", "-b", BRANCH)
        return root

    def commit(self, root, message="change"):
        git(root, "add", "-A")
        git(root, "commit", "-q", "--allow-empty", "-m", message)
        return git(root, "rev-parse", "HEAD")

    def review_all(self, root, lane, missing, sha=None):
        sha = sha or git(root, "rev-parse", "HEAD")
        reviewers = gate.REVIEWERS[lane][:-1] if "review" in missing else gate.REVIEWERS[lane]
        gate.set_lane(root, BRANCH, lane)
        for reviewer in reviewers:
            gate.record_review(root, BRANCH, reviewer, "approve", sha)
        self.commit(root, "evidence")

    # Each builder makes a branch that satisfies every gated step of its lane except those in `missing`.

    def build_feature(self, root, missing=()):
        if "spec" not in missing:
            write_tree(root, {CHANGE_DIR + "/design.md": VALID_DESIGN,
                              CHANGE_DIR + "/specs/orders/spec.md": ADD_CANCEL_DELTA})
        spec_sha = self.commit(root, "spec")
        if "plan" not in missing:
            write_tree(root, {PLAN: plan_text(spec_sha, paths=(CAP, CHANGE_DIR + "/design.md"),
                                              change=CHANGE_DIR + "/")})
            self.commit(root, "plan")
        write_tree(root, {CODE_FILE: "class Cancel {}\n"})
        if "coverage" not in missing:
            write_tree(root, {TEST_FILE: "class CancelTest {\n" + JAVA_TEST + "}\n"})
        self.commit(root, "build")
        self.review_all(root, "feature", missing)
        if "post-review" in missing:
            write_tree(root, {CODE_FILE: "class Cancel { int fixed; }\n"})
            self.commit(root, "late code")
        if "archive" not in missing and "spec" not in missing:
            specs.archive(root, CHANGE_NAME)
            self.commit(root, "archive")
        return root

    def build_small_change(self, root, missing=()):
        requirement = REFUND.replace(" SHALL", "") if "spec" in missing else REFUND
        write_tree(root, {CAP: VALID_CAPABILITY + requirement, CODE_FILE: "class Refund {}\n"})
        if "coverage" not in missing:
            write_tree(root, {TEST_FILE: "class RefundTest {\n" + REFUND_TEST + "}\n"})
        self.commit(root, "small change")
        self.review_all(root, "small-change", missing)
        if "post-review" in missing:
            write_tree(root, {CODE_FILE: "class Refund { int fixed; }\n"})
            self.commit(root, "late code")
        return root

    def build_no_behaviour_change(self, root, missing=()):
        write_tree(root, {CODE_FILE: "class Tidy {}\n"})
        if "no-spec-change" in missing:
            write_tree(root, {CAP: VALID_CAPABILITY + "\n"})
        self.commit(root, "refactor")
        self.review_all(root, "no-behaviour-change", missing)
        if "post-review" in missing:
            write_tree(root, {CODE_FILE: "class Tidy { int fixed; }\n"})
            self.commit(root, "late code")
        return root

    def build(self, lane, missing=(), name="repo", default="main"):
        builder = {"feature": self.build_feature, "small-change": self.build_small_change,
                   "no-behaviour-change": self.build_no_behaviour_change}[lane]
        return builder(self.repo(name, default), missing)

    def run_gate(self, root, author=None, branch=BRANCH, default="main"):
        base = git(root, "merge-base", "HEAD", default)
        return gate.gate(root, base, git(root, "rev-parse", "HEAD"), branch, author)


class LaneTableTests(unittest.TestCase):
    def test_lane_tables_match_the_design(self):
        self.assertEqual(gate.LANES, {
            "feature": ["brainstorm", "spec", "plan", "build", "review", "fix", "dod", "archive", "finish"],
            "small-change": ["lane", "spec", "test-first", "build", "gate", "commit", "review", "fix", "dod", "finish"],
            "no-behaviour-change": ["lane", "test-first", "build", "gate", "commit", "review", "fix", "finish"]})
        self.assertEqual(gate.GATED, {
            "feature": ["spec", "plan", "coverage", "review", "archive", "post-review"],
            "small-change": ["spec", "coverage", "review", "post-review"],
            "no-behaviour-change": ["no-spec-change", "review", "post-review"]})
        self.assertEqual(gate.REVIEWERS, {"feature": ["code", "spec", "stack"], "small-change": ["code", "spec", "stack"],
                                          "no-behaviour-change": ["code", "stack"]})


class GatedStepTests(GateTest):
    def test_complete_branch_passes_every_lane(self):
        for lane in gate.GATED:
            with self.subTest(lane=lane):
                root = self.build(lane, name=f"ok-{lane}")
                issues = self.run_gate(root)
                self.assertEqual(errors(issues), [], messages(issues))

    def test_each_missing_step_fails_naming_it(self):
        for lane, steps in gate.GATED.items():
            for step in steps:
                with self.subTest(lane=lane, step=step):
                    root = self.build(lane, missing=(step,), name=f"miss-{lane}-{step}")
                    cascade = {"plan", "coverage"} if (lane, step) == ("feature", "spec") else set()  # need a change
                    self.assertEqual(failed_steps(self.run_gate(root)), {step} | cascade)

    def test_override_lets_one_step_pass(self):
        root = self.build("feature", missing=("archive", "review"))
        self.assertEqual(failed_steps(self.run_gate(root)), {"archive", "review"})
        path = gate.record_override(root, BRANCH, "archive", "folding specs in a follow-up", NOW)
        self.assertEqual(path, root / ".keel" / "overrides" / "feature--cancel.md")
        issues = self.run_gate(root)
        self.assertEqual(failed_steps(issues), {"review"})
        self.assertIn("folding specs in a follow-up", messages(i for i in issues if i.path == "archive"))

    def drop_reviews(self, root):
        path = gate.evidence_path(root, BRANCH)
        data = json.loads(path.read_text())
        data["reviews"] = {}
        path.write_text(json.dumps(data))
        self.commit(root, "no reviews")

    def test_review_override_alone_passes_when_nothing_was_reviewed(self):
        # Acceptance F8: with review skipped there is no reviewed SHA, so post-review has nothing to compare.
        for lane in gate.GATED:
            with self.subTest(lane=lane):
                root = self.build(lane, name=f"skip-{lane}")
                self.drop_reviews(root)
                self.assertEqual(failed_steps(self.run_gate(root)), {"review", "post-review"})
                gate.record_override(root, BRANCH, "review", "trivial", NOW)
                issues = self.run_gate(root)
                self.assertEqual(errors(issues), [], messages(issues))
                self.assertIn("review was overridden", messages(i for i in issues if i.path == "post-review"))

    def test_review_override_still_checks_post_review_against_partial_reviews(self):
        root = self.build("small-change", missing=("review", "post-review"))  # one reviewer approved, then code changed
        gate.record_override(root, BRANCH, "review", "trivial", NOW)
        self.assertEqual(failed_steps(self.run_gate(root)), {"post-review"})

    def test_review_sha_must_be_ancestor(self):
        root = self.build("no-behaviour-change")
        git(root, "checkout", "-q", "-b", "elsewhere", "main")
        write_tree(root, {"other.txt": "x\n"})
        stray = self.commit(root, "elsewhere")
        git(root, "checkout", "-q", BRANCH)
        gate.record_review(root, BRANCH, "stack", "approve", stray)
        self.commit(root, "evidence")
        issues = self.run_gate(root)  # the stray review's tree is not what lands: post-review catches it
        self.assertEqual(failed_steps(issues), {"post-review"})
        self.assertIn("other.txt", messages(errors(issues)))
        path = gate.evidence_path(root, BRANCH)
        data = json.loads(path.read_text())
        del data["reviews"]["stack"]["tree"]
        path.write_text(json.dumps(data))
        self.commit(root, "evidence without a tree")
        issues = self.run_gate(root)
        self.assertIn("review", failed_steps(issues))
        self.assertIn("stack", messages(errors(issues)))

    def test_changes_verdict_fails_review(self):
        root = self.build("no-behaviour-change")
        gate.record_review(root, BRANCH, "code", "changes", git(root, "rev-parse", "HEAD"))
        self.commit(root, "evidence")
        self.assertEqual(failed_steps(self.run_gate(root)), {"review"})

    def test_post_review_code_commit_fails(self):
        root = self.build("small-change")
        write_tree(root, {CODE_FILE: "class Refund { int late; }\n"})
        self.commit(root, "late")
        issues = self.run_gate(root)
        self.assertEqual(failed_steps(issues), {"post-review"})
        self.assertIn(CODE_FILE, messages(errors(issues)))

    def test_post_review_archive_commit_passes(self):
        root = self.build("feature")  # the archive commit comes after the reviewed SHA
        write_tree(root, {".keel/memory/2026-11-24.md": "# log\n", PLAN: (root / PLAN).read_text() + "\nlog\n"})
        self.commit(root, "memory and living-plan log")
        issues = self.run_gate(root)
        self.assertEqual(errors(issues), [], messages(issues))

    def test_merging_default_into_branch_after_review_passes(self):
        root = self.build("no-behaviour-change")
        git(root, "checkout", "-q", "main")
        write_tree(root, {"server/src/main/java/x/Other.java": "class Other {}\n"})
        self.commit(root, "main moves on")
        git(root, "checkout", "-q", BRANCH)
        git(root, "merge", "-q", "--no-edit", "main")
        issues = self.run_gate(root)
        self.assertEqual(errors(issues), [], messages(issues))

    def test_post_review_merge_of_side_branch_fails(self):
        root = self.build("no-behaviour-change")
        git(root, "checkout", "-q", "-b", "side")
        write_tree(root, {"src/Evil.java": "class Evil {}\n"})
        self.commit(root, "evil")
        git(root, "checkout", "-q", BRANCH)
        git(root, "merge", "-q", "--no-ff", "--no-edit", "side")
        issues = self.run_gate(root)
        self.assertEqual(failed_steps(issues), {"post-review"})
        self.assertIn("src/Evil.java", messages(errors(issues)))

    def test_post_review_merge_of_default_branch_passes(self):
        root = self.build("no-behaviour-change")
        git(root, "checkout", "-q", "main")
        write_tree(root, {"server/src/main/java/x/Other.java": "class Other {}\n"})
        self.commit(root, "main moves on")
        git(root, "checkout", "-q", BRANCH)
        git(root, "merge", "-q", "--no-ff", "--no-edit", "main")
        issues = self.run_gate(root)
        self.assertEqual(errors(issues), [], messages(issues))

    def main_moves_on(self, root):
        git(root, "checkout", "-q", "main")
        write_tree(root, {"server/src/main/java/x/Other.java": "class Other {}\n"})
        self.commit(root, "main moves on")
        git(root, "checkout", "-q", BRANCH)

    def test_post_review_evil_merge_adds_file_fails(self):
        root = self.build("no-behaviour-change")
        self.main_moves_on(root)
        git(root, "merge", "-q", "--no-ff", "--no-commit", "main")
        write_tree(root, {"src/Evil.java": "class Evil {}\n"})
        self.commit(root, "merge main")
        issues = self.run_gate(root)
        self.assertEqual(failed_steps(issues), {"post-review"})
        self.assertIn("src/Evil.java", messages(errors(issues)))
        self.assertNotIn("Other.java", messages(errors(issues)))

    def test_post_review_merge_resolution_edit_fails(self):
        root = self.build("no-behaviour-change")
        self.main_moves_on(root)
        git(root, "merge", "-q", "--no-ff", "--no-commit", "main")
        write_tree(root, {CODE_FILE: "class Tidy { int sneaked; }\n"})
        self.commit(root, "merge main")
        issues = self.run_gate(root)
        self.assertEqual(failed_steps(issues), {"post-review"})
        self.assertIn(CODE_FILE, messages(errors(issues)))

    def test_post_review_commit_tree_with_base_parent_fails(self):
        root = self.build("no-behaviour-change")
        tip = git(root, "rev-parse", "HEAD")
        base = git(root, "merge-base", "HEAD", "main")
        write_tree(root, {"src/Evil.java": "class Evil {}\n"})
        git(root, "add", "-A")
        tree = git(root, "write-tree")
        forged = git(root, "commit-tree", tree, "-p", tip, "-p", base, "-m", "looks like a merge of main")
        git(root, "reset", "-q", "--hard", forged)
        issues = self.run_gate(root)
        self.assertEqual(failed_steps(issues), {"post-review"})
        self.assertIn("src/Evil.java", messages(errors(issues)))

    def test_post_review_side_branch_that_merged_main_passes(self):
        root = self.build("no-behaviour-change")
        self.main_moves_on(root)
        git(root, "checkout", "-q", "-b", "side")
        git(root, "merge", "-q", "--no-ff", "--no-edit", "main")
        git(root, "checkout", "-q", BRANCH)
        git(root, "merge", "-q", "--no-ff", "--no-edit", "side")
        issues = self.run_gate(root)
        self.assertEqual(errors(issues), [], messages(issues))

    def assert_post_review_fails_naming(self, root, path):
        issues = self.run_gate(root)
        self.assertEqual(failed_steps(issues), {"post-review"}, messages(issues))
        self.assertIn(path, messages(errors(issues)))

    def test_post_review_mode_change_fails(self):
        root = self.build("no-behaviour-change")
        os.chmod(root / "README.md", 0o755)
        self.commit(root, "make it executable")
        self.assert_post_review_fails_naming(root, "README.md")

    def test_post_review_symlink_swap_fails(self):
        root = self.build("no-behaviour-change")
        (root / "README.md").unlink()
        os.symlink("orders\n", str(root / "README.md"))  # link target text == the old file content
        self.commit(root, "swap for a symlink")
        self.assert_post_review_fails_naming(root, "README.md")

    def test_post_review_unpushed_local_main_does_not_excuse(self):
        root = self.build("no-behaviour-change")
        git(root, "update-ref", "refs/remotes/origin/main", "main")
        git(root, "checkout", "-q", "main")
        write_tree(root, {"src/Evil.java": "class Evil {}\n"})
        self.commit(root, "unpushed on local main")
        git(root, "checkout", "-q", BRANCH)
        write_tree(root, {"src/Evil.java": "class Evil {}\n"})
        self.commit(root, "same file on the branch")
        issues = gate.gate(root, git(root, "merge-base", "HEAD", "origin/main"), "HEAD", BRANCH)
        self.assertEqual(failed_steps(issues), {"post-review"}, messages(issues))
        self.assertIn("src/Evil.java", messages(errors(issues)))

    def test_post_review_delete_branch_added_file_fails(self):
        root = self.build("no-behaviour-change")  # the branch added CODE_FILE before review
        git(root, "rm", "-q", CODE_FILE)
        self.commit(root, "drop it after review")
        self.assert_post_review_fails_naming(root, CODE_FILE)

    def test_post_review_partial_revert_to_default_fails(self):
        root = self.repo()
        write_tree(root, {"README.md": "orders\nwith the auth check\n", CODE_FILE: "class Tidy {}\n"})
        self.commit(root, "reviewed work")
        self.review_all(root, "no-behaviour-change", ())
        write_tree(root, {"README.md": "orders\n"})  # back to main's content
        self.commit(root, "quietly revert one reviewed edit")
        self.assert_post_review_fails_naming(root, "README.md")

    def test_old_format_override_is_reported_not_used(self):
        root = self.build("no-behaviour-change", missing=("review",))
        write_tree(root, {".keel/overrides/feature--cancel.md": "- 2026-11-24T09:30:00 · review · old style\n"})
        issues = self.run_gate(root)
        self.assertEqual(failed_steps(issues), {"review"})
        self.assertIn("override in old format ignored; re-record it",
                      messages(i for i in issues if i.level == "info" and i.path == "review"))

    def test_override_committed_after_review_passes_post_review(self):
        root = self.build("no-behaviour-change")
        gate.record_override(root, BRANCH, "review", "re-review scheduled", NOW)
        self.commit(root, "override")
        issues = self.run_gate(root)
        self.assertEqual(errors(issues), [], messages(issues))

    def test_symbolic_reviewed_sha_fails(self):
        for symbolic in ("HEAD", BRANCH, "main"):
            with self.subTest(sha=symbolic):
                root = self.build("no-behaviour-change", name=f"symbolic-{symbolic.replace('/', '-')}")
                path = gate.evidence_path(root, BRANCH)
                data = json.loads(path.read_text())
                data["reviews"]["stack"]["sha"] = symbolic
                path.write_text(json.dumps(data))
                self.commit(root, "evidence")
                issues = self.run_gate(root)
                self.assertIn("review", failed_steps(issues))
                self.assertIn("stack", messages(i for i in errors(issues) if i.path == "review"))

    def test_override_under_another_lane_is_ignored(self):
        root = self.build("small-change", missing=("review",))
        gate.set_lane(root, BRANCH, "no-behaviour-change", lower_ok=True)
        gate.record_override(root, BRANCH, "review", "nbc reviewers only", NOW)
        gate.set_lane(root, BRANCH, "small-change")
        self.commit(root, "lane moved up")
        issues = self.run_gate(root)
        self.assertEqual(failed_steps(issues), {"review"})
        self.assertIn("no-behaviour-change", messages(i for i in issues if i.level == "info"))

    def test_archive_requires_archived_folder(self):
        root = self.build("feature", missing=("archive",))
        git(root, "rm", "-rq", CHANGE_DIR)
        self.commit(root, "delete the change instead of archiving it")
        gate.record_override(root, BRANCH, "coverage", "tests moved", NOW)
        self.assertIn("archive", failed_steps(self.run_gate(root)))

    def test_archive_in_nested_project_fails_when_active(self):
        repo = Path(self.tmp) / "mono"
        root = repo / "orders"
        write_tree(root, {CAP: VALID_CAPABILITY, ".keel/project.json": "{}\n"})
        git(repo, "init", "-q", "-b", "main")
        git(repo, "config", "user.email", "test@example.com")
        git(repo, "config", "user.name", "Test")
        self.commit(repo, "base")
        git(repo, "checkout", "-q", "-b", BRANCH)
        write_tree(root, {CHANGE_DIR + "/design.md": VALID_DESIGN,
                          CHANGE_DIR + "/specs/orders/spec.md": ADD_CANCEL_DELTA})
        self.commit(repo, "spec")
        gate.set_lane(root, BRANCH, "feature")
        issues = self.run_gate(root)
        self.assertIn("archive", failed_steps(issues))
        self.assertNotIn("spec", failed_steps(issues))

    def test_no_spec_change_catches_delete_and_rename(self):
        for how in ("delete", "rename"):
            with self.subTest(how=how):
                root = self.build("no-behaviour-change", name=f"nsc-{how}")
                if how == "delete":
                    git(root, "rm", "-q", CAP)
                else:
                    (root / "docs" / "notes").mkdir(parents=True)
                    git(root, "mv", CAP, "docs/notes/orders.md")
                self.commit(root, how)
                self.assertIn("no-spec-change", failed_steps(self.run_gate(root)))

    def test_head_must_be_checked_out_for_tree_steps(self):
        root = self.build("small-change")
        earlier = git(root, "rev-parse", "HEAD~1")
        issues = gate.gate(root, git(root, "merge-base", "HEAD", "main"), earlier, BRANCH)
        self.assertIn("check out", messages(errors(issues)))


class EvidenceTests(GateTest):
    def test_set_lane_raises_freely_and_lowers_only_for_the_user(self):
        root = self.repo()
        for lane in ("no-behaviour-change", "small-change", "feature", "feature"):
            gate.set_lane(root, BRANCH, lane)
        for lane in ("small-change", "no-behaviour-change"):
            with self.assertRaisesRegex(gate.GateError, "only the user can move down"):
                gate.set_lane(root, BRANCH, lane)
        gate.set_lane(root, BRANCH, "small-change", lower_ok=True)
        self.assertEqual(gate._load_evidence(root, BRANCH)["lane"], "small-change")

    def test_lane_is_never_recorded_on_the_default_branch(self):
        # Adoption issue 19: a lane set before branching wrote .keel/evidence/main.json.
        root = self.repo()
        with self.assertRaisesRegex(gate.GateError, "default branch"):
            gate.set_lane(root, "main", "no-behaviour-change")
        self.assertIsNone(gate._load_evidence(root, "main"))

    def test_bot_without_evidence(self):
        root = self.repo()
        write_tree(root, {"server/build.gradle": "// bumped\n"})
        self.commit(root, "bump")
        self.assertEqual(errors(self.run_gate(root, author="dependabot[bot]")), [])
        self.assertEqual(errors(self.run_gate(root, author="renovate[bot]")), [])
        write_tree(root, {CAP: VALID_CAPABILITY + "\n"})
        self.commit(root, "touch spec")
        self.assertEqual(failed_steps(self.run_gate(root, author="dependabot[bot]")), {"no-spec-change"})

    def test_gate_bots_configurable(self):
        root = self.repo(gate_bots=["tidy-bot"])  # configured on the default branch
        write_tree(root, {"server/build.gradle": "// bumped\n"})
        self.commit(root, "bump")
        self.assertEqual(errors(self.run_gate(root, author="tidy-bot")), [])
        self.assertTrue(errors(self.run_gate(root, author="dependabot[bot]")))

    def test_branch_cannot_add_itself_to_gate_bots(self):
        root = self.repo()
        write_tree(root, {".keel/project.json": json.dumps({"app_name": "orders", "gate_bots": ["someone"]}),
                          CODE_FILE: "class X {}\n"})
        self.commit(root, "make me a bot")
        self.assertEqual(failed_steps(self.run_gate(root, author="someone")), {"evidence"})

    def test_branch_cannot_move_default_branch(self):
        root = self.repo()
        write_tree(root, {".keel/project.json": json.dumps({"app_name": "orders", "default_branch": BRANCH}),
                          CODE_FILE: "class X {}\n"})
        self.commit(root, "my branch is the default now")
        self.assertEqual(gate.default_branch(root), "main")
        out = io.StringIO()
        with redirect_stdout(out):
            code = keel_scaffold.main(["gate", "--root", str(root), "--author", "someone"])
        self.assertEqual(code, 1, out.getvalue())
        self.assertIn("no Keel evidence", out.getvalue())

    def test_human_without_evidence_fails(self):
        root = self.repo()
        write_tree(root, {CODE_FILE: "class X {}\n"})
        self.commit(root)
        issues = errors(self.run_gate(root, author="someone"))
        self.assertEqual(messages(issues),
                         f"no Keel evidence for {BRANCH}; start the change with a lane skill")

    def test_evidence_file_shape(self):
        root = self.repo()
        sha = git(root, "rev-parse", "HEAD")
        path = gate.set_lane(root, BRANCH, "small-change")
        self.assertEqual(path, root / ".keel" / "evidence" / "feature--cancel.json")
        self.assertEqual(gate.record_review(root, BRANCH, "code", "approve", "HEAD"), path)
        tree = git(root, "rev-parse", "HEAD^{tree}")
        self.assertEqual(json.loads(path.read_text()),
                         {"lane": "small-change", "reviews": {"code": {"verdict": "approve", "sha": sha, "tree": tree,
                                                                "fork_tree": tree}}})
        gate.set_lane(root, BRANCH, "feature")  # moving up keeps recorded reviews
        self.assertEqual(json.loads(path.read_text())["reviews"]["code"]["sha"], sha)

    def test_bad_lane_verdict_or_sha_rejected(self):
        root = self.repo()
        with self.assertRaises(keel_scaffold.ScaffoldError):
            gate.set_lane(root, BRANCH, "fast")
        with self.assertRaises(keel_scaffold.ScaffoldError):
            gate.record_review(root, BRANCH, "code", "approve", "HEAD")  # no lane yet
        gate.set_lane(root, BRANCH, "small-change")
        for reviewer, verdict, sha in (("code", "lgtm", "HEAD"), ("code", "approve", "deadbeef"),
                                       ("style", "approve", "HEAD")):
            with self.subTest(reviewer=reviewer, verdict=verdict, sha=sha):
                with self.assertRaises(keel_scaffold.ScaffoldError):
                    gate.record_review(root, BRANCH, reviewer, verdict, sha)

    def test_override_requires_reason_and_known_step(self):
        root = self.repo()
        gate.set_lane(root, BRANCH, "no-behaviour-change")
        for step, reason in (("review", ""), ("review", "   "), ("coverage", "no tests"), ("deploy", "x")):
            with self.subTest(step=step, reason=reason):
                with self.assertRaises(keel_scaffold.ScaffoldError):
                    gate.record_override(root, BRANCH, step, reason, NOW)
        path = gate.record_override(root, BRANCH, "review", "reviewer\nunavailable", NOW)
        line = "- 2026-11-24T09:30:00 · no-behaviour-change · review · reviewer unavailable"
        self.assertIn(line, path.read_text().splitlines())
        self.assertIn(line, (root / ".keel" / "memory" / "2026-11-24.md").read_text().splitlines())

    def test_override_without_lane_rejected(self):
        root = self.repo()
        with self.assertRaises(keel_scaffold.ScaffoldError):
            gate.record_override(root, BRANCH, "review", "why", NOW)


class RewrittenHistoryTests(GateTest):
    """Squash and rebase rewrite the reviewed SHA; the recorded reviewed tree keeps the review valid."""

    def squash(self, root):
        git(root, "reset", "-q", "--soft", git(root, "merge-base", "HEAD", "main"))
        return self.commit(root, "squashed")

    def test_review_survives_squash(self):
        for lane in ("small-change", "no-behaviour-change"):
            with self.subTest(lane=lane):
                root = self.build(lane, name=f"squash-{lane}")
                self.squash(root)
                issues = self.run_gate(root)
                self.assertEqual(errors(issues), [], messages(issues))

    def test_review_survives_rebase_onto_main(self):
        root = self.build("no-behaviour-change")
        git(root, "checkout", "-q", "main")
        write_tree(root, {"server/src/main/java/x/Other.java": "class Other {}\n"})
        self.commit(root, "main moves on")
        git(root, "checkout", "-q", BRANCH)
        git(root, "rebase", "-q", "main")
        issues = self.run_gate(root)
        self.assertEqual(errors(issues), [], messages(issues))
        self.squash(root)  # rebase then squash, as the finish step does
        issues = self.run_gate(root)
        self.assertEqual(errors(issues), [], messages(issues))

    def test_squash_then_unreviewed_change_fails_post_review(self):
        root = self.build("no-behaviour-change")
        self.squash(root)
        write_tree(root, {CODE_FILE: "class Tidy { int late; }\n"})
        self.commit(root, "late")
        issues = errors(self.run_gate(root))
        self.assertEqual(failed_steps(issues), {"post-review"})
        self.assertIn(CODE_FILE, messages(issues))

    def test_tree_missing_and_sha_not_ancestor_fails(self):
        root = self.build("no-behaviour-change")
        path = gate.evidence_path(root, BRANCH)
        data = json.loads(path.read_text())
        for record in data["reviews"].values():
            record.pop("tree")
            record.pop("fork_tree")
        path.write_text(json.dumps(data))
        self.commit(root, "evidence from an older keel")
        self.squash(root)
        self.assertEqual(failed_steps(self.run_gate(root)), {"review", "post-review"})

    def test_invalid_tree_and_sha_not_ancestor_fails(self):
        root = self.build("no-behaviour-change")
        path = gate.evidence_path(root, BRANCH)
        data = json.loads(path.read_text())
        for record in data["reviews"].values():
            record["tree"] = "0" * 40
        path.write_text(json.dumps(data))
        self.commit(root, "bad tree")
        self.squash(root)
        self.assertEqual(failed_steps(self.run_gate(root)), {"review", "post-review"})


class PushToDefaultTests(GateTest):
    """CI on a push to the default branch: evidence comes from the pushed range, D is the push's `before`."""

    def merge_into_main(self, root):
        git(root, "checkout", "-q", "main")
        before = git(root, "rev-parse", "HEAD")
        git(root, "merge", "-q", "--no-ff", "--no-edit", BRANCH)
        head = git(root, "rev-parse", "HEAD")
        git(root, "update-ref", "refs/remotes/origin/main", head)  # in CI origin/main is already the pushed head
        return before, head

    def push_gate(self, root, before, head, author=None):
        return gate.gate(root, before, head, "main", author, default_tip=before)

    def test_push_to_default_reads_evidence_from_range(self):
        for lane in gate.GATED:
            with self.subTest(lane=lane):
                root = self.build(lane, name=f"push-{lane}")
                before, head = self.merge_into_main(root)
                issues = self.push_gate(root, before, head)
                self.assertEqual(errors(issues), [], messages(issues))

    def test_push_to_default_post_review_compares_against_before(self):
        root = self.build("small-change", missing=("post-review",))
        before, head = self.merge_into_main(root)
        self.assertEqual(failed_steps(self.push_gate(root, before, head)), {"post-review"})

    def test_push_to_default_never_reads_default_branch_evidence(self):
        root = self.build("no-behaviour-change", missing=("review",))
        before, head = self.merge_into_main(root)
        # Evidence named for main itself must not count. set_lane refuses the default branch, so plant it by hand.
        gate._save_evidence(root, "main", {"lane": "no-behaviour-change", "reviews": {}})
        for reviewer in gate.REVIEWERS["no-behaviour-change"]:
            gate.record_review(root, "main", reviewer, "approve", head)
        self.assertEqual(failed_steps(self.push_gate(root, before, head)), {"review"})

    def test_direct_push_without_evidence_fails(self):
        root = self.repo()
        git(root, "checkout", "-q", "main")
        before = git(root, "rev-parse", "HEAD")
        write_tree(root, {CODE_FILE: "class Direct {}\n"})
        head = self.commit(root, "straight to main")
        issues = errors(self.push_gate(root, before, head, author="someone"))
        self.assertEqual(failed_steps(issues), {"evidence"})
        self.assertIn("no Keel evidence", messages(issues))

    def test_several_evidence_files_are_each_checked(self):
        root = self.build("no-behaviour-change")
        git(root, "checkout", "-q", "-b", "feature/other", "main")
        write_tree(root, {"server/src/main/java/x/Other.java": "class Other {}\n"})
        self.commit(root, "other")
        gate.set_lane(root, "feature/other", "no-behaviour-change")  # lane but no reviews
        self.commit(root, "other evidence")
        git(root, "checkout", "-q", "main")
        before = git(root, "rev-parse", "HEAD")
        git(root, "merge", "-q", "--no-ff", "--no-edit", BRANCH)
        git(root, "merge", "-q", "--no-ff", "--no-edit", "feature/other")
        issues = errors(self.push_gate(root, before, git(root, "rev-parse", "HEAD")))
        self.assertEqual(failed_steps(issues), {"review", "post-review"})
        self.assertIn("feature--other: no code review recorded", messages(issues))
        self.assertNotIn("feature--cancel: no", messages(issues))  # its own reviews are found and pass

    def bot_push(self, root, files, author):
        git(root, "checkout", "-q", "main")
        before = git(root, "rev-parse", "HEAD")
        write_tree(root, files)
        git(root, "add", "-A")
        git(root, "-c", f"user.name={author}", "-c", "user.email=bot@example.com", "commit", "-q", "-m", "bump")
        return before, git(root, "rev-parse", "HEAD")

    def test_bot_authored_direct_push_without_evidence_fails(self):
        root = self.repo()  # commit authorship is self-asserted: it never stands in for evidence on a push
        before, head = self.bot_push(root, {"server/build.gradle": "// bumped\n"}, "dependabot[bot]")
        for author in (None, "dependabot[bot]", "a-human"):
            with self.subTest(author=author):
                self.assertEqual(failed_steps(self.push_gate(root, before, head, author=author)), {"evidence"})

    def test_mixed_human_and_bot_commits_without_evidence_fail(self):
        root = self.repo()
        before, _ = self.bot_push(root, {"server/build.gradle": "// bumped\n"}, "dependabot[bot]")
        write_tree(root, {CODE_FILE: "class Sneaky {}\n"})
        head = self.commit(root, "human rides along")
        issues = errors(self.push_gate(root, before, head, author="a-human"))
        self.assertEqual(failed_steps(issues), {"evidence"})

    def test_unknown_base_is_a_force_push(self):
        root = self.repo()
        issues = errors(gate.gate(root, "unknown", "HEAD", "main"))
        self.assertEqual(messages(issues), "force-push to main cannot be checked; open a PR instead")

    def test_unknown_default_tip_is_an_error(self):
        root = self.build("no-behaviour-change")
        issues = gate.gate(root, git(root, "merge-base", "HEAD", "main"), "HEAD", BRANCH, default_tip="nope")
        self.assertIn("nope", messages(errors(issues)))

    def test_none_base_passes_scaffold_only_tree(self):
        root = self.repo()
        write_tree(root, {"CLAUDE.md": "x\n", "dev.sh": "#!/bin/sh\n", ".github/workflows/keel.yml": "x\n",
                          ".claude/settings.json": "{}\n", ".gitignore": "x\n", "docs/adr/README.md": "x\n"})
        self.commit(root, "scaffold")
        self.assertEqual(errors(gate.gate(root, "none", "HEAD", "main")), [])
        self.assertEqual(errors(gate.gate(root, None, "HEAD", "main")), [])

    def test_none_base_with_code_fails_clearly(self):
        root = self.repo()
        write_tree(root, {CODE_FILE: "class X {}\n"})
        self.commit(root, "code")
        issues = errors(gate.gate(root, "none", "HEAD", "main"))
        self.assertEqual(failed_steps(issues), {"gate"})
        self.assertIn("no base commit", messages(issues))
        self.assertIn(CODE_FILE, messages(issues))


class DefaultBranchTests(GateTest):
    def test_default_branch_master(self):
        root = self.build("no-behaviour-change", default="master")
        self.assertEqual(gate.default_branch(root), "master")
        self.assertEqual(errors(self.run_gate(root, default="master")), [])
        out = io.StringIO()
        with redirect_stdout(out):
            code = keel_scaffold.main(["gate", "--root", str(root)])
        self.assertEqual(code, 0, out.getvalue())

    def test_default_branch_order(self):
        root = self.repo(default="main")
        self.assertEqual(gate.default_branch(root), "main")
        write_tree(root, {".keel/project.json": json.dumps({"default_branch": "develop"})})
        self.assertEqual(gate.default_branch(root), "main")  # the working tree is never trusted
        git(root, "checkout", "-q", "main")
        self.commit(root, "configure the default branch")
        git(root, "checkout", "-q", BRANCH)
        self.assertEqual(gate.default_branch(root), "develop")
        head = git(root, "rev-parse", "HEAD")
        git(root, "update-ref", "refs/remotes/origin/trunk", head)
        git(root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        self.assertEqual(gate.default_branch(root), "trunk")


    def test_custom_default_branch_without_origin_head(self):
        # Final review I3: `git init -b trunk` with no origin/HEAD must not fall back to master.
        root = self.repo(name="trunk-repo", default="trunk", default_branch="trunk")
        self.assertEqual(gate.default_branch(root), "trunk")
        root = self.repo(name="trunk-unset", default="trunk")
        self.assertEqual(gate.default_branch(root), "master")  # unrecorded and unguessable: unchanged

    def test_branch_naming_itself_default_is_not_trusted(self):
        root = self.repo(name="self-named", default="trunk", default_branch="trunk")
        write_tree(root, {".keel/project.json": json.dumps({"app_name": "orders", "default_branch": BRANCH})})
        self.commit(root, "claim default")
        self.assertEqual(gate.default_branch(root), "trunk")


class CliTests(GateTest):
    def keel(self, *argv, env=None):
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.dict(os.environ, env or {}):
            code = keel_scaffold.main(list(argv))
        return code, out.getvalue()

    def test_lane_review_override_and_gate(self):
        root = self.repo()
        write_tree(root, {CODE_FILE: "class Tidy {}\n"})
        sha = self.commit(root, "refactor")
        self.assertEqual(self.keel("lane", "set", "no-behaviour-change", "--root", str(root))[0], 0)
        for reviewer in ("code", "stack"):
            code, out = self.keel("review", "record", "--reviewer", reviewer, "--verdict", "approve", "--sha", sha,
                                  "--root", str(root))
            self.assertEqual(code, 0, out)
        self.commit(root, "evidence")
        write_tree(root, {CODE_FILE: "class Tidy { int late; }\n"})
        self.commit(root, "late")
        code, out = self.keel("gate", "--root", str(root))
        self.assertEqual(code, 1)
        self.assertIn("post-review", out)
        code, out = self.keel("override", "post-review", "typo fix after review", "--root", str(root))
        self.assertEqual(code, 0, out)
        code, out = self.keel("override", "coverage", "nope", "--root", str(root))
        self.assertEqual(code, 1)
        self.assertIn("ERROR", out)
        code, out = self.keel("gate", "--root", str(root))
        self.assertEqual(code, 0, out)

    def test_cli_default_tip_and_none_base(self):
        root = self.build("small-change", missing=("post-review",))
        git(root, "checkout", "-q", "main")
        before = git(root, "rev-parse", "HEAD")
        git(root, "merge", "-q", "--no-ff", "--no-edit", BRANCH)
        git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
        code, out = self.keel("gate", "--root", str(root), "--base", before, "--default-tip", before,
                              "--branch", "main")
        self.assertEqual(code, 1)
        self.assertIn("post-review", out)
        code, out = self.keel("gate", "--root", str(root), "--base", "none", "--branch", "main")
        self.assertEqual(code, 1)
        self.assertIn("no base commit", out)

    def test_ci_reads_branch_and_author_from_environment(self):
        root = self.build("no-behaviour-change")
        git(root, "checkout", "-q", "--detach")
        env = {"GITHUB_HEAD_REF": BRANCH, "GITHUB_REF_NAME": "1/merge", "GITHUB_ACTOR": "someone"}
        code, out = self.keel("gate", "--ci", "--root", str(root), env=env)
        self.assertEqual(code, 0, out)
        env = {"GITHUB_HEAD_REF": "", "GITHUB_REF_NAME": "dependabot/x", "GITHUB_ACTOR": "dependabot[bot]"}
        code, out = self.keel("gate", "--ci", "--root", str(root), env=env)
        self.assertEqual(code, 0, out)
        env["GITHUB_ACTOR"] = "someone"
        code, out = self.keel("gate", "--ci", "--root", str(root), env=env)
        self.assertEqual(code, 1)
        self.assertIn("no Keel evidence for dependabot/x", out)


if __name__ == "__main__":
    unittest.main()
