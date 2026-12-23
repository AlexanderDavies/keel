"""Docs reference only real skills/agents and links that resolve."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "keel-core" / "lib"))
import keel_gate  # noqa: E402  LANES, GATED: the source of truth the docs must match
GUIDES = ROOT / "docs" / "guides"
DOCS = [ROOT / "README.md", *sorted(GUIDES.glob("*.md")), *sorted((ROOT / "plugins").glob("*/README.md"))]


def known_names():
    names = set()
    for plugin in (ROOT / "plugins").iterdir():
        names |= {f"{plugin.name}:{p.parent.name}" for p in plugin.glob("skills/*/SKILL.md")}
        names |= {f"{plugin.name}:{p.stem}" for p in plugin.glob("agents/*.md")}
    return names


# The iOS architecture guide's own rules, carried word for word (tests/test_ios_guide.py): they tell the project to
# scan, they don't claim Keel scans, so test_no_overclaims skips exactly these lines.
GUIDE_RULES = {
    "plugins/keel-ios/skills/auth-and-security/SKILL.md": [
        "SDK versions pinned (tags + checksums); CI dependency and secret scanning; review SDK privacy manifests (§20.4)."],
    "plugins/keel-ios/skills/tooling-and-release/SKILL.md": [
        "lint → build → test → coverage → dependency/secret scan; green before review."],
}


class DocsTests(unittest.TestCase):
    def test_guides_exist(self):
        for name in ("getting-started", "workflow", "adding-a-component", "releasing-and-upgrading"):
            self.assertTrue((GUIDES / f"{name}.md").exists(), name)

    def test_docs_reference_only_existing_skills(self):
        names = known_names()
        for doc in DOCS:
            for ref in re.findall(r"(keel-[a-z-]+:[a-z-]+)", doc.read_text()):
                self.assertIn(ref, names, f"{doc.name}: {ref}")

    def test_docs_relative_links_resolve(self):
        for doc in DOCS:
            for link in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", doc.read_text()):
                if re.match(r"^[a-z]+:", link):
                    continue
                self.assertTrue((doc.parent / link).exists(), f"{doc.name}: {link}")

    def test_readme_links_every_guide(self):
        readme = (ROOT / "README.md").read_text()
        for guide in GUIDES.glob("*.md"):
            self.assertIn(f"docs/guides/{guide.name}", readme)

    # ---- lanes and enforcement (the docs must say exactly what the code enforces)

    def _workflow(self):
        return (GUIDES / "workflow.md").read_text()

    def _section(self, text, heading, level):
        """The text under `heading` up to the next heading of the same or a higher level."""
        mark = "#" * level
        match = re.search(rf"^{mark} {re.escape(heading)}\s*$(.*?)(?=^#{{1,{level}}} |\Z)", text, re.M | re.S)
        self.assertIsNotNone(match, f"workflow.md has no '{mark} {heading}' section")
        return match.group(1)

    def test_workflow_lanes_match_gate(self):
        lanes = self._section(self._workflow(), "Lanes", 2)
        for lane, steps in keel_gate.LANES.items():
            body = self._section(lanes, lane, 3)
            for part in ("When to use", "Steps", "Gates", "How to override"):
                self.assertIn(f"**{part}**", body, f"{lane}: missing {part}")
            listed = body.split("**Steps**", 1)[1].split("**Gates**", 1)[0]
            self.assertEqual(re.findall(r"^\d+\. `([a-z-]+)`", listed, re.M), steps, f"{lane}: Steps")
        rows = [[c.strip().strip("`") for c in line.strip().strip("|").split("|")]
                for line in self._section(self._workflow(), "What is enforced", 2).splitlines()
                if line.startswith("|") and not re.match(r"^\|[\s:|-]+\|$", line)]
        self.assertEqual(rows[0], ["Lane", "Step", "Enforced by"])
        for lane, gated in keel_gate.GATED.items():
            by_gate = [step for row_lane, step, how in rows[1:] if row_lane == lane and "keel gate" in how]
            self.assertEqual(by_gate, gated, f"{lane}: rows enforced by `keel gate`")
            self.assertEqual([s for l, s, _ in rows[1:] if l == lane and s in keel_gate.LANES[lane]],
                             keel_gate.LANES[lane], f"{lane}: every lane step has a row, in order")

    def test_finish_and_fix_rows_do_not_overclaim(self):
        table = self._section(self._workflow(), "What is enforced", 2)
        for line in table.splitlines():
            if line.startswith("|") and ("| finish |" in line or "| fix |" in line):
                self.assertNotIn("until the gate passes", line)
                self.assertNotIn("re-record", line)

    def test_no_overclaims(self):
        phrases = ("Guaranteed", "secret scan", "dependency scan", "TDD gaps", "plan-reviewer")
        files = [ROOT / "README.md", *GUIDES.rglob("*.md"),
                 *(p for p in (ROOT / "plugins").rglob("*") if p.is_file() and ".eval-deps" not in p.parts
                   and p.relative_to(ROOT).parts[2:4] != ("evals", "results")
                   and p.suffix in (".md", ".json", ".yml", ".yaml", ".py", ".sh", ".txt", ".toml"))]
        for path in files:
            text = path.read_text(errors="replace")
            for line in GUIDE_RULES.get(path.relative_to(ROOT).as_posix(), ()):
                self.assertIn(line, text, f"{path.relative_to(ROOT)}: exempt guide line is gone; drop it from GUIDE_RULES")
                text = text.replace(line, "")
            text = text.lower()  # case-insensitive
            for phrase in phrases:
                self.assertFalse(phrase.lower() in text, f"{path.relative_to(ROOT)} contains '{phrase}'")
        # Designs are read as the current description of Keel, so they may not make the claims either. They may
        # quote one ("…" or `…`) when recording it as a finding; docs/history and docs/plans are records and exempt.
        for path in (ROOT / "docs/design").glob("*.md"):
            text = re.sub(r'"[^"\n]*"|`[^`\n]*`', "", path.read_text()).lower()
            for phrase in phrases:
                self.assertFalse(phrase.lower() in text, f"{path.relative_to(ROOT)} claims '{phrase}' unquoted")

    def test_roadmap_has_reference_app_proof(self):
        text = (ROOT / "docs/design/2026-11-02-keel-framework-design.md").read_text()
        slice3, proof = text.find("| 3 Data & infra"), text.find("Reference-app proof")
        self.assertGreater(slice3, -1)
        self.assertGreater(proof, slice3, "Reference-app proof must come after Slice 3")
        milestone = text[proof:text.find("### Later", proof)]
        for needle in ("author's reference app", "recorded evidence", "independent review"):
            self.assertIn(needle, milestone)
        self.assertIn("### Later (unscheduled)", text)

    def test_lanes_named_everywhere(self):
        files = [ROOT / "README.md", GUIDES / "workflow.md", GUIDES / "getting-started.md",
                 ROOT / "plugins/keel-core/README.md", ROOT / "plugins/keel-core/assets/project/CLAUDE.md"]
        for path in files:
            text = path.read_text()
            for lane in keel_gate.LANES:
                self.assertTrue(f"`{lane}`" in text, f"{path.relative_to(ROOT)} does not name `{lane}`")


if __name__ == "__main__":
    unittest.main()


class ScenarioTagTextTests(unittest.TestCase):
    def test_no_plugin_teaches_a_comment_tag(self):  # adoption issues 10 and 29
        # keel-specs coverage skips comments (a commented-out test must never count), so a `// spec:` tag never counts.
        teaching = [str(p.relative_to(ROOT)) for p in sorted((ROOT / "plugins").rglob("*"))
                    if p.is_file() and p.suffix in {".md", ".swift", ".kt", ".java", ".tmpl"}
                    and "// spec:" in p.read_text(encoding="utf-8", errors="ignore")]
        self.assertEqual(teaching, [])

    def test_readme_says_to_start_in_the_project_folder(self):  # adoption issue 30
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Start each session in the project folder", text)


class AcceptanceFindingTextTests(unittest.TestCase):
    """Skill text for the 0.1.0 acceptance findings (docs/history/2026-11-24-slice-1-acceptance.md)."""

    def skill(self, name):
        return (ROOT / "plugins/keel-core/skills" / name / "SKILL.md").read_text()

    def test_product_design_runs_add_component_without_stopping(self):  # F1
        self.assertIn("Immediately, without waiting to be asked, run `/keel-core:add-component`",
                      self.skill("product-design"))

    def test_product_design_starts_feature_zero_branch(self):  # F2
        text = self.skill("product-design")
        self.assertIn("feature/<YYYY-MM-DD>-walking-skeleton", text)
        self.assertIn("keel lane set feature", text)
        self.assertIn("product-design` already started feature 0's branch", self.skill("change-spec"))

    def test_plan_inputs_recommends_subagent_driven(self):  # F6
        text = self.skill("plan-inputs")
        self.assertIn("recommend Subagent-driven", text)
        self.assertIn("keel-spring-boot:implementer", text)


class LoginRuleTests(unittest.TestCase):
    def test_jwt_rule_applies_only_with_login(self):  # acceptance F10, final review M4
        for rel in ("plugins/keel-spring-boot/hooks/digest.py", "plugins/keel-spring-boot/assets/component/CLAUDE.md",
                    "plugins/keel-spring-boot/assets/component/rules/server.md"):
            for line in (ROOT / rel).read_text().splitlines():
                if "JWT" in line and "acting user" in line:
                    self.assertIn("When the product has login", line, rel)


class FinalReviewTextTests(unittest.TestCase):
    """Shipped text for the 0.1.0 final review findings."""

    def text(self, rel):
        return (ROOT / rel).read_text()

    def test_template_never_asks_to_squash_before_the_pr(self):  # I1
        self.assertNotIn("squash to one commit", self.text("plugins/keel-core/assets/project/CLAUDE.md"))

    def test_routing_sends_refactors_to_the_lane_skill(self):  # I6
        for rel in ("plugins/keel-core/assets/routing.md", "docs/guides/workflow.md"):
            self.assertIn("/keel-core:no-behaviour-change", self.text(rel), rel)
            self.assertNotIn("TDD plus review", self.text(rel), rel)

    def test_superpowers_final_review_and_workspace_deletion_are_intercepted(self):  # N-I1, N-I2, B-I5
        routing = self.text("plugins/keel-core/assets/routing.md")
        self.assertIn("skip its final whole-branch review", routing)
        self.assertIn("into the plan's living-plan log and commit that before its workspace is deleted", routing)
        self.assertIn("only then `superpowers:finishing-a-development-branch`", routing)
        # The project CLAUDE.md embeds the routing, so it states these exits once, there.
        claude = self.text("plugins/keel-core/assets/project/CLAUDE.md")
        self.assertIn("{{routing}}", claude)
        self.assertNotIn("final whole-branch review → skipped", claude)

    def test_ask_never_assume_is_scoped_to_design(self):  # N-I3
        self.assertIn("record it as a `Ruling:`", self.text("plugins/keel-core/assets/project/CLAUDE.md"))

    def test_no_doc_names_the_legacy_single_snapshot(self):  # M5
        for rel in ("plugins/keel-core/assets/project/CLAUDE.md", "plugins/keel-core/assets/routing.md",
                    "docs/guides/workflow.md", "docs/guides/getting-started.md"):
            self.assertNotIn(".keel/memory/current.md", self.text(rel), rel)

    def test_specs_readme_reviews_before_archive(self):  # N-I4
        text = self.text("plugins/keel-core/assets/project/docs/specs/README.md")
        text = text[text.index("## Lifecycle"):]
        self.assertLess(text.index("reviewers"), text.index("keel-specs archive"))
        self.assertNotIn("/code-review` applies", text)
