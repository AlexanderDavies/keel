"""The keel-ios skills carry the iOS architecture guide in full: every code block, table row and heading.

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
SKILLS_DIR = ROOT / "plugins" / "keel-ios" / "skills"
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

# Knowledge skill → the guide sections it carries (references included). Task 6 adds its skills here.
SKILLS = {
    "architecture": ["0", "1", "2", "4", "21", "22", "23", "24"],
    "concurrency": ["3"],
    "screens-and-design-system": ["5", "13"],
    "accessibility-and-localization": ["12"],
    "data-and-sync": ["6", "8"],
    "api-and-errors": ["7", "14"],
}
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
        for number in sorted({n for ns in SKILLS.values() for n in ns}, key=int):
            with self.subTest(section=number):
                self.assertIn(number, sections, f"§{number} not found in the guide")
                found = sections[number]
                for item in found["headings"] + found["rows"]:
                    self.assertTrue(normalise(item) in line_set, f"§{number}: missing line: {item.strip()}")
                for block in found["blocks"]:
                    wanted = [normalise(l) for l in block]
                    for line in wanted:
                        self.assertTrue(line in line_set, f"§{number}: missing code line: {line}")
                    self.assertTrue("\n" + "\n".join(wanted) + "\n" in joined,
                                  f"§{number}: code block starting {wanted[0]!r} is not carried whole")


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


if __name__ == "__main__":
    unittest.main()
