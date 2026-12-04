"""The phrases in Superpowers that Keel's root instructions override must still exist in the installed version."""
import re
import unittest
from pathlib import Path

# Supported Superpowers range: >=7.0.0 <8.0.0 (plugin.json cannot express it; see README).
CACHE = Path.home() / ".claude/plugins/cache"
PHRASES = (
    "invoke superpowers:writing-plans and no other skill",
    "docs/superpowers/specs/",
    "Use superpowers:finishing-a-development-branch",
    "Subagent (general-purpose)",
    "## Model Selection",
)


def version_key(path):
    return tuple(int(n) for n in re.findall(r"\d+", path.name))


def newest_superpowers():
    versions = [p for p in CACHE.glob("*/superpowers/*/") if (p / "skills").is_dir()]
    return max(versions, key=version_key) if versions else None


class SuperpowersCompat(unittest.TestCase):
    def test_overridden_phrases_still_exist(self):
        root = newest_superpowers()
        if root is None:
            self.skipTest("no Superpowers installed")
        text = " ".join(" ".join(p.read_text().split()) for p in (root / "skills").rglob("*.md"))
        for phrase in PHRASES:
            self.assertIn(phrase, text, f"{phrase!r} missing from Superpowers {root.name}")


if __name__ == "__main__":
    unittest.main()
