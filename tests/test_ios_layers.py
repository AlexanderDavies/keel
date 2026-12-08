"""keel-ios's scripts/check-layers: the package layering rules, the product form, and the Keel block."""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "keel-core" / "lib"))

import keel_scaffold as sc  # noqa: E402

CHECK = ROOT / "plugins" / "keel-ios" / "assets" / "component" / "skeleton" / "scripts" / "check-layers"
FIXTURES = ROOT / "tests" / "fixtures" / "check-layers"

# fixture -> line the output must carry
RULES = {
    "misnamed": "check-layers: OrdersWidgets",
    "folder-mismatch": "check-layers: Packages/Utilities",
    "foundation-to-data": "check-layers: OrdersFoundationNetwork -> OrdersDataOrders:",
    "foundation-to-feature": "check-layers: OrdersFoundationNetwork -> OrdersFeatureOrders:",
    "ui-to-data": "check-layers: OrdersUI -> OrdersDataOrders:",
    "ui-to-app": "check-layers: OrdersUI -> Orders:",
    "ui-to-foundation": "check-layers: OrdersUI -> OrdersFoundationNetwork:",
    "data-to-feature": "check-layers: OrdersDataOrders -> OrdersFeatureOrders:",
    "feature-to-feature": "check-layers: OrdersFeatureOrders -> OrdersFeatureHome:",
    "feature-to-foundation": "check-layers: OrdersFeatureOrders -> OrdersFoundationUtilities:",
    "feature-remote": "check-layers: OrdersFeatureOrders -> https://github.com/groue/GRDB.swift:",
    "unlisted": "check-layers: OrdersUI",
    "product-form": "check-layers: OrdersFeatureOrders -> OrdersFoundationNetwork:",
}


def run(case):
    return subprocess.run([sys.executable, str(CHECK), str(FIXTURES / case)], capture_output=True, text=True)


class CheckLayersTest(unittest.TestCase):
    def test_valid_graph_passes(self):
        result = run("valid")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), "layers ok: 8 packages")

    def test_packages_block_counts_as_listed(self):
        result = run("packages-form")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), "layers ok: 2 packages")

    def test_rules(self):
        for case, line in RULES.items():
            with self.subTest(case=case):
                result = run(case)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertTrue(any(l.startswith(line) for l in result.stdout.splitlines()), result.stdout)

    def test_product_form_edge(self):
        result = run("product-form")
        self.assertEqual(result.returncode, 1)
        self.assertIn("check-layers: OrdersFeatureOrders -> OrdersFoundationNetwork:", result.stdout)

    def test_defaults_to_scripts_parent_parent(self):
        copy = FIXTURES / "valid"
        # run from the fixture's own scripts/ layout without an argument
        import shutil
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            shutil.copytree(copy, app)
            (app / "scripts").mkdir()
            shutil.copy(CHECK, app / "scripts" / "check-layers")
            result = subprocess.run([sys.executable, str(app / "scripts" / "check-layers")],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_keel_block_covers_file(self):
        text = CHECK.read_text()
        lines = text.splitlines(keepends=True)
        self.assertEqual(lines[0], "#!/usr/bin/env python3\n")
        found = sc.blocks(text)
        self.assertEqual(list(found), ["keel-ios-check-layers"])
        self.assertEqual(lines[1], "# keel:begin keel-ios-check-layers\n")
        self.assertEqual(lines[-1], "# keel:end keel-ios-check-layers\n")
        self.assertEqual("".join(lines[2:-1]), found["keel-ios-check-layers"])
        self.assertNotIn("{{", text)

    def test_executable(self):
        self.assertTrue(CHECK.stat().st_mode & 0o100)


if __name__ == "__main__":
    unittest.main()
