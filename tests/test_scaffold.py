import contextlib
import io
import json
import subprocess
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "keel-core" / "lib"))

import keel_scaffold as sc  # noqa: E402
import keel_specs as specs  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "assets"
CORE_ASSETS = Path(__file__).resolve().parents[1] / "plugins" / "keel-core" / "assets"
TEXT_SUFFIXES = (".md", ".json", ".yml", ".sh", ".gitattributes", ".gitignore")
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

    def project(self):
        sc.new_project(self.tmp, dict(VALUES), FIXTURES)
        return self.tmp


class RenderTests(unittest.TestCase):
    def test_render_replaces_placeholders_and_rejects_leftovers(self):
        self.assertEqual(sc.render("# {{AppName}}", {"AppName": "Orders"}), "# Orders")
        with self.assertRaises(sc.ScaffoldError):
            sc.render("{{nope}}", {})

    def test_blocks_reads_both_comment_syntaxes(self):
        text = "<!-- keel:begin a -->\nA\n<!-- keel:end a -->\n# keel:begin b\nB\n# keel:end b\n"
        self.assertEqual(sc.blocks(text), {"a": "A\n", "b": "B\n"})

    def test_refresh_blocks_replaces_only_block_contents(self):
        project = "mine\n<!-- keel:begin a -->\nold\n<!-- keel:end a -->\nalso mine\n"
        template = "# {{AppName}}\n<!-- keel:begin a -->\nnew {{routing}}\n<!-- keel:end a -->\n"
        text, missing = sc.refresh_blocks(project, template, routing="R")
        self.assertEqual(text, "mine\n<!-- keel:begin a -->\nnew R\n<!-- keel:end a -->\nalso mine\n")
        self.assertEqual(missing, [])

    def test_refresh_blocks_skips_accumulator_blocks(self):
        project = "# keel:begin components\n  server\n# keel:end components\n"
        template = "# keel:begin components\n# keel:end components\n"
        self.assertEqual(sc.refresh_blocks(project, template)[0], project)

    def test_stale_blocks_lists_changed_ids(self):
        project = "<!-- keel:begin a -->\nold\n<!-- keel:end a -->\n"
        template = "<!-- keel:begin a -->\nnew\n<!-- keel:end a -->\n"
        self.assertEqual(sc.stale_blocks(project, template, ""), ["a"])

    def test_merge_settings_keeps_project_keys(self):
        merged = sc.merge_settings({"enabledPlugins": {"mine@x": True}, "env": {"A": "1"}},
                                   {"enabledPlugins": {"keel-core@keel": True}})
        self.assertEqual(merged, {"enabledPlugins": {"mine@x": True, "keel-core@keel": True}, "env": {"A": "1"}})


class NewProjectTests(TempDirTest):
    def test_new_project_writes_rendered_tree(self):
        written = sc.new_project(self.tmp, dict(VALUES), FIXTURES)
        rels = {p.relative_to(self.tmp).as_posix() for p in written}
        self.assertTrue({"CLAUDE.md", "dev.sh", ".claude/settings.json", "docs/specs/product.md",
                         ".github/workflows/keel.yml", ".keel/project.json"} <= rels)
        for path in written:
            self.assertNotIn("{{", path.read_text(), path)
        self.assertIn("keel-core:help", (self.tmp / "CLAUDE.md").read_text())
        self.assertEqual(json.loads((self.tmp / ".keel/project.json").read_text()), VALUES)

    def test_new_project_refuses_to_overwrite_existing_files(self):
        (self.tmp / "dev.sh").write_text("mine\n")
        before = snapshot(self.tmp)
        with self.assertRaises(sc.ScaffoldError) as ctx:
            sc.new_project(self.tmp, dict(VALUES), FIXTURES)
        self.assertIn("dev.sh", str(ctx.exception))
        self.assertEqual(snapshot(self.tmp), before)


class AddComponentTests(TempDirTest):
    def test_add_component_writes_folder_rules_and_blocks(self):
        root = self.project()
        sc.add_component(root, "server", "keel-spring-boot@keel", FIXTURES / "component", dict(VALUES))
        self.assertIn("group = 'com.example.orders'", (root / "server/build.gradle").read_text())
        self.assertTrue((root / "server/src/main/java/com/example/orders/App.java").exists())
        self.assertIn("Server rules v1.", (root / "server/CLAUDE.md").read_text())
        self.assertTrue((root / ".claude/rules/server/server.md").exists())
        self.assertIn("  server", (root / "dev.sh").read_text())
        self.assertIn("  server:", (root / ".github/workflows/keel.yml").read_text())
        self.assertIn("| server |", (root / "docs/specs/product.md").read_text())
        settings = json.loads((root / ".claude/settings.json").read_text())
        self.assertTrue(settings["enabledPlugins"]["keel-spring-boot@keel"])
        self.assertTrue(settings["enabledPlugins"]["keel-core@keel"])

    def test_add_component_refuses_existing_folder(self):
        root = self.project()
        (root / "server").mkdir()
        before = snapshot(root)
        with self.assertRaises(sc.ScaffoldError):
            sc.add_component(root, "server", "keel-spring-boot@keel", FIXTURES / "component", dict(VALUES))
        self.assertEqual(snapshot(root), before)


class NameValidationTests(TempDirTest):
    def test_rejects_bad_app_names(self):
        for bad in ("3d-print", "a/b", "Orders", "", "orders\n"):
            with self.assertRaises(sc.ScaffoldError, msg=bad):
                sc.validate_app_name(bad)
        for good in ("orders", "order-mgmt"):
            sc.validate_app_name(good)

    def test_rejects_bad_base_packages(self):
        for bad in ("com.acme.class", "com.3d", "com..x", "Com.Acme", "com.acme.null", "", "com.acme\n"):
            with self.assertRaises(sc.ScaffoldError, msg=bad):
                sc.validate_base_pkg(bad)
        for good in ("com.acme", "com.example.order_mgmt", "orders"):
            sc.validate_base_pkg(good)

    def test_add_component_rejects_other_names(self):
        root = self.project()
        before = snapshot(root)
        for bad in ("api", "../escaped", "server\n"):
            with self.assertRaises(sc.ScaffoldError) as ctx:
                sc.add_component(root, bad, "keel-spring-boot@keel", FIXTURES / "component", dict(VALUES))
            self.assertIn("server", str(ctx.exception))
        self.assertEqual(snapshot(root), before)
        self.assertFalse((root.parent / "escaped").exists())

    def test_validation_happens_before_writing(self):
        for values in (dict(VALUES, app_name="Bad Name"), dict(VALUES, base_pkg="com.acme.class")):
            with self.assertRaises(sc.ScaffoldError):
                sc.new_project(self.tmp, values, FIXTURES)
            self.assertEqual(snapshot(self.tmp), {})
        code, out = run_cli("new-project", "--name", "3d-print", "--root", str(self.tmp), "--assets", str(FIXTURES))
        self.assertEqual(code, 1)
        self.assertIn("ERROR", out)
        self.assertEqual(snapshot(self.tmp), {})


class UpgradeTests(TempDirTest):
    def upgraded_fixture(self, edit):
        """A copy of the fixture assets with `edit(text)` applied to project/CLAUDE.md."""
        new_assets = self.tmp / "_assets"
        for path in FIXTURES.rglob("*"):
            if path.is_file():
                target = new_assets / path.relative_to(FIXTURES)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(path.read_bytes())
        claude = new_assets / "project/CLAUDE.md"
        claude.write_text(edit(claude.read_text()))
        return new_assets

    def test_upgrade_preserves_project_content(self):
        root = self.tmp / "app"
        root.mkdir()
        sc.new_project(root, dict(VALUES), FIXTURES)
        claude = root / "CLAUDE.md"
        claude.write_text(claude.read_text().replace("Project summary for orders.", "My   own  summary.\n\nInvariant 1."))
        new_assets = self.upgraded_fixture(lambda t: t.replace("Shared principles v1.", "Shared principles v2."))
        report = sc.upgrade(root, sc.project_sources(root, new_assets))
        text = claude.read_text()
        self.assertIn("Shared principles v2.", text)
        self.assertIn("My   own  summary.\n\nInvariant 1.", text)
        self.assertTrue(any("CLAUDE.md" in line and "principles" in line for line in report))

    def test_upgrade_reports_missing_block(self):
        root = self.tmp / "app"
        root.mkdir()
        sc.new_project(root, dict(VALUES), FIXTURES)
        claude = root / "CLAUDE.md"
        text = claude.read_text()
        start = text.index("<!-- keel:begin principles -->")
        end = text.index("<!-- keel:end principles -->") + len("<!-- keel:end principles -->")
        claude.write_text(text[:start] + text[end:])
        report = sc.upgrade(root, sc.project_sources(root, FIXTURES))
        self.assertIn("removed by project: principles in CLAUDE.md", report)
        self.assertNotIn("keel:begin principles", claude.read_text())


class UpgradeDeliveryTests(TempDirTest):
    def edited_assets(self, edits):
        """A copy of the fixture assets with `edit(text)` applied to each {relative path: edit} file."""
        new_assets = self.tmp / "_assets"
        for path in FIXTURES.rglob("*"):
            if path.is_file():
                target = new_assets / path.relative_to(FIXTURES)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(path.read_bytes())
        for rel, edit in edits.items():
            file = new_assets / rel
            file.write_text(edit(file.read_text()))
        return new_assets

    def app(self):
        root = self.tmp / "app"
        root.mkdir()
        sc.new_project(root, dict(VALUES), FIXTURES)
        return root

    def test_new_project_records_delivered_blocks(self):
        root = self.app()
        delivered = json.loads((root / ".keel/blocks.json").read_text())["delivered"]
        self.assertEqual(delivered["dev.sh"], ["components", "dev-logic"])
        self.assertIn("specs-job", delivered[".github/workflows/keel.yml"])
        self.assertIn("principles", delivered["CLAUDE.md"])

    def test_upgrade_changes_ci_and_dev_sh(self):
        root = self.app()
        assets = self.edited_assets({
            "project/.github/workflows/keel.yml": lambda t: t.replace("ubuntu-latest", "ubuntu-24.04"),
            "project/dev.sh": lambda t: t.replace("logic v1", "logic v2")})
        report = sc.upgrade(root, sc.project_sources(root, assets))
        self.assertIn("ubuntu-24.04", (root / ".github/workflows/keel.yml").read_text())
        self.assertIn("logic v2", (root / "dev.sh").read_text())
        self.assertIn("updated dev.sh: dev-logic", report)
        self.assertIn("updated .github/workflows/keel.yml: specs-job", report)

    def test_upgrade_adds_new_block(self):
        root = self.app()
        assets = self.edited_assets({"project/CLAUDE.md": lambda t: t.replace(
            "<!-- keel:begin workflow -->", "<!-- keel:begin extra -->\nNew.\n<!-- keel:end extra -->\n\n"
            "<!-- keel:begin workflow -->")})
        report = sc.upgrade(root, sc.project_sources(root, assets))
        text = (root / "CLAUDE.md").read_text()
        self.assertIn("added block extra to CLAUDE.md", report)
        self.assertLess(text.index("keel:end principles"), text.index("keel:begin extra"))
        self.assertLess(text.index("keel:end extra"), text.index("keel:begin workflow"))
        self.assertEqual(sc.upgrade(root, sc.project_sources(root, assets)), [])
        self.assertIn("extra", json.loads((root / ".keel/blocks.json").read_text())["delivered"]["CLAUDE.md"])

    def test_upgrade_adds_block_at_end_when_no_template_block_precedes_it(self):
        root = self.app()
        assets = self.edited_assets({"project/dev.sh": lambda t: "# keel:begin head\nhead\n# keel:end head\n" + t})
        report = sc.upgrade(root, sc.project_sources(root, assets))
        self.assertIn("added block head to dev.sh", report)
        self.assertTrue((root / "dev.sh").read_text().rstrip().endswith("# keel:end head"))

    def test_upgrade_reports_removed_block_without_adding(self):
        root = self.app()
        claude = root / "CLAUDE.md"
        claude.write_text(claude.read_text().replace("keel:begin principles", "gone:begin")
                          .replace("keel:end principles", "gone:end"))
        report = sc.upgrade(root, sc.project_sources(root, FIXTURES))
        self.assertIn("removed by project: principles in CLAUDE.md", report)
        self.assertNotIn("keel:begin principles", claude.read_text())
        self.assertEqual(sc.upgrade(root, sc.project_sources(root, FIXTURES)),
                         ["removed by project: principles in CLAUDE.md"])

    def test_upgrade_merges_settings(self):
        root = self.app()
        settings = root / ".claude/settings.json"
        mine = json.loads(settings.read_text())
        mine["enabledPlugins"]["mine@x"] = True
        mine["permissions"] = {"allow": ["Bash(ls)"]}
        del mine["extraKnownMarketplaces"]
        settings.write_text(json.dumps(mine))
        report = sc.upgrade(root, sc.project_sources(root, FIXTURES))
        merged = json.loads(settings.read_text())
        self.assertIn("settings: merged", report)
        self.assertEqual(merged["extraKnownMarketplaces"]["keel"]["source"]["repo"], "AlexanderDavies/keel")
        self.assertTrue(merged["enabledPlugins"]["mine@x"])
        self.assertEqual(merged["permissions"], {"allow": ["Bash(ls)"]})
        self.assertNotIn("settings: merged", sc.upgrade(root, sc.project_sources(root, FIXTURES)))

    def test_upgrade_old_project_without_blocks_json(self):
        root = self.app()
        (root / ".keel/blocks.json").unlink()
        claude = root / "CLAUDE.md"
        claude.write_text(claude.read_text().replace("keel:begin principles", "gone:begin")
                          .replace("keel:end principles", "gone:end"))
        (root / "dev.sh").write_text("#!/usr/bin/env bash\nCOMPONENTS=(\n# keel:begin components\n"
                                     "# keel:end components\n)\n")
        report = sc.upgrade(root, sc.project_sources(root, FIXTURES))
        self.assertIn("added block dev-logic to dev.sh", report)
        self.assertIn("echo dev logic v1", (root / "dev.sh").read_text())
        delivered = json.loads((root / ".keel/blocks.json").read_text())["delivered"]
        self.assertIn("dev-logic", delivered["dev.sh"])
        self.assertIn("workflow", delivered["CLAUDE.md"])

    def test_upgrade_old_project_with_unmarked_logic_is_not_duplicated(self):
        root = self.tmp / "app"
        root.mkdir()
        assets = self.edited_assets({
            "project/.github/workflows/keel.yml": lambda t: t.replace("    runs-on: ubuntu-latest\n",
                                                                       "    runs-on: ubuntu-latest\n    steps: []\n"),
            "project/dev.sh": lambda t: t.replace("echo dev logic v1\n", "compose() {\n  :\n}\ncase x in\n  *) ;;\nesac\n")})
        sc.new_project(root, dict(VALUES), assets)
        (root / ".keel/blocks.json").unlink()
        marker = re.compile(r"^# keel:(begin|end) (specs-job|dev-logic)\n", re.M)
        for rel in (".github/workflows/keel.yml", "dev.sh"):
            (root / rel).write_text(marker.sub("", (root / rel).read_text()))
        before = snapshot(root)
        report = sc.upgrade(root, sc.project_sources(root, assets))
        self.assertIn("needs migration: specs-job in .github/workflows/keel.yml (wrap the existing section in "
                      "keel:begin/end specs-job markers, then run keel upgrade)", report)
        self.assertTrue(any(line.startswith("needs migration: dev-logic in dev.sh") for line in report))
        self.assertEqual(sum(l.startswith("added block") for l in report), 0)
        after = snapshot(root)
        for rel in (".github/workflows/keel.yml", "dev.sh"):
            self.assertEqual(after[rel], before[rel])
        self.assertEqual((root / "dev.sh").read_text().count("compose()"), 1)
        self.assertEqual((root / ".github/workflows/keel.yml").read_text().count("  specs:"), 1)
        # Wrapping the markers by hand makes the section Keel's again.
        yml = root / ".github/workflows/keel.yml"
        yml.write_text(yml.read_text().replace("  specs:", "# keel:begin specs-job\n  specs:").replace(
            "    steps: []\n", "    steps: []\n# keel:end specs-job\n"))
        stale = self.edited_assets({"project/.github/workflows/keel.yml": lambda t: t.replace("ubuntu-latest", "u2")})
        self.assertIn("updated .github/workflows/keel.yml: specs-job", sc.upgrade(root, sc.project_sources(root, stale)))

    def test_noop_upgrade_leaves_blocks_json_untouched(self):
        root = self.app()
        sc.upgrade(root, sc.project_sources(root, FIXTURES))
        path = root / ".keel/blocks.json"
        content, mtime = path.read_bytes(), path.stat().st_mtime_ns
        sc.upgrade(root, sc.project_sources(root, FIXTURES))
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), (content, mtime))

    def test_add_component_records_component_and_blocks(self):
        root = self.app()
        sc.add_component(root, "server", "keel-spring-boot@keel", FIXTURES / "component", dict(VALUES))
        delivered = json.loads((root / ".keel/blocks.json").read_text())["delivered"]
        self.assertEqual(delivered["server/CLAUDE.md"], ["server"])
        self.assertEqual(sc.load_values(root)["components"], {"server": "keel-spring-boot@keel"})


class EnablePluginTests(TempDirTest):
    def test_enable_plugin_adds_enabled_plugins_entry(self):
        root = self.project()
        code, _ = run_cli("enable-plugin", "keel-spring-boot@keel", "--root", str(root))
        self.assertEqual(code, 0)
        enabled = json.loads((root / ".claude/settings.json").read_text())["enabledPlugins"]
        self.assertTrue(enabled["keel-spring-boot@keel"])
        self.assertTrue(enabled["keel-core@keel"])


class CorruptSettingsTests(TempDirTest):
    def test_corrupt_settings_reports_file(self):
        root = self.project()
        (root / ".claude").mkdir(exist_ok=True)
        (root / ".claude/settings.json").write_text("{bad")
        with self.assertRaises(sc.ScaffoldError) as caught:
            sc.enable_plugin(root, "keel-spring-boot@keel")
        self.assertIn(".claude/settings.json", str(caught.exception))
        code, out = run_cli("enable-plugin", "keel-spring-boot@keel", "--root", str(root))
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("ERROR"))
        self.assertIn(".claude/settings.json", out)
        self.assertNotIn("Traceback", out)


class CliTests(TempDirTest):
    def test_cli_new_project_then_add_component(self):
        code, out = run_cli("new-project", "--name", "orders", "--root", str(self.tmp), "--assets", str(FIXTURES))
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads((self.tmp / ".keel/project.json").read_text())["AppName"], "Orders")
        code, out = run_cli("add-component", "server", "--plugin", "keel-spring-boot@keel",
                            "--assets", str(FIXTURES / "component"), "--root", str(self.tmp))
        self.assertEqual(code, 0, out)
        self.assertTrue((self.tmp / "server/build.gradle").exists())

    def test_cli_reports_scaffold_errors_without_traceback(self):
        (self.tmp / "dev.sh").write_text("mine\n")
        code, out = run_cli("new-project", "--name", "orders", "--root", str(self.tmp), "--assets", str(FIXTURES))
        self.assertEqual(code, 1)
        self.assertIn("ERROR", out)



class RealCoreAssetsTests(TempDirTest):
    def test_gitignore_has_worktrees(self):
        root = self.real_project() and self.tmp
        lines = (root / ".gitignore").read_text().splitlines()
        self.assertIn(".worktrees/", lines)

    def real_project(self):
        return sc.new_project(self.tmp, dict(VALUES), CORE_ASSETS)

    def test_real_new_project_passes_keel_specs_check(self):
        files = self.real_project()
        self.assertEqual(specs.check(self.tmp), [])
        for path in files:
            if path.name.endswith(TEXT_SUFFIXES):
                self.assertIsNone(sc.PLACEHOLDER.search(path.read_text()), path)

    def test_real_claude_md_has_all_keel_blocks_and_invariants_section(self):
        self.real_project()
        text = (self.tmp / "CLAUDE.md").read_text()
        for block in ("workflow", "definition-of-done", "quality-gates", "principles", "contracts",
                      "failure-modes", "memory"):
            self.assertIn(f"keel:begin {block}", text)
        self.assertIn("## 1. Product invariants", text)
        self.assertLessEqual(len(text.splitlines()), 200)

    def test_real_settings_reference_stable_with_autoupdate(self):
        self.real_project()
        settings = json.loads((self.tmp / ".claude/settings.json").read_text())
        keel = settings["extraKnownMarketplaces"]["keel"]
        self.assertEqual(keel["source"], {"source": "github", "repo": "AlexanderDavies/keel", "ref": "stable"})
        self.assertTrue(keel["autoUpdate"])
        self.assertTrue(settings["enabledPlugins"]["keel-core@keel"])
        self.assertTrue(settings["enabledPlugins"]["superpowers@claude-plugins-official"])

    def test_routing_md_is_embedded_in_claude_md(self):
        self.real_project()
        routing = (CORE_ASSETS / "routing.md").read_text().strip()
        self.assertIn(routing, (self.tmp / "CLAUDE.md").read_text())

    def test_real_memory_files(self):
        self.real_project()
        self.assertTrue((self.tmp / ".keel/memory/current/.gitkeep").exists())
        self.assertFalse((self.tmp / ".keel/memory/current.md").exists())
        import keel_memory
        self.assertIn("/keel-core:product-design", keel_memory.read_memory(self.tmp))
        attributes = (self.tmp / ".gitattributes").read_text()
        self.assertIn(".keel/memory/[0-9]*.md merge=union", attributes)
        self.assertNotIn("current.md", attributes)

    def test_real_project_is_up_to_date_after_creation(self):
        self.real_project()
        self.assertEqual(sc.upgrade(self.tmp, sc.project_sources(self.tmp, CORE_ASSETS)), [])



SPRING_ASSETS = Path(__file__).resolve().parents[1] / "plugins" / "keel-spring-boot" / "assets" / "component"


class RealServerComponentTests(TempDirTest):
    def test_add_server_component_renders_without_placeholders(self):
        sc.new_project(self.tmp, dict(VALUES), CORE_ASSETS)
        written = sc.add_component(self.tmp, "server", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        self.assertTrue((self.tmp / "server/src/main/java/com/example/orders/OrdersApplication.java").exists())
        self.assertTrue((self.tmp / "server/gradlew").stat().st_mode & 0o111)
        self.assertTrue((self.tmp / ".claude/rules/server/server.md").exists())
        for path in written:
            if path.suffix in (".java", ".gradle", ".yml", ".md", ".xml", ".json", ".sh") or path.name == "Dockerfile":
                self.assertIsNone(sc.PLACEHOLDER.search(path.read_text()), path)
        self.assertIn("| server |", (self.tmp / "docs/specs/product.md").read_text())
        self.assertIn("server:", (self.tmp / ".github/workflows/keel.yml").read_text())
        self.assertEqual(specs.check(self.tmp), [])

    def test_server_build_wires_opentelemetry_from_day_one(self):
        build = (SPRING_ASSETS / "skeleton/build.gradle").read_text()
        for dependency in ("spring-boot-opentelemetry", "spring-boot-micrometer-tracing-opentelemetry",
                           "micrometer-tracing-bridge-otel", "micrometer-registry-otlp",
                           "opentelemetry-exporter-otlp", "opentelemetry-logback-appender-1.0"):
            self.assertIn(dependency, build)
        config = (SPRING_ASSETS / "skeleton/src/main/resources/application.yml").read_text()
        self.assertIn("${OTLP_HTTP_URL:http://localhost:4318}/v1/traces", config)

    def test_server_component_is_up_to_date_after_scaffold(self):
        sc.new_project(self.tmp, dict(VALUES), CORE_ASSETS)
        sc.add_component(self.tmp, "server", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        self.assertEqual(sc.upgrade(self.tmp, sc.component_sources(self.tmp, "server", SPRING_ASSETS)), [])

    def test_new_project_records_the_default_branch(self):
        # Final review I3: lets keel gate find a default branch that is neither main nor master.
        subprocess.run(["git", "init", "-q", "-b", "trunk", str(self.tmp)], check=True)
        sc.new_project(self.tmp, dict(VALUES), CORE_ASSETS)
        self.assertEqual(json.loads((self.tmp / ".keel/project.json").read_text())["default_branch"], "trunk")

    def test_new_project_outside_git_records_no_default_branch(self):
        sc.new_project(self.tmp, dict(VALUES), CORE_ASSETS)
        self.assertNotIn("default_branch", json.loads((self.tmp / ".keel/project.json").read_text()))

    def test_server_is_named_after_the_app(self):
        # Acceptance F9: telemetry's service.name comes from spring.application.name.
        sc.new_project(self.tmp, dict(VALUES), CORE_ASSETS)
        sc.add_component(self.tmp, "server", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        config = (self.tmp / "server/src/main/resources/application.yml").read_text()
        self.assertIn("  application:\n    name: orders\n", config)


if __name__ == "__main__":
    unittest.main()


class KeelSourceTests(TempDirTest):
    def test_keel_repo_env_override(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {"KEEL_REPO": "someone/keel-fork"}):
            self.assertEqual(sc.resolve_keel_repo(None), "someone/keel-fork")
            self.assertEqual(sc.resolve_keel_repo("flag/keel"), "flag/keel")
            code, _ = run_cli("new-project", "--name", "orders", "--root", str(self.tmp))
        self.assertEqual(code, 0)
        values = json.loads((self.tmp / ".keel/project.json").read_text())
        self.assertEqual(values["keel_repo"], "someone/keel-fork")
        self.assertEqual(values["keel_ref"], "stable")
        self.assertIn("someone/keel-fork", (self.tmp / ".github/workflows/keel.yml").read_text())
        env = {k: v for k, v in os.environ.items() if k != "KEEL_REPO"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(sc.resolve_keel_repo(None), "AlexanderDavies/keel")

    def test_keel_ref_flag_is_stored_rendered_and_validated(self):
        code, _ = run_cli("new-project", "--name", "orders", "--root", str(self.tmp), "--keel-ref", "v0.1.0")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads((self.tmp / ".keel/project.json").read_text())["keel_ref"], "v0.1.0")
        self.assertIn("v0.1.0", (self.tmp / ".github/workflows/keel.yml").read_text())
        for bad in ("a b", "x;rm", "$(x)", ""):
            with tempfile.TemporaryDirectory() as other:
                code, out = run_cli("new-project", "--name", "orders", "--root", other, "--keel-ref", bad)
                self.assertEqual(code, 1, bad)
                self.assertIn("keel ref", out)
        for bad in ("-x", "a..b", "x\ny", "a'b"):
            with self.assertRaises(sc.ScaffoldError):
                sc.validate_keel_ref(bad)
        sc.validate_keel_ref("0123456789abcdef0123456789abcdef01234567")


class StoredKeelSourceTests(TempDirTest):
    def corrupt(self, key, value):
        self.project()
        path = self.tmp / ".keel/project.json"
        data = json.loads(path.read_text())
        data[key] = value
        path.write_text(json.dumps(data))
        return (self.tmp / ".github/workflows/keel.yml").read_bytes()

    def test_upgrade_and_add_component_reject_unsafe_stored_source(self):
        for key in ("keel_ref", "keel_repo"):
            with self.subTest(key=key):
                with tempfile.TemporaryDirectory() as tmp:
                    self.tmp = Path(tmp)
                    before = self.corrupt(key, "'; cmd; '")
                    code, out = run_cli("upgrade", "--root", str(self.tmp), "--assets", str(FIXTURES))
                    self.assertEqual(code, 1, out)
                    self.assertIn("project.json", out)
                    self.assertEqual((self.tmp / ".github/workflows/keel.yml").read_bytes(), before)
                    code, out = run_cli("add-component", "server", "--plugin", "p@keel", "--assets",
                                        str(FIXTURES / "component"), "--root", str(self.tmp))
                    self.assertEqual(code, 1, out)
                    self.assertIn("project.json", out)
                    self.assertEqual((self.tmp / ".github/workflows/keel.yml").read_bytes(), before)
                    self.assertFalse((self.tmp / "server").exists())
