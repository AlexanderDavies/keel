import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "plugins" / "keel-core" / "lib"))
sys.path.insert(0, str(HERE))

import keel_specs as specs  # noqa: E402
from test_specs import (CAP, CHANGE, JAVA_TEST, PLAN, TempDirTest, errors, git, messages,  # noqa: E402
                        plan_text, write_tree)

TEST_FILE = "server/src/test/java/x/CancelTest.java"
TEST_SRC = "class CancelTest {\n" + JAVA_TEST + "}\n"
WORKFLOW = HERE.parent / "plugins/keel-core/assets/project/.github/workflows/keel.yml"
ARCHIVED = "2026-01-02-change"


class CiTests(TempDirTest):
    def repo(self, branch="main", with_test=True):
        root = self.tree(extra={TEST_FILE: TEST_SRC} if with_test else {})
        git(root, "init", "-q", "-b", branch)
        git(root, "config", "user.email", "test@example.com")
        git(root, "config", "user.name", "Test")
        return root

    def commit(self, root, message="change"):
        git(root, "add", "-A")
        git(root, "commit", "-qm", message)
        return git(root, "rev-parse", "HEAD")

    def run_ci(self, root, base, head=None):
        return errors(specs.ci(root, base, head or git(root, "rev-parse", "HEAD")))

    def test_clean_pr_passes(self):
        root = self.repo()
        base = self.commit(root)
        git(root, "checkout", "-q", "-b", "feature")
        write_tree(root, {"README.md": "hi\n"})
        self.commit(root)
        self.assertEqual(self.run_ci(root, base), [])

    def test_archived_change_without_test_fails(self):
        root = self.repo()
        base = self.commit(root)
        git(root, "checkout", "-q", "-b", "feature")
        specs.archive(root, ARCHIVED)
        (root / TEST_FILE).unlink()
        self.commit(root)
        self.assertIn("cancel-pending", messages(self.run_ci(root, base)))

    def test_archived_change_with_test_passes(self):
        root = self.repo()
        base = self.commit(root)
        git(root, "checkout", "-q", "-b", "feature")
        specs.archive(root, ARCHIVED)
        self.commit(root)
        self.assertEqual(self.run_ci(root, base), [])

    def test_gitkeep_is_not_a_change(self):
        root = self.repo()
        base = self.commit(root)
        write_tree(root, {"docs/specs/changes/archive/.gitkeep": ""})
        self.commit(root)
        self.assertEqual(self.run_ci(root, base), [])

    def test_master_default_branch(self):
        root = self.repo(branch="master")
        self.commit(root)
        git(root, "checkout", "-q", "-b", "feature")
        write_tree(root, {"README.md": "hi\n"})
        self.commit(root)
        base = git(root, "merge-base", "HEAD", "master")
        self.assertEqual(self.run_ci(root, base), [])
        self.assertNotIn("origin/main", WORKFLOW.read_text())

    def test_push_to_default_checks_pushed_range(self):
        root = self.repo()
        before = self.commit(root)
        write_tree(root, {CAP: (root / CAP).read_text() + "\n### Requirement: Refund order\n"
                                "The system SHALL refund.\n\n#### Scenario: Refund paid\n"
                                "- **WHEN** paid\n- **THEN** refunded\n"})
        self.commit(root, "small change")
        write_tree(root, {"README.md": "hi\n"})
        self.commit(root, "unrelated")
        self.assertIn("refund-paid", messages(self.run_ci(root, before)))
        self.assertEqual(self.run_ci(root, git(root, "rev-parse", "HEAD")), [])

    def test_first_push_none_base(self):
        root = self.repo(with_test=False)
        self.commit(root)
        self.assertIn("cancel-pending", messages(self.run_ci(root, None)))
        write_tree(root, {TEST_FILE: TEST_SRC})
        self.commit(root)
        self.assertEqual(self.run_ci(root, None), [])

    def test_first_push_checks_pins_of_active_plans(self):
        root = self.repo()
        sha = self.commit(root)
        write_tree(root, {PLAN: plan_text(sha)})
        write_tree(root, {CAP: (root / CAP).read_text() + "\n"})
        self.commit(root)
        self.assertIn("changed since", messages(self.run_ci(root, None)))

    def test_no_specs_directory_is_an_error(self):
        root = Path(self._tmp.name) / "empty"
        root.mkdir()
        self.assertIn("docs/specs", messages(self.run_ci(root, None, "HEAD")))

    def test_cli_accepts_none_base(self):
        root = self.repo()
        self.commit(root)
        self.assertEqual(specs.main(["--root", str(root), "ci", "--base", "none", "--head", "HEAD"]), 0)


class WorkflowTests(unittest.TestCase):
    def test_workflow_calls_keel_specs_ci(self):
        text = WORKFLOW.read_text()
        for needle in ("keel-specs ci --base", "default_branch", "github.event.before", "# keel:begin components"):
            self.assertIn(needle, text)
        self.assertNotIn("grep -vx", text)


class GateStepTests(TempDirTest):
    def test_workflow_runs_keel_gate(self):
        text = WORKFLOW.read_text()
        specs_job = text[text.index("# keel:begin specs-job"):text.index("# keel:end specs-job")]
        self.assertIn("keel gate --ci", specs_job)
        self.assertLess(specs_job.index("keel-specs ci"), specs_job.index("keel gate --ci"))
        self.assertIn("${{ github.event.pull_request.user.login }}", specs_job)
        self.assertIn("${{ steps.refs.outputs.base }}", specs_job)
        self.assertIn("${{ steps.refs.outputs.merged_pr }}", specs_job)
        self.assertIn("pull-requests: read", specs_job)
        script = refs_script("id: gate")
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        fake = bin_dir / "keel"
        fake.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$KEEL_ARGS"\n')
        fake.chmod(0o755)
        args_file = self.tmp / "args"
        cases = (
            ({"EVENT": "pull_request", "BASE": "pr1", "PR_AUTHOR": "alice", "REF_NAME": "7/merge"},
             ["--base", "pr1", "--default-tip", "pr1", "--author", "alice"]),
            ({"EVENT": "push", "BASE": "before1", "REF_NAME": "main"},
             ["--base", "before1", "--default-tip", "before1"]),
            ({"EVENT": "push", "BASE": "unknown", "REF_NAME": "main"}, ["--base", "unknown"]),
            ({"EVENT": "push", "BASE": "mb1", "REF_NAME": "feature/x"},
             ["--base", "mb1", "--default-tip", "origin/main"]),
        )
        for bash in BASHES:
            for env, expected in cases:
                with self.subTest(bash=bash, env=env):
                    full = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "KEEL_ARGS": str(args_file),
                            "GITHUB_SHA": "head1", "DEFAULT_BRANCH": "main", "PR_AUTHOR": "", "MERGED_PR": "",
                            **env}
                    done = subprocess.run([bash, "-e", "-c", script], env=full, capture_output=True, text=True)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    args = args_file.read_text().split("\n")[:-1]
                    self.assertEqual(args[:2], ["gate", "--ci"])
                    self.assertEqual(args[args.index("--head") + 1], "head1")
                    for flag, value in zip(expected[::2], expected[1::2]):
                        self.assertEqual(args[args.index(flag) + 1], value, args)
                    if env["EVENT"] == "push":
                        self.assertNotIn("--author", args)
                with self.subTest(bash=bash, merged_pr="7"):
                    if args_file.exists():
                        args_file.unlink()
                    full.update(EVENT="push", BASE="abc", REF_NAME="main", MERGED_PR="7")
                    done = subprocess.run([bash, "-e", "-c", script], env=full, capture_output=True, text=True)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    self.assertIn("::notice::merged via PR #7; its PR check is the gate", done.stdout)
                    self.assertFalse(args_file.exists(), "keel gate must not run for a merged PR's push")
                    full["MERGED_PR"] = ""
                with self.subTest(bash=bash, base="none"):
                    if args_file.exists():
                        args_file.unlink()
                    full.update(EVENT="push", BASE="none", REF_NAME="main")
                    done = subprocess.run([bash, "-e", "-c", script], env=full, capture_output=True, text=True)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    self.assertIn("::warning::first push — keel gate starts with the next change", done.stdout)
                    self.assertFalse(args_file.exists(), "keel gate must not run on a first push")

    def test_specs_step_runs_unknown_base_as_none(self):
        lines = WORKFLOW.read_text().splitlines()
        start = next(i for i, l in enumerate(lines) if "Spec gates" in l)
        step = "\n".join(lines[start:start + 12])
        script = refs_script("id: specs")
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        (bin_dir / "keel-specs").write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$KEEL_ARGS"\n')
        (bin_dir / "keel-specs").chmod(0o755)
        args_file = self.tmp / "args"
        for bash in BASHES:
            for base, expected in (("unknown", "none"), ("none", "none"), ("abc", "abc")):
                with self.subTest(bash=bash, base=base):
                    full = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "KEEL_ARGS": str(args_file),
                            "GITHUB_SHA": "head1", "BASE": base}
                    done = subprocess.run([bash, "-e", "-c", script], env=full, capture_output=True, text=True)
                    self.assertEqual(done.returncode, 0, done.stderr + step)
                    args = args_file.read_text().split("\n")[:-1]
                    self.assertEqual(args[:3], ["ci", "--base", expected])


def refs_script(marker="id: refs"):
    """The `run:` text of the workflow's `refs` step (or the step holding `marker`), dedented."""
    lines = WORKFLOW.read_text().splitlines()
    start = next(i for i, l in enumerate(lines) if l.strip() == marker)
    run = next(i for i in range(start, len(lines)) if lines[i].strip() == "run: |")
    body = []
    for line in lines[run + 1:]:
        if line.strip() and not line.startswith(" " * 10):
            break
        body.append(line[10:])
    return "\n".join(body) + "\n"


ZEROS = "0" * 40
BASHES = [b for b in ("/bin/bash", shutil.which("bash")) if b]


class RefsStepTests(TempDirTest):
    def repo(self, default):
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        git(root, "init", "-q", "-b", default)
        git(root, "config", "user.email", "t@example.com")
        git(root, "config", "user.name", "T")
        for n in ("a", "b"):
            (root / n).write_text(n)
            git(root, "add", "-A")
            git(root, "commit", "-qm", n)
        git(root, "update-ref", f"refs/remotes/origin/{default}", "HEAD~1")
        return root

    def fake_curl(self, body=None, code=0):
        """A `curl` on PATH that prints `body` and exits `code`, logging its arguments."""
        bin_dir = Path(tempfile.mkdtemp(dir=self.tmp))
        (bin_dir / "body").write_text(body or "")
        curl = bin_dir / "curl"
        curl.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > "{bin_dir}/args"\ncat "{bin_dir}/body"\nexit {code}\n')
        curl.chmod(0o755)
        return bin_dir

    def resolve(self, root, bash, curl=None, **env):
        out = self.tmp / "out"
        out.write_text("")
        curl = curl or self.fake_curl(code=22)  # never the network
        full = {**os.environ, "GITHUB_OUTPUT": str(out), "EVENT": "push", "DEFAULT_BRANCH": "main",
                "REF_NAME": "main", "PR_BASE": "", "PUSH_BEFORE": "", "GITHUB_REPOSITORY": "o/r",
                "GITHUB_SHA": git(root, "rev-parse", "HEAD"), "GITHUB_TOKEN": "t0ken",
                "PATH": f"{curl}:{os.environ['PATH']}", **env}
        done = subprocess.run([bash, "-e", "-c", refs_script()], cwd=root, env=full, capture_output=True, text=True)
        return done, out.read_text().strip()

    def each_bash(self, check):
        for bash in BASHES:
            with self.subTest(bash=bash):
                check(bash)

    def test_pull_request_uses_pr_base(self):
        def check(bash):
            _, out = self.resolve(self.repo("main"), bash, EVENT="pull_request", PR_BASE="abc123", REF_NAME="7/merge")
            self.assertEqual(out, "base=abc123")
        self.each_bash(check)

    def test_push_to_default_uses_before(self):
        def check(bash):
            root = self.repo("main")
            before = git(root, "rev-parse", "HEAD~1")
            self.assertEqual(self.resolve(root, bash, PUSH_BEFORE=before)[1], f"base={before}")
        self.each_bash(check)

    def test_all_zero_before_is_none(self):
        def check(bash):
            done, out = self.resolve(self.repo("main"), bash, PUSH_BEFORE=ZEROS)
            self.assertEqual((done.returncode, out), (0, "base=none"))
            self.assertNotIn("::warning::", done.stdout)
        self.each_bash(check)

    def test_unknown_before_is_a_force_push(self):
        def check(bash):
            done, out = self.resolve(self.repo("main"), bash, PUSH_BEFORE="1" * 40)
            self.assertEqual((done.returncode, out), (0, "base=unknown"))
            self.assertIn("::warning::", done.stdout)
            self.assertIn("force-push", done.stdout)
        self.each_bash(check)

    def merged_pr_body(self, root, sha=None, merged=True, base="main"):
        sha = sha or git(root, "rev-parse", "HEAD")
        return json.dumps([{"number": 3, "merged_at": None, "merge_commit_sha": sha, "base": {"ref": "main"}},
                           {"number": 7, "merged_at": "2026-11-24T10:00:00Z" if merged else None,
                            "merge_commit_sha": sha, "base": {"ref": base}}])

    def test_push_merged_via_pr_is_marked(self):
        def check(bash):
            root = self.repo("main")
            before = git(root, "rev-parse", "HEAD~1")
            curl = self.fake_curl(self.merged_pr_body(root))
            done, out = self.resolve(root, bash, curl=curl, PUSH_BEFORE=before)
            self.assertEqual((done.returncode, sorted(out.splitlines())), (0, [f"base={before}", "merged_pr=7"]), done.stderr)
            args = (curl / "args").read_text()
            self.assertIn("repos/o/r/commits/" + git(root, "rev-parse", "HEAD") + "/pulls", args)
            self.assertIn("Authorization: Bearer t0ken", args)
            self.assertIn("Accept: application/vnd.github+json", args)
        self.each_bash(check)

    def test_push_without_merged_pr_runs_the_gate(self):
        def check(bash):
            root = self.repo("main")
            before = git(root, "rev-parse", "HEAD~1")
            for body in ("[]", self.merged_pr_body(root, merged=False), self.merged_pr_body(root, sha="f" * 40),
                         "not json", self.merged_pr_body(root, base="release")):
                with self.subTest(body=body):
                    done, out = self.resolve(root, bash, curl=self.fake_curl(body), PUSH_BEFORE=before)
                    self.assertEqual((done.returncode, out), (0, f"base={before}"), done.stderr)
        self.each_bash(check)

    def test_pr_query_failure_runs_the_gate(self):
        def check(bash):
            root = self.repo("main")
            before = git(root, "rev-parse", "HEAD~1")
            done, out = self.resolve(root, bash, curl=self.fake_curl(self.merged_pr_body(root), code=22),
                                     PUSH_BEFORE=before)
            self.assertEqual((done.returncode, out), (0, f"base={before}"))
            done, out = self.resolve(root, bash, curl=self.fake_curl(self.merged_pr_body(root)), PUSH_BEFORE=before,
                                     GITHUB_TOKEN="")
            self.assertEqual((done.returncode, out), (0, f"base={before}"))
        self.each_bash(check)

    def test_feature_branch_uses_merge_base_with_default(self):
        def check(bash):
            root = self.repo("main")
            git(root, "checkout", "-q", "-b", "feature")
            expected = git(root, "rev-parse", "HEAD~1")
            self.assertEqual(self.resolve(root, bash, REF_NAME="feature")[1], f"base={expected}")
        self.each_bash(check)

    def test_master_as_default_branch(self):
        def check(bash):
            root = self.repo("master")
            git(root, "checkout", "-q", "-b", "feature")
            expected = git(root, "rev-parse", "HEAD~1")
            self.assertEqual(self.resolve(root, bash, REF_NAME="feature", DEFAULT_BRANCH="master")[1],
                             f"base={expected}")
            self.assertEqual(self.resolve(root, bash, REF_NAME="master", DEFAULT_BRANCH="master",
                                          PUSH_BEFORE=expected)[1], f"base={expected}")
        self.each_bash(check)

    def test_missing_origin_default_fails_the_step(self):
        def check(bash):
            root = self.repo("main")
            git(root, "update-ref", "-d", "refs/remotes/origin/main")
            done, out = self.resolve(root, bash, REF_NAME="feature")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("origin/main", done.stdout + done.stderr)
            self.assertEqual(out, "")
        self.each_bash(check)


if __name__ == "__main__":
    unittest.main()
