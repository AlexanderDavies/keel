"""The lane skills' fixed step lists match keel_gate.LANES, and carry the required content."""
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / "plugins" / "keel-core"
sys.path.insert(0, str(CORE / "lib"))
sys.path.insert(0, str(HERE))

import keel_gate  # noqa: E402
import keel_scaffold  # noqa: E402
import keel_specs as specs  # noqa: E402
from test_gate import (BRANCH, CAP, CHANGE_DIR, CHANGE_NAME, CODE_FILE, JAVA_TEST, PLAN, REFUND, REFUND_TEST,  # noqa: E402
                       TEST_FILE, VALID_CAPABILITY, ADD_CANCEL_DELTA, VALID_DESIGN, GateTest, git, plan_text, write_tree)

LANE_SKILLS = {"feature": "change-spec", "small-change": "small-change", "no-behaviour-change": "no-behaviour-change"}


def skill_text(name):
    return (CORE / "skills" / name / "SKILL.md").read_text()


def flat(text):
    return " ".join(text.split())


def steps_section(text):
    match = re.search(r"^## Steps\n(.*?)(?=^## |\Z)", text, re.DOTALL | re.MULTILINE)
    return match.group(1) if match else None


def step_ids(text):
    section = steps_section(text)
    return re.findall(r"^\d+\. `([a-z-]+)`", section or "", re.MULTILINE)


class LaneSkillTests(unittest.TestCase):
    def test_skill_steps_match_lanes(self):
        for lane, name in LANE_SKILLS.items():
            self.assertEqual(step_ids(skill_text(name)), keel_gate.LANES[lane], name)

    def test_no_behaviour_change_skill_exists(self):
        text = skill_text("no-behaviour-change")
        self.assertRegex(text, r"(?m)^name: no-behaviour-change$")
        self.assertRegex(text, r"(?m)^description: Use when ")
        for needle in ("failing regression test", "green before and after", "code review", "stack review"):
            self.assertIn(needle, flat(text))
        self.assertNotIn("spec-reviewer", text)

    def test_every_lane_skill_starts_the_lane_properly(self):
        for name in LANE_SKILLS.values():
            text = skill_text(name)
            for needle in ("AskUserQuestion", "keel lane set", "keel preference get isolation",
                           "keel preference set isolation", "moving up", "moving down", "! keel override", "! keel lane set",
                           "Never run either yourself"):
                self.assertIn(needle, flat(text), f"{name}: {needle}")

    def test_lane_skills_checkpoint_before_commit_and_pass_paths_as_description(self):
        for name in (*LANE_SKILLS.values(), "definition-of-done"):
            text = skill_text(name)
            self.assertIn("keel checkpoint", text, name)
            self.assertIn("DESCRIPTION", text, name)
            self.assertIn("keel review record", text, name)

    def test_dod_commits_and_archives_after_review(self):
        text = skill_text("definition-of-done")
        ids = step_ids(text)
        self.assertEqual(ids, ["checks", "review-loop", "ledger", "commit", "memory", "archive", "gate", "finish"])
        self.assertLess(ids.index("review-loop"), ids.index("archive"))
        self.assertGreaterEqual(text.count("git commit"), 2)
        self.assertIn("keel review record", text)
        for needle in ("keel-specs archive", "Ruling:", "keel gate", "superpowers:finishing-a-development-branch",
                       "5 rounds", ".keel/memory/current/", "records again at the new head SHA", "checkpoint, then commit",
                       "higher tier"):
            self.assertIn(needle, flat(text), needle)

    def test_lane_start_creates_the_branch_before_recording_the_lane(self):
        for name in LANE_SKILLS.values():
            text = skill_text(name)
            self.assertLess(text.index("git checkout -b"), text.index("keel lane set"), name)

    def test_small_change_has_one_review_loop_in_definition_of_done(self):
        text = flat(skill_text("small-change"))
        self.assertIn("do not run reviewers from this skill", text)
        self.assertIn("/keel-core:definition-of-done", text)

    def test_change_spec_runs_builder_check(self):
        text = skill_text("change-spec")
        for needle in ("builder-check-prompt.md", "design.md", "answered already", "minor", "theirs"):
            self.assertIn(needle, flat(text), needle)
        build = text.index("builder-check-prompt.md")
        self.assertLess(build, text.index("approval"))

    def test_small_change_commits_before_review(self):
        ids = step_ids(skill_text("small-change"))
        self.assertLess(ids.index("commit"), ids.index("review"))

    def test_plan_inputs_names_stack_implementer_and_rules(self):
        text = skill_text("plan-inputs")
        for needle in ("in place of `general-purpose`", "Global Constraints", "every path forward is a guess"):
            self.assertIn(needle, flat(text), needle)

    def test_dod_combines_stack_reviewers(self):
        dod = flat(skill_text("definition-of-done"))
        for needle in ("keel-postgres:reviewer", "keel-spring-boot:reviewer", "only when every"):
            self.assertIn(needle, dod, needle)
        self.assertIn("record `stack` as `approve`", dod)
        self.assertIn("has no reviewer", dod)
        plan = flat(skill_text("plan-inputs"))
        self.assertIn("an unwired database goes to the default implementer", plan)
        self.assertIn("`keel-postgres` skills named in the brief", plan)

    def test_no_behaviour_change_combines_stack_reviewers(self):
        lane = flat(skill_text("no-behaviour-change"))
        for needle in ("keel-postgres:reviewer", "keel-spring-boot:reviewer", "only when every",
                       "record `stack` as `approve`", "has no reviewer", "folder -> plugin in `.keel/project.json`"):
            self.assertIn(needle, lane, needle)
        self.assertNotIn("`server/` -> `keel-spring-boot:reviewer`", lane)
        for name in ("no-behaviour-change", "small-change"):
            text = flat(skill_text(name))
            self.assertNotIn("load automatically", text, name)
            self.assertIn("lists the stack skills to load", text, name)

    def test_verdict_maps_ready_to_merge_onto_the_recorded_values(self):
        # Reviewers end with "Ready to merge? Yes | No | With fixes"; `keel review record` takes approve|changes.
        for name in ("definition-of-done", "no-behaviour-change"):
            text = flat(skill_text(name))
            self.assertIn("`<verdict>` (`approve` when the report's **Ready to merge?** is Yes, `changes` when it is No "
                          "or With fixes)", text, name)
            self.assertIn("otherwise `changes`", text, name)
            self.assertNotIn("first non-approve verdict", text, name)
        out = subprocess.run([sys.executable, str(CORE / "bin" / "keel"), "review", "record", "--help"],
                             capture_output=True, text=True, check=True).stdout
        self.assertIn("Ready to merge", flat(out))

    def test_small_change_sets_the_spec_header_to_its_branch(self):
        text = flat(skill_text("small-change"))
        self.assertIn("set the spec's `**Last changed by:**` line to `<branch>`", text)

    def test_no_vendor_model_names(self):
        for name in (*LANE_SKILLS.values(), "definition-of-done", "plan-inputs"):
            self.assertIsNone(re.search(r"\b(opus|sonnet|haiku)\b", skill_text(name), re.I), name)


FENCE = re.compile(r"^[ \t]*```bash([^\n]*)\n(.*?)^[ \t]*```[ \t]*$", re.DOTALL | re.MULTILINE)
STEP_ITEM = re.compile(r"^(\d+)\. `([a-z-]+)`", re.MULTILINE)
DELEGATES = {"feature": "review", "small-change": "review"}   # from this lane step on, definition-of-done carries the commands
BIN = CORE / "bin"
BASE_ENV = {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "T",
            "GIT_COMMITTER_EMAIL": "t@example.com"}


def commands(skill, lane, until=None):
    """Fenced bash blocks of a skill, in document order, as (step id or None, tags, command line). Lane start blocks
    have no step; blocks tagged with another lane are left out; stops at the step id `until`."""
    text = skill_text(skill)
    text = text[text.index("## Lane start"):] if "## Lane start" in text else text[text.index("## Steps"):]
    found, step = [], None
    marks = [(m.start(), m.group(2)) for m in STEP_ITEM.finditer(text)]
    for block in FENCE.finditer(text):
        before = [name for at, name in marks if at < block.start()]
        step = before[-1] if before else None
        if until and step == until:
            break
        tags = block.group(1).split()
        if {"feature", "small-change", "no-behaviour-change"} & set(tags) and lane not in tags:
            continue
        for line in block.group(2).splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                found.append((step, tuple(tags), line))
    return found


def lane_commands(lane):
    name = LANE_SKILLS[lane]
    if lane not in DELEGATES:
        return [("lane", *c) for c in commands(name, lane)]
    own = commands(name, lane, until=DELEGATES[lane])
    return [("lane", *c) for c in own] + [("dod", *c) for c in commands("definition-of-done", lane)]


class WalkthroughTests(GateTest):
    """Execute each lane's fenced commands, in the order the skills give them, in a real repository, interleaved
    only with the work an agent does between them; `keel gate` is the verdict."""

    def setUp(self):
        super().setUp()
        self.n = getattr(WalkthroughTests, "n", 0) + 1
        WalkthroughTests.n = self.n

    def shell(self, root, command):
        env = dict(os.environ, **BASE_ENV, PATH=f"{BIN}:{os.environ['PATH']}")
        return subprocess.run(command, shell=True, cwd=root, env=env, text=True, capture_output=True)

    def substitutions(self, root, lane, command):
        sha = git(root, "rev-parse", "HEAD")
        branch = git(root, "rev-parse", "--abbrev-ref", "HEAD")
        base = subprocess.run(["git", "merge-base", "HEAD", "main"], cwd=root, text=True, capture_output=True).stdout.strip()
        values = {"<branch>": "feature/cancel", "<change>": CHANGE_NAME, "<plan>": PLAN, "<base>": base or "HEAD",
                  "<default-branch>": "main", "<sha>": sha, "<verdict>": "approve", "<isolation>": "branch",
                  "<component-check>": "true", "<branch-slug>": keel_scaffold.branch_slug(branch if branch != "main" else "feature/cancel"),
                  "<phase>": "x", "<step>": "x", "<next>": "x", "<note>": "x"}
        for key, value in values.items():
            command = command.replace(key, value)
        return command

    def expand(self, lane, entries):
        out = []
        for entry in entries:
            if "<reviewer>" in entry[3]:
                out += [entry[:3] + (entry[3].replace("<reviewer>", r),) for r in keel_gate.REVIEWERS[lane]]
            else:
                out.append(entry)
        return out

    # The work an agent does between commands, fired once, before the first command at or after the lane step.
    def work(self, lane):
        def write(files):
            return lambda root: write_tree(root, files)

        def plan(root):
            write_tree(root, {PLAN: plan_text(git(root, "rev-parse", "HEAD"), paths=(CAP, CHANGE_DIR + "/design.md"),
                                              change=CHANGE_DIR + "/")})
        spec = {CHANGE_DIR + "/design.md": VALID_DESIGN, CHANGE_DIR + "/specs/orders/spec.md": ADD_CANCEL_DELTA}
        code = {CODE_FILE: "class Cancel {}\n", TEST_FILE: "class CancelTest {\n" + JAVA_TEST + "}\n"}
        if lane == "feature":
            return [("spec", write(spec)), ("plan", plan), ("build", write(code))]
        if lane == "small-change":
            return [("spec", write({CAP: VALID_CAPABILITY + REFUND})),
                    ("test-first", write({CODE_FILE: "class Refund {}\n", TEST_FILE: "class RefundTest {\n" + REFUND_TEST + "}\n"}))]
        return [("build", write({CODE_FILE: "class Tidy {}\n"}))]

    def run_lane(self, lane, mutate=None, tolerate=False):
        """Run the extracted sequence; returns (gate result or None, commands that failed)."""
        self.n += 1
        root = self.repo(f"repo{self.n}")
        git(root, "checkout", "-q", "main")
        git(root, "branch", "-q", "-D", BRANCH)
        order = keel_gate.LANES[lane]
        entries = self.expand(lane, lane_commands(lane))
        if mutate:
            entries = mutate(entries, lane)
        pending, failed, result = self.work(lane), [], None
        for i, (source, step, tags, command) in enumerate(entries):
            if "manual" in tags:
                continue
            rank = order.index(step) if source == "lane" and step in order else (len(order) if source == "dod" else -1)
            while pending and rank >= order.index(pending[0][0]):
                pending.pop(0)[1](root)
            if step == "__work__":
                command, step = command, None
            if command.startswith("git add -A") and i + 1 < len(entries) and entries[i + 1][3].startswith('git commit -m "fix'):
                write_tree(root, {CODE_FILE: "class Fixed { int fix; }\n"})
            if command.startswith("WRITE "):
                write_tree(root, {command[6:]: "# changed\n"})
                continue
            done = self.shell(root, self.substitutions(root, lane, command))
            if command == "keel gate":
                result = done
                status = self.shell(root, "git status --porcelain").stdout
                if not done.returncode and status.strip():
                    failed.append(("a clean tree after a passing keel gate", status))
            elif done.returncode and "if-changed" not in tags:
                failed.append((command, done.stderr + done.stdout))
        if failed and not tolerate:
            self.fail(f"{lane}: {failed}")
        return result, failed

    def test_each_lane_walkthrough_passes_the_gate(self):
        for lane in keel_gate.LANES:
            with self.subTest(lane=lane):
                result, failed = self.run_lane(lane)
                self.assertIsNotNone(result, f"{lane}: the skills run no `keel gate`")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_gate_before_the_evidence_commit_leaves_a_dirty_tree(self):
        def late_gate(entries, lane):
            gate_at = next(i for i, e in enumerate(entries) if e[3] == "keel gate")
            evidence = next(i for i, e in enumerate(entries) if "chore: review evidence" in e[3])
            moved = entries[:evidence - 2] + [entries[gate_at]] + entries[evidence - 2:gate_at] + entries[gate_at + 1:]
            return moved
        for lane in keel_gate.LANES:
            with self.subTest(lane=lane):
                result, failed = self.run_lane(lane, late_gate, tolerate=True)
                self.assertTrue(result.returncode != 0 or any("clean tree" in c for c, _ in failed), (lane, failed))

    def test_dropping_small_changes_snapshot_deletion_commit_leaves_a_dirty_tree(self):
        def drop(entries, lane):
            return [e for e in entries if "drop memory snapshot" not in e[3]]
        result, failed = self.run_lane("small-change", drop, tolerate=True)
        self.assertTrue(any("clean tree" in c for c, _ in failed), failed)

    def test_only_pinned_blocks_are_conditional_or_manual(self):
        found = set()
        for lane, skill in LANE_SKILLS.items():
            for name in (skill, "definition-of-done"):
                for step, tags, _ in commands(name, lane):
                    for tag in ("if-changed", "manual"):
                        if tag in tags:
                            found.add((tag, name, step))
        self.assertEqual(found, {("if-changed", "definition-of-done", "checks"),
                                 ("manual", "definition-of-done", "finish"),
                                 ("manual", "no-behaviour-change", "finish")})

    def test_dod_writes_the_default_branch_snapshot_before_finish(self):
        # Acceptance F7: nothing is left to commit on the default branch after the merge.
        for lane in ("feature", "small-change"):
            with self.subTest(lane=lane):
                entries = commands("definition-of-done", lane)
                manual = [c for s, tags, c in entries if "manual" in tags]
                self.assertEqual(manual, ["gh pr create --fill"])
                steps = [s for s, tags, c in entries if c.startswith("keel checkpoint --for-branch <default-branch>")]
                self.assertEqual(steps, ["memory"])
        self.assertEqual(len(re.findall(r"```bash manual", skill_text("definition-of-done"))), 1)

    def test_delegated_steps_carry_no_commands_of_their_own(self):
        for lane, step in DELEGATES.items():
            order = keel_gate.LANES[lane]
            later = [c for c in commands(LANE_SKILLS[lane], lane) if c[0] in order[order.index(step):]]
            self.assertEqual(later, [], lane)

    def test_lane_set_before_branching_fails_at_the_gate(self):
        def move(entries, lane):
            setter = next(e for e in entries if e[3].startswith("keel lane set"))
            branch = next(i for i, e in enumerate(entries) if e[3].startswith("git checkout -b"))
            rest = [e for e in entries if e is not setter]
            return rest[:branch] + [setter] + rest[branch:]
        for lane in keel_gate.LANES:
            with self.subTest(lane=lane):
                result, failed = self.run_lane(lane, move, tolerate=True)
                self.assertTrue(any("keel review record" in c for c, _ in failed), "recording should have failed")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("no Keel evidence", result.stdout + result.stderr)

    def test_contract_edited_after_review_fails_at_the_gate(self):
        def edit(entries, lane):
            last = max(i for i, e in enumerate(entries) if "keel review record" in e[3])
            return entries[:last + 1] + [("dod", "review-loop", (), "WRITE docs/contracts/orders-x.md")] + entries[last + 1:]
        for lane in keel_gate.LANES:
            with self.subTest(lane=lane):
                result, failed = self.run_lane(lane, edit)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("post-review", result.stdout + result.stderr)

    def test_one_reviewer_not_rerecording_after_a_fix_fails_at_the_gate(self):
        def drop(entries, lane):
            victim = keel_gate.REVIEWERS[lane][-1]
            records = [i for i, e in enumerate(entries) if f"--reviewer {victim} " in e[3]]
            self.assertEqual(len(records), 2, "the skills should record each reviewer before and after the fix")
            return [e for i, e in enumerate(entries) if i != records[1]]
        for lane in keel_gate.LANES:
            with self.subTest(lane=lane):
                result, failed = self.run_lane(lane, drop)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("post-review", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
