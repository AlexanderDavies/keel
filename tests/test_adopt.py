import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "keel-core" / "lib"))

import keel_scaffold as sc  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "assets"
PLUGINS = Path(__file__).resolve().parents[1] / "plugins"
CORE_ASSETS = PLUGINS / "keel-core" / "assets"
SPRING_ASSETS = PLUGINS / "keel-spring-boot" / "assets" / "component"
VALUES = {"app_name": "orders", "AppName": "Orders", "base_pkg": "com.example.orders",
          "keel_repo": "AlexanderDavies/keel", "keel_ref": "stable"}


def run_cli(*argv):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = sc.main(list(argv))
    return code, buffer.getvalue()


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in Path(root).rglob("*") if p.is_file()}


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, rel, text):
        path = self.tmp / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path


class AdoptProjectTests(TempDirTest):
    def test_empty_folder_matches_new_project(self):
        with tempfile.TemporaryDirectory() as other:
            sc.new_project(Path(other), dict(VALUES), FIXTURES)
            expected = snapshot(other)
        report = sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        got = snapshot(self.tmp)
        project = json.loads(got.pop(".keel/project.json"))
        expected.pop(".keel/project.json")
        self.assertEqual(got, expected)
        self.assertTrue(project["adopted"])
        self.assertIn("WROTE CLAUDE.md", report)

    def test_untouched_files_stay_byte_identical(self):
        self.write("server/Main.java", "class Main {}\n")
        self.write("README.md", "mine\n")
        sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        self.assertEqual((self.tmp / "server/Main.java").read_text(), "class Main {}\n")
        self.assertEqual((self.tmp / "README.md").read_text(), "mine\n")

    def test_markdown_without_blocks_gets_them_appended(self):
        self.write("CLAUDE.md", "# Mine\n\nOur rules.\n")
        report = sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        text = (self.tmp / "CLAUDE.md").read_text()
        self.assertTrue(text.startswith("# Mine\n\nOur rules.\n"))
        self.assertIn("<!-- keel:begin principles -->", text)
        self.assertIn("<!-- keel:begin workflow -->", text)
        self.assertIn("MERGED CLAUDE.md (+principles, workflow)", report)
        delivered = json.loads((self.tmp / ".keel/blocks.json").read_text())["delivered"]
        self.assertEqual(delivered["CLAUDE.md"], ["principles", "workflow"])

    def test_markdown_with_some_blocks_gets_only_the_missing_ones(self):
        self.write("CLAUDE.md", "# Mine\n<!-- keel:begin principles -->\nold\n<!-- keel:end principles -->\n")
        report = sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        text = (self.tmp / "CLAUDE.md").read_text()
        self.assertEqual(text.count("keel:begin principles"), 1)
        self.assertIn("MERGED CLAUDE.md (+workflow)", report)

    def test_identical_file_is_left_alone_and_not_reported(self):
        sc.new_project(self.tmp, dict(VALUES), FIXTURES)
        (self.tmp / ".keel/project.json").unlink()
        report = sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        self.assertFalse([line for line in report if "CLAUDE.md" in line])

    def test_script_without_blocks_is_a_conflict_and_nothing_is_written(self):
        self.write("dev.sh", "#!/bin/sh\necho mine\n")
        before = snapshot(self.tmp)
        with self.assertRaises(sc.ScaffoldError) as ctx:
            sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        self.assertIn("CONFLICT dev.sh", str(ctx.exception))
        self.assertIn("--replace dev.sh", str(ctx.exception))
        self.assertEqual(snapshot(self.tmp), before)

    def test_replace_takes_keels_version_of_a_named_file(self):
        self.write("dev.sh", "#!/bin/sh\necho mine\n")
        self.write("CLAUDE.md", "# Mine\n")
        report = sc.adopt_project(self.tmp, dict(VALUES), FIXTURES, replace=["dev.sh"])
        self.assertIn("REPLACED dev.sh", report)
        self.assertIn("keel:begin components", (self.tmp / "dev.sh").read_text())
        self.assertTrue((self.tmp / "CLAUDE.md").read_text().startswith("# Mine\n"))

    def test_replace_of_a_path_keel_does_not_write_is_refused(self):
        with self.assertRaises(sc.ScaffoldError) as ctx:
            sc.adopt_project(self.tmp, dict(VALUES), FIXTURES, replace=["server/Main.java"])
        self.assertIn("server/Main.java", str(ctx.exception))
        self.assertFalse((self.tmp / ".keel").exists())

    def test_overwrite_replaces_every_differing_file(self):
        self.write("dev.sh", "#!/bin/sh\necho mine\n")
        self.write("CLAUDE.md", "# Mine\n")
        self.write("server/Main.java", "class Main {}\n")
        report = sc.adopt_project(self.tmp, dict(VALUES), FIXTURES, overwrite=True)
        self.assertIn("REPLACED dev.sh", report)
        self.assertIn("REPLACED CLAUDE.md", report)
        self.assertNotIn("# Mine", (self.tmp / "CLAUDE.md").read_text())
        self.assertEqual((self.tmp / "server/Main.java").read_text(), "class Main {}\n")

    def test_settings_are_merged_in_both_modes(self):
        for overwrite in (False, True):
            with self.subTest(overwrite=overwrite):
                for path in list(self.tmp.iterdir()):
                    shutil.rmtree(path) if path.is_dir() else path.unlink()
                self.write(".claude/settings.json", json.dumps({"permissions": {"allow": ["Bash(ls)"]}}))
                report = sc.adopt_project(self.tmp, dict(VALUES), FIXTURES, overwrite=overwrite)
                settings = json.loads((self.tmp / ".claude/settings.json").read_text())
                self.assertEqual(settings["permissions"], {"allow": ["Bash(ls)"]})
                self.assertIn("enabledPlugins", settings)
                self.assertIn("MERGED .claude/settings.json (settings)", report)

    def test_asset_without_blocks_keeps_the_projects_file(self):
        self.write("docs/specs/README.md", "our specs\n")
        report = sc.adopt_project(self.tmp, dict(VALUES), CORE_ASSETS)
        self.assertIn("KEPT docs/specs/README.md", report)
        self.assertEqual((self.tmp / "docs/specs/README.md").read_text(), "our specs\n")

    def test_refuses_an_existing_keel_project(self):
        sc.new_project(self.tmp, dict(VALUES), FIXTURES)
        with self.assertRaises(sc.ScaffoldError) as ctx:
            sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        self.assertIn("keel upgrade", str(ctx.exception))

    def test_real_assets_on_an_existing_repository(self):
        self.write("CLAUDE.md", "# Mine\n")
        self.write("README.md", "# Mine\n")
        self.write("dev.sh", "#!/bin/sh\n")
        report = sc.adopt_project(self.tmp, dict(VALUES), CORE_ASSETS, replace=["dev.sh"])
        self.assertIn("KEPT README.md", report)
        text = (self.tmp / "CLAUDE.md").read_text()
        for block in ("workflow", "definition-of-done", "principles", "memory"):
            self.assertIn(f"keel:begin {block}", text)
        self.assertNotIn("{{", text)

    def test_cli(self):
        self.write("dev.sh", "#!/bin/sh\n")
        code, out = run_cli("adopt", "--name", "orders", "--root", str(self.tmp), "--assets", str(FIXTURES))
        self.assertEqual(code, 1)
        self.assertIn("CONFLICT dev.sh", out)
        code, out = run_cli("adopt", "--name", "orders", "--root", str(self.tmp), "--assets", str(FIXTURES),
                            "--replace", "dev.sh")
        self.assertEqual(code, 0, out)
        self.assertIn("REPLACED dev.sh", out)
        self.assertIn("ADOPTED orders", out)
        project = json.loads((self.tmp / ".keel/project.json").read_text())
        self.assertEqual(project["base_pkg"], "com.example.orders")

    def test_cli_overwrite(self):
        self.write("dev.sh", "#!/bin/sh\n")
        code, out = run_cli("adopt", "--name", "orders", "--root", str(self.tmp), "--assets", str(FIXTURES),
                            "--overwrite")
        self.assertEqual(code, 0, out)
        self.assertIn("REPLACED dev.sh", out)


if __name__ == "__main__":
    unittest.main()
