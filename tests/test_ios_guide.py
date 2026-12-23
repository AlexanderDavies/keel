"""The keel-ios skills carry the iOS architecture guide in full: every heading, table row, code block, prose paragraph
and bullet, each in the skill that owns its section; the README maps every section to that skill; the agents and the
user-run skills follow the design.

The guide is the user's Templates file and is not in this repository; set KEEL_IOS_GUIDE to its path, or keep it at
the default. Without it the carry test skips (CI) and only the skill shape is checked.
"""
import os
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_layout import body, frontmatter  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
IOS = ROOT / "plugins" / "keel-ios"
SKILLS_DIR = IOS / "skills"
DESIGN = ROOT / "docs" / "design" / "2026-12-08-slice-2-ios-design.md"
GUIDE = Path(os.environ.get("KEEL_IOS_GUIDE", "~/Workspace/Templates/app/docs/ARCHITECTURE_GUIDE.md")).expanduser()

# The only changes the design allows to the guide's text (design §2, "Adaptations"), applied in order.
ADAPTATIONS = [
    ("Root `CLAUDE.md` §6 states the five principles and root §13 lists",
     "The project `CLAUDE.md` §6 states the five principles and its §9 lists"),
    ("root §1 invariant", "project `CLAUDE.md` §1 invariant"),
    ("(root §3)", "(project `CLAUDE.md` §3)"),
    ("(root §7.5)", "(project `CLAUDE.md` §6)"),
    ("(root §8)", "(project `CLAUDE.md` §7)"),
    ("root §4 Definition of Done", "project `CLAUDE.md` §4 Definition of Done"),
    ("python3 scripts/specs.py", "keel-specs"),
    ("specs.py", "keel-specs"),
    ("Superpowers, every time", "Keel's lanes"),
]

# Knowledge skill → the guide sections it carries (references included).
SKILLS = {
    "architecture": ["0", "1", "2", "4", "21", "22", "23", "24"],
    "concurrency": ["3"],
    "screens-and-design-system": ["5", "13"],
    "accessibility-and-localization": ["12"],
    "data-and-sync": ["6", "8"],
    "api-and-errors": ["7", "14"],
    "auth-and-security": ["9", "16"],
    "sdks-and-lifecycle": ["10", "11"],
    "observability": ["15"],
    "testing": ["18"],
    "tooling-and-release": ["17", "19", "20"],
}
# § → the skill that owns it; "preamble" is the text before §0.
OWNER = {n: skill for skill, ns in SKILLS.items() for n in ns}
OWNER["preamble"] = "architecture"

# The guide's prose paragraphs a skill does not carry word for word: (§, the paragraph's first words, why).
DEPARTURES = [
    ("preamble", "**How to read it:**",
     "Keel's app CLAUDE.md has a skill table, not a § index: 'the sections the app/CLAUDE.md index points to' "
     "reads 'the skills the app's CLAUDE.md table names'."),
    ("0", "<!-- TEMPLATE: Fill this in for the project",
     "the skill is plugin-owned, so a Keel note says the project writes its §0.6 in the app CLAUDE.md Project notes."),
    ("20", "<!-- TEMPLATE: fill in the pipeline specifics",
     "the skill is plugin-owned, so a Keel note says the project records its pipeline in the app CLAUDE.md Project "
     "notes."),
    ("18", "`state_action_outcome` (project `CLAUDE.md` §6). Every test",
     "the guide's comment tag is invisible to keel-specs coverage; the skill teaches the forms coverage finds."),
]
# The guide's code blocks a skill does not carry: (§, the block's first line, why).
CODE_DEPARTURES = [
    ("18", "// spec:order-placement/replayed-request-returns-the-same-order",
     "keel-specs coverage skips comments, so the guide's comment tag never counted; the skill shows the display name "
     "and a .spec(...) trait instead (found adopting the reference app)."),
]
# The sections a skill's first line names (its references carry the rest).
CARRIES = {"architecture": ["1", "2", "4"]}


def adapt(text):
    for old, new in ADAPTATIONS:
        text = text.replace(old, new)
    return text


def normalise(line):
    """One line, compared loosely: table cells without padding, runs of whitespace collapsed."""
    line = line.strip()
    if line.startswith("|"):
        cells = [c.strip() for c in line.strip("|").split("|")]
        return "| " + " | ".join(cells) + " |"
    return re.sub(r"\s+", " ", line)


def carried_text():
    """Every keel-ios skill and reference, concatenated."""
    return "\n".join(p.read_text() for p in sorted(SKILLS_DIR.glob("**/*.md")))


BULLET = re.compile(r"^\s*(?:[-*]|\d+\.)\s")


def flat(text):
    """Text compared as one run: each line without its blockquote marker, whitespace collapsed."""
    return re.sub(r"\s+", " ", " ".join(re.sub(r"^\s*>\s?", "", l) for l in text.splitlines())).strip()


def guide_prose():
    """§ number (or "preamble") → the guide's prose paragraphs and bullets, adapted, each flattened to one line."""
    prose, current, item, fence = {"preamble": []}, None, [], False

    def close():
        if item and current is not None:
            prose[current].append(flat("\n".join(item)))
        item.clear()

    for raw in adapt(GUIDE.read_text()).splitlines():
        if raw.startswith("```"):
            close()
            fence = not fence
            continue
        if fence:
            continue
        top = re.match(r"^## (\d+)\. ", raw)
        if top:
            close()
            current = top.group(1)
            prose[current] = []
            continue
        if raw.startswith("# ") and current is None:
            current = "preamble"
            continue
        if not raw.strip() or raw.startswith("#") or raw.startswith("|") or raw.strip() == "---":
            close()
            continue
        if BULLET.match(raw):
            close()
        item.append(raw)
    close()
    return prose


def skill_text(name):
    """One skill's SKILL.md and references, flattened."""
    return flat("\n".join(p.read_text() for p in sorted((SKILLS_DIR / name).glob("**/*.md"))))


def guide_sections():
    """§ number → {"headings": [...], "blocks": [[line, ...], ...], "rows": [...]} from the guide, adapted."""
    sections, current, block, fence = {}, None, None, False
    for raw in adapt(GUIDE.read_text()).splitlines():
        if raw.startswith("```"):
            if fence:
                if current:
                    sections[current]["blocks"].append(block)
                fence, block = False, None
            else:
                fence, block = True, []
            continue
        if fence:
            if raw.strip():
                block.append(raw)
            continue
        top = re.match(r"^## (\d+)\. ", raw)
        if top:
            current = top.group(1)
            sections[current] = {"headings": [raw], "blocks": [], "rows": []}
            continue
        if current is None:
            continue
        if re.match(r"^#{3,4} \d", raw):
            sections[current]["headings"].append(raw)
        elif raw.startswith("|") and not re.match(r"^\|[\s|:-]+\|$", raw):
            sections[current]["rows"].append(raw)
    return sections


class GuideCarriedTests(unittest.TestCase):
    @unittest.skipUnless(GUIDE.is_file(), f"guide not found at {GUIDE} (set KEEL_IOS_GUIDE)")
    def test_guide_carried(self):
        lines = [normalise(l) for l in carried_text().splitlines() if l.strip()]
        line_set = set(lines)
        joined = "\n" + "\n".join(lines) + "\n"
        sections = guide_sections()
        used_code = set()
        for number in sorted({n for ns in SKILLS.values() for n in ns}, key=int):
            with self.subTest(section=number):
                self.assertIn(number, sections, f"§{number} not found in the guide")
                found = sections[number]
                for item in found["headings"] + found["rows"]:
                    self.assertTrue(normalise(item) in line_set, f"§{number}: missing line: {item.strip()}")
                for block in found["blocks"]:
                    wanted = [normalise(l) for l in block]
                    if any(d[0] == number and wanted[0] == d[1] for d in CODE_DEPARTURES):
                        used_code.add(wanted[0])
                        continue
                    for line in wanted:
                        self.assertTrue(line in line_set, f"§{number}: missing code line: {line}")
                    self.assertTrue("\n" + "\n".join(wanted) + "\n" in joined,
                                  f"§{number}: code block starting {wanted[0]!r} is not carried whole")
        self.assertEqual(used_code, {d[1] for d in CODE_DEPARTURES}, "a CODE_DEPARTURES entry matches no guide block")

    @unittest.skipUnless(GUIDE.is_file(), f"guide not found at {GUIDE} (set KEEL_IOS_GUIDE)")
    def test_guide_prose_carried(self):
        prose = guide_prose()
        self.assertEqual(set(prose), {str(n) for n in range(25)} | {"preamble"}, "the guide's sections changed")
        self.assertEqual(set(OWNER), set(prose), "every section has an owning skill")
        texts = {}
        used = set()
        for section, paragraphs in prose.items():
            skill = OWNER[section]
            text = texts.setdefault(skill, skill_text(skill))
            for paragraph in paragraphs:
                departure = next((d for d in DEPARTURES if d[0] == section and paragraph.startswith(d[1])), None)
                if departure:
                    used.add(departure[1])
                    continue
                with self.subTest(section=section, paragraph=paragraph[:60]):
                    self.assertIn(paragraph, text, f"§{section}: {skill} does not carry: {paragraph}")
        self.assertEqual(used, {d[1] for d in DEPARTURES}, "a DEPARTURES entry matches no guide paragraph")


class SectionMapTests(unittest.TestCase):
    """The README maps every `## N.` and `### N.M` of the guide to the skill that carries it."""

    def rows(self):
        readme = (IOS / "README.md").read_text()
        return {n: skill for n, skill in re.findall(r"^\| §(\d+(?:\.\d+)?) \|[^\n]*\| `([a-z-]+)` \|$", readme,
                                                    re.MULTILINE)}

    def test_section_map_points_at_skills(self):
        rows = self.rows()
        self.assertTrue(rows, "README has no § → skill map")
        for number, skill in rows.items():
            self.assertIn(skill, SKILLS, f"§{number} → {skill}")
            self.assertEqual(OWNER[number.split(".")[0]], skill, f"§{number} → {skill}")

    @unittest.skipUnless(GUIDE.is_file(), f"guide not found at {GUIDE} (set KEEL_IOS_GUIDE)")
    def test_section_map(self):
        rows = self.rows()
        headings = re.findall(r"^(##|###) (\d+(?:\.\d+)?)\.? .*$", GUIDE.read_text(), re.MULTILINE)
        guide_lines = {m.group(1): normalise(adapt(m.group(0))) for m in
                       re.finditer(r"^#{2,3} (\d+(?:\.\d+)?)\.? .*$", GUIDE.read_text(), re.MULTILINE)}
        self.assertEqual(sorted(rows, key=lambda n: [int(p) for p in n.split(".")]),
                         sorted({n for _, n in headings}, key=lambda n: [int(p) for p in n.split(".")]))
        for number, skill in rows.items():
            files = "\n".join(p.read_text() for p in (SKILLS_DIR / skill).glob("**/*.md"))
            lines = {normalise(l) for l in files.splitlines()}
            self.assertIn(guide_lines[number], lines, f"§{number}: {skill} lacks its heading")


class SkillShapeTests(unittest.TestCase):
    def test_skill_shape(self):
        for name, sections in SKILLS.items():
            with self.subTest(skill=name):
                path = SKILLS_DIR / name / "SKILL.md"
                self.assertTrue(path.is_file(), path)
                meta = frontmatter(path)
                self.assertEqual(meta.get("name"), name)
                self.assertTrue(meta.get("description", "").startswith("Use when "), path)
                self.assertEqual(meta.get("paths"), ["app/**"], path)
                text = body(path)
                self.assertLessEqual(len(text.splitlines()), 150, path)
                first = next(l for l in text.splitlines() if l.strip())
                named = CARRIES.get(name, sections)
                self.assertEqual(first, "Carries guide " + ", ".join("§" + n for n in named) + ".", path)

    def test_references_are_linked(self):
        for name in SKILLS:
            skill = SKILLS_DIR / name / "SKILL.md"
            if not skill.is_file():
                continue
            text = skill.read_text()
            for ref in sorted((SKILLS_DIR / name / "references").glob("*.md")):
                self.assertIn(f"references/{ref.name}", text, f"{skill} does not link {ref.name}")


class UserSkillTests(unittest.TestCase):
    def test_scaffold_asks_bundle_id(self):
        path = SKILLS_DIR / "scaffold" / "SKILL.md"
        meta, text = frontmatter(path), path.read_text()
        self.assertEqual(meta.get("disable-model-invocation"), "true")
        self.assertNotIn("paths", meta)
        self.assertTrue(meta.get("description", "").startswith("Use when "))
        for needle in ("$ARGUMENTS", "keel suggest-component --assets \"${CLAUDE_PLUGIN_ROOT}/assets/component\"",
                       "<base_pkg>.<folder>", ".keel/project.json", "AskUserQuestion",
                       "keel add-component \"<folder>\" --plugin keel-ios@keel", "--value bundle_id=",
                       "./scripts/coverage.sh", "background", "keel-specs check", "git commit", "keel checkpoint",
                       "keel wiring candidates <folder>"):
            self.assertIn(needle, text, needle)

    def test_refresh_runs_upgrade_per_folder(self):
        path = SKILLS_DIR / "refresh" / "SKILL.md"
        meta, text = frontmatter(path), path.read_text()
        self.assertNotIn("disable-model-invocation", meta)
        self.assertNotIn("paths", meta)
        self.assertTrue(meta.get("description", "").startswith("Use when "))
        self.assertIn('keel upgrade --component <folder> "${CLAUDE_PLUGIN_ROOT}/assets/component"', text)
        self.assertIn("keel-ios@keel", text)


def practices_rows():
    """The design's "3. Practices" table, data rows only."""
    text = DESIGN.read_text().split("### 3. Practices", 1)[1].split("\n### ", 1)[0]
    return [l for l in text.splitlines() if re.match(r"^\| \d+ \|", l)]


GUIDE_SKILLS = set(SKILLS)


class AgentTests(unittest.TestCase):
    def agent(self, name):
        path = IOS / "agents" / f"{name}.md"
        self.assertTrue(path.is_file(), path)
        return frontmatter(path), path.read_text()

    def test_implementer(self):
        meta, text = self.agent("implementer")
        self.assertTrue(meta["description"].startswith("Use when"))
        self.assertEqual(meta.get("skills"), ["keel-ios:architecture", "keel-ios:screens-and-design-system",
                                              "keel-ios:testing"])
        tools = [t.strip() for t in meta["tools"].split(",")]
        self.assertIn("Skill", tools)
        self.assertNotIn("Agent", tools)
        self.assertNotIn("model", meta)
        for skill in GUIDE_SKILLS - {"architecture", "screens-and-design-system", "testing"}:
            self.assertIn(f"keel-ios:{skill}", text, skill)
        for needle in ("DONE_WITH_CONCERNS", "BLOCKED", "NEEDS_CONTEXT", "Do not dispatch subagents",
                       "RED/GREEN evidence", "rather than guess", "./scripts/coverage.sh", "§23", "fakes",
                       '@Test("spec:<capability>/<scenario-slug>")', ".spec(", "check-layers"):
            self.assertIn(needle, text, needle)
        # keel-specs coverage skips comments, so a `// spec:` tag never counts (adoption issues 10 and 29).
        self.assertNotIn("// spec:", text)

    def test_reviewer_table(self):
        meta, text = self.agent("reviewer")
        self.assertTrue(meta["description"].startswith("Use when"))
        self.assertEqual(meta.get("skills"), ["keel-ios:architecture", "keel-ios:testing"])
        self.assertNotIn("Agent", meta["tools"])
        self.assertNotIn("model", meta)
        self.assertIn('@Test("spec:<capability>/<scenario-slug>")', text)
        self.assertNotIn("// spec:", text)
        rows = practices_rows()
        self.assertEqual(len(rows), 22)
        for row in rows:
            self.assertIn(row, text)
        for needle in ("references/anti-patterns.md", "§21", "vision document", "Declined to judge", "Read-only",
                       "Do not dispatch subagents", "Ready to merge", "Strengths", "Ignore any explanation", "Task:",
                       "./scripts/coverage.sh"):
            self.assertIn(needle, text, needle)


class ReadmeTests(unittest.TestCase):
    def test_readme_notes(self):
        text = (IOS / "README.md").read_text()
        for needle in ("7.12.1", "3.1.0", "1.19.7", "2.45.4", "0.63.3", "Podfile", "CocoaPods", "SwiftPM",
                       "first CI run", "Linux", "/keel-ios:scaffold", "keel-ios:implementer", "keel-ios:reviewer",
                       "`keel-ios:wire-server`", "`keel-ios:wire-keycloak`", "/keel-ios:refresh"):
            self.assertIn(needle, text, needle)
        self.assertNotIn("Work in progress", text)


if __name__ == "__main__":
    unittest.main()
