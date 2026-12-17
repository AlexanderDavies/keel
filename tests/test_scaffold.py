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


    def test_add_component_accepts_a_chosen_folder(self):
        root = self.project()
        sc.add_component(root, "api", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        self.assertTrue((root / "api/build.gradle").exists())
        self.assertTrue((root / ".claude/rules/api/server.md").exists())
        project = json.loads((root / ".keel/project.json").read_text())
        self.assertEqual(project["components"], {"api": "keel-spring-boot@keel"})

    def test_two_components_of_one_stack(self):
        root = self.project()
        sc.add_component(root, "api", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        sc.add_component(root, "worker", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        self.assertTrue((root / "api").is_dir() and (root / "worker").is_dir())
        project = json.loads((root / ".keel/project.json").read_text())
        self.assertEqual(project["components"],
                         {"api": "keel-spring-boot@keel", "worker": "keel-spring-boot@keel"})

    def test_ports_default_then_next_free(self):
        root = self.project()
        sc.add_component(root, "api", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        sc.add_component(root, "worker", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        project = json.loads((root / ".keel/project.json").read_text())
        self.assertEqual(project["ports"], {"api": {"http": 8080}, "worker": {"http": 8081}})
        yml = (root / "worker/src/main/resources/application.yml").read_text()
        self.assertIn("${SERVER_PORT:8081}", yml)

    def test_ports_skip_every_recorded_port(self):
        project = {"ports": {"x": {"a": 8080, "b": 8081}, "y": {"c": 8082}}}
        self.assertEqual(sc.allocate_ports(project, {"http": 8080}), {"http": 8083})

    def test_stack_facts_recorded(self):
        root = self.project()
        sc.add_component(root, "api", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        project = json.loads((root / ".keel/project.json").read_text())
        self.assertEqual(project["stacks"]["api"],
                         {"kind": "spring-boot", "wires": {"postgres": "keel-spring-boot:wire-postgres",
                                                           "otel": "keel-spring-boot:wire-otel",
                                                           "kafka": "keel-spring-boot:wire-kafka",
                                                       "keycloak": "keel-spring-boot:wire-keycloak"}})

    def test_server_wires_kafka(self):
        root = self.project()
        sc.add_component(root, "api", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        project = json.loads((root / ".keel/project.json").read_text())
        self.assertEqual(project["stacks"]["api"]["wires"]["kafka"], "keel-spring-boot:wire-kafka")

    def test_server_wires_keycloak(self):
        root = self.project()
        sc.add_component(root, "api", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        project = json.loads((root / ".keel/project.json").read_text())
        self.assertEqual(project["stacks"]["api"]["wires"]["keycloak"], "keel-spring-boot:wire-keycloak")
        skill = Path(__file__).resolve().parents[1] / "plugins/keel-spring-boot/skills/wire-keycloak/SKILL.md"
        self.assertTrue(skill.is_file(), "the recorded wiring skill exists")

    def test_server_telemetry_defaults(self):
        root = self.project()
        sc.add_component(root, "api", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        yml = (root / "api/src/main/resources/application.yml").read_text()
        endpoint = "${OTEL_EXPORTER_OTLP_ENDPOINT:${OTLP_HTTP_URL:http://localhost:4318}}"
        for signal in ("metrics", "traces", "logs"):
            self.assertIn("%s/v1/%s" % (endpoint, signal), yml)
        self.assertNotIn("url: ${OTLP_HTTP_URL", yml)
        self.assertIn("service.name: ${OTEL_SERVICE_NAME:api}", yml)
        self.assertIn("service.namespace: orders", yml)
        self.assertNotIn("service.name: ${spring.application.name}", yml)
        self.assertIn("base-time-unit: seconds", yml)
        self.assertNotIn("percentiles-histogram", yml)
        for meter in ("http.server.requests", "http.server.request.duration"):
            self.assertIn("%s: 5ms,10ms,25ms,50ms,75ms,100ms,250ms,500ms,750ms,1s,2500ms,5s,7500ms,10s" % meter, yml)
        project = json.loads((root / ".keel/project.json").read_text())
        self.assertEqual(project["stacks"]["api"]["wires"]["otel"], "keel-spring-boot:wire-otel")
        # Fail-open must hold even when the shell exports the standard variable: test properties outrank it.
        ping = (root / "api/src/integrationTest/java/com/example/orders/PingIntegrationTest.java").read_text()
        self.assertIn('"OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:1"', ping)

    def test_stack_facts_render_nested_strings(self):
        root = self.project()
        assets = self.tmp / "assets-nested"
        assets.mkdir()
        (assets / "stack.json").write_text(json.dumps(
            {"component": "db", "kind": "x", "roles": {"app": "{{app_name}}_app"}, "list": ["{{component}}"]}))
        sc.add_component(root, "db", "keel-x@keel", assets, dict(VALUES))
        project = json.loads((root / ".keel/project.json").read_text())
        self.assertEqual(project["stacks"]["db"],
                         {"kind": "x", "roles": {"app": "orders_app"}, "list": ["db"]})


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

    def test_component_name_rules(self):
        root = self.project()
        for bad in ("Api", "api/v2", "-api", "docs", "specs", ".github", "", "api\n", "../escaped"):
            with self.assertRaises(sc.ScaffoldError, msg=repr(bad)):
                sc.validate_component_name(root, bad)
        (root / "db").write_text("mine\n")
        with self.assertRaises(sc.ScaffoldError) as ctx:
            sc.validate_component_name(root, "db")
        self.assertIn("db", str(ctx.exception))
        (root / "build").mkdir()
        with self.assertRaises(sc.ScaffoldError) as ctx:
            sc.validate_component_name(root, "build")
        self.assertIn("build", str(ctx.exception))
        sc.validate_component_name(root, "api")

    def test_bad_component_name_writes_nothing(self):
        root = self.project()
        before = snapshot(root)
        for bad in ("../escaped", "server\n", "docs"):
            with self.assertRaises(sc.ScaffoldError):
                sc.add_component(root, bad, "keel-spring-boot@keel", FIXTURES / "component", dict(VALUES))
        self.assertEqual(snapshot(root), before)
        self.assertFalse((root.parent / "escaped").exists())

    def test_suggest_component_name(self):
        root = self.project()
        self.assertEqual(sc.suggest_component_name(root, "db"), "db")
        (root / "db").mkdir()
        self.assertEqual(sc.suggest_component_name(root, "db"), "db-2")
        (root / "db-2").mkdir()
        self.assertEqual(sc.suggest_component_name(root, "db"), "db-3")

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

    def test_cli_suggest_component(self):
        sc.new_project(self.tmp, dict(VALUES), FIXTURES)
        (self.tmp / "server").mkdir()
        code, out = run_cli("suggest-component", "--assets", str(FIXTURES / "component"), "--root", str(self.tmp))
        self.assertEqual(code, 0, out)
        self.assertEqual(out.strip(), "server-2")

    def _layout(self, base, names):
        for name in names:
            (base / name / "assets/component").mkdir(parents=True)
            (base / name / "assets/component/stack.json").write_text('{"component": "db"}')

    def test_stack_assets_repo_layout(self):
        core = self.tmp / "plugins/keel-core"
        core.mkdir(parents=True)
        self._layout(self.tmp / "plugins", ["keel-postgres"])
        self.assertEqual(sc.stack_assets(core, "keel-postgres@keel"),
                         (self.tmp / "plugins/keel-postgres/assets/component").resolve())
        self.assertIsNone(sc.stack_assets(core, "keel-nothing@keel"))

    def test_stack_assets_cache_layout_newest_version_wins(self):
        import os
        cache = self.tmp / "cache/keel"
        core = cache / "keel-core/0.1.1"
        core.mkdir(parents=True)
        self._layout(cache / "keel-postgres", ["0.1.0", "0.2.0"])
        os.utime(cache / "keel-postgres/0.1.0", (1000, 1000))
        os.utime(cache / "keel-postgres/0.2.0", (2000, 2000))
        self.assertEqual(sc.stack_assets(core, "keel-postgres@keel"),
                         (cache / "keel-postgres/0.2.0/assets/component").resolve())

    def test_cli_suggest_component_by_plugin_and_not_found(self):
        sc.new_project(self.tmp, dict(VALUES), FIXTURES)
        core = self.tmp / "plugins/keel-core"
        core.mkdir(parents=True)
        (self.tmp / "plugins/keel-spring-boot").mkdir()
        (self.tmp / "plugins/keel-spring-boot/assets").mkdir()
        shutil_copy = __import__("shutil").copytree
        shutil_copy(FIXTURES / "component", self.tmp / "plugins/keel-spring-boot/assets/component")
        original = sc.CORE_ROOT
        sc.CORE_ROOT = core
        try:
            code, out = run_cli("suggest-component", "--plugin", "keel-spring-boot@keel", "--root", str(self.tmp))
            self.assertEqual((code, out.strip()), (0, "server"), out)
            code, out = run_cli("suggest-component", "--plugin", "keel-nothing@keel", "--root", str(self.tmp))
            self.assertEqual(code, 1)
            self.assertIn("ERROR", out)
            self.assertIn("keel-nothing@keel", out)
        finally:
            sc.CORE_ROOT = original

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
PG_ASSETS = Path(__file__).resolve().parents[1] / "plugins" / "keel-postgres" / "assets" / "component"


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
        self.assertIn("${OTEL_EXPORTER_OTLP_ENDPOINT:${OTLP_HTTP_URL:http://localhost:4318}}/v1/traces", config)
        readme = " ".join((SPRING_ASSETS / "skeleton/README.md").read_text().split())
        self.assertIn("`OTEL_EXPORTER_OTLP_ENDPOINT` (falling back to `OTLP_HTTP_URL`", readme)
        self.assertIn("`OTEL_SERVICE_NAME` overrides it", readme)
        self.assertNotIn("${OTLP_HTTP_URL:-", readme)

    def test_server_image_is_layered_pinned_non_root_and_built_in_ci(self):
        # Adoption issue 24: tooling-and-release §20.1 asks for a multi-stage, layered, non-root image on a pinned
        # JRE, and the architecture checklist for an image build in CI; the skeleton had one stage, the fat jar and
        # a floating tag, and the CI job built no image.
        dockerfile = (SPRING_ASSETS / "skeleton/Dockerfile").read_text()
        bases = re.findall(r"^FROM (\S+)", dockerfile, re.MULTILINE)
        self.assertEqual(len(bases), 2, bases)
        for base in bases:
            self.assertRegex(base, r"^eclipse-temurin:25\.[0-9._]+-jre@sha256:[0-9a-f]{64}$")
        self.assertIn("-Djarmode=tools -jar application.jar extract --layers", dockerfile)
        for layer in ("dependencies", "spring-boot-loader", "snapshot-dependencies", "application"):
            self.assertIn(f"COPY --from=layers /build/extracted/{layer}/ ./", dockerfile)
        self.assertRegex(dockerfile, r"(?m)^USER 1001$")
        self.assertIn('"-XX:MaxRAMPercentage=75", "-XX:+ExitOnOutOfMemoryError"', dockerfile)
        self.assertEqual((SPRING_ASSETS / "skeleton/.dockerignore").read_text().split("\n")[-2:],
                         ["!build/libs/*.jar", ""])
        job = (SPRING_ASSETS / "ci-job.yml").read_text()
        self.assertIn("./gradlew bootJar", job)
        self.assertIn('docker build -t "{{component}}:${GITHUB_SHA::12}" .', job)
        self.assertIn('uid="$(docker run --rm --entrypoint id "{{component}}:${GITHUB_SHA::12}" -u)"', job)
        self.assertIn('test -n "$uid" && test "$uid" != 0', job)
        skill = " ".join((Path(__file__).resolve().parents[1] / "plugins/keel-spring-boot/skills/"
                          "tooling-and-release/SKILL.md").read_text().split())
        self.assertIn("`java -Djarmode=tools -jar application.jar extract --layers`", skill)
        self.assertIn("pinned by version and digest", skill)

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
        # Acceptance F9: spring.application.name is the app name (telemetry's service.name is the component folder,
        # `${OTEL_SERVICE_NAME:<folder>}`, with service.namespace the app name).
        sc.new_project(self.tmp, dict(VALUES), CORE_ASSETS)
        sc.add_component(self.tmp, "server", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        config = (self.tmp / "server/src/main/resources/application.yml").read_text()
        self.assertIn("  application:\n    name: orders\n", config)


SPRING_011 = FIXTURES / "spring-0.1.1"
FOLDER_LITERAL = re.compile(r"\bserver/|['\"]server['\"]|^\s+server:?$|^\| server ", re.MULTILINE)


def _texts(folder):
    for path in sorted(p for p in Path(folder).rglob("*") if p.is_file()):
        try:
            yield path, path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue


class ComponentFolderTests(TempDirTest):
    def add(self, *names):
        sc.new_project(self.tmp, dict(VALUES), CORE_ASSETS)
        for name in names:
            sc.add_component(self.tmp, name, "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        return self.tmp

    def test_assets_render_the_chosen_folder(self):
        root = self.add("api", "worker")
        texts = {str(p.relative_to(root)): t for folder in (root / "api", root / ".claude/rules/api")
                 for p, t in _texts(folder)}
        dev_block = sc.blocks((root / "dev.sh").read_text())["components"]
        ci_block = sc.blocks((root / ".github/workflows/keel.yml").read_text())["components"]
        texts.update({"dev.sh": dev_block, "keel.yml": ci_block,
                      "product.md": sc.blocks((root / "docs/specs/product.md").read_text())["component-map"]})
        for rel, text in texts.items():
            if rel.endswith("application.yml"):
                text = "\n".join(line for line in text.splitlines()
                                 if line != "server:" and "http.server.requests" not in line)
            self.assertIsNone(FOLDER_LITERAL.search(text), rel)
        self.assertTrue((root / ".claude/rules/api/server.md").read_text().startswith('---\npaths: ["api/**"]\n'))
        self.assertEqual(dev_block.split(), ["api", "worker"])
        self.assertEqual(re.findall(r"^  (\S+):$", ci_block, re.MULTILINE), ["api", "worker"])
        self.assertEqual(re.findall(r"working-directory: (\S+)$", ci_block, re.MULTILINE), ["api", "worker"])
        self.assertIn("| api |", texts["product.md"])

    def test_upgrade_existing_server_project_unchanged(self):
        root = self.tmp
        sc.new_project(root, dict(VALUES), CORE_ASSETS)
        sc.add_component(root, "server", "keel-spring-boot@keel", SPRING_011, dict(VALUES))
        project_path = root / ".keel/project.json"
        project = json.loads(project_path.read_text())
        project.pop("stacks", None)
        project.pop("ports", None)
        project_path.write_text(json.dumps(project, indent=2, sort_keys=True) + "\n")
        rules_before = (root / ".claude/rules/server/server.md").read_text()
        claude_before = (root / "server/CLAUDE.md").read_bytes()

        report = sc.upgrade(root, sc.project_sources(root, CORE_ASSETS)
                            + sc.component_sources(root, "server", SPRING_ASSETS))

        for path, text in _texts(root):
            self.assertIsNone(sc.PLACEHOLDER.search(text), path)  # GitHub's ${{ ... }} is not a Keel placeholder
        rules = (root / ".claude/rules/server/server.md").read_text()
        # The server-rules block legitimately gained the "Load before editing" list; nothing else changed.
        self.assertIn("Load before editing", rules)
        self.assertEqual(rules.replace(sc.blocks(rules)["server-rules"], ""),
                         rules_before.replace(sc.blocks(rules_before)["server-rules"], ""))
        self.assertEqual(sc.blocks(rules)["server-rules"].split("Load before editing")[0].rstrip().splitlines(),
                         sc.blocks(rules_before)["server-rules"].split("Full rules:")[0].rstrip().splitlines())
        self.assertEqual((root / "server/CLAUDE.md").read_bytes(), claude_before)
        self.assertEqual([line for line in report if "server/" in line],
                         ["updated .claude/rules/server/server.md: server-rules"])
        self.assertTrue(rules.startswith('---\npaths: ["server/**"]\n'))
        self.assertIn("server/", sc.blocks(rules)["server-rules"])
        project = json.loads(project_path.read_text())
        self.assertEqual(project["stacks"]["server"],
                         {"kind": "spring-boot", "wires": {"postgres": "keel-spring-boot:wire-postgres",
                                                           "otel": "keel-spring-boot:wire-otel",
                                                           "kafka": "keel-spring-boot:wire-kafka",
                                                       "keycloak": "keel-spring-boot:wire-keycloak"}})
        self.assertEqual(project["ports"]["server"], {"http": 8080})
        self.assertFalse([line for line in report if "missing" in line or "needs migration" in line], report)

    def _project_011(self):
        """A 0.1.1 project: `server/` and a components map, no `stacks` or `ports`, no upgrade run."""
        root = self.tmp
        sc.new_project(root, dict(VALUES), CORE_ASSETS)
        sc.add_component(root, "server", "keel-spring-boot@keel", SPRING_011, dict(VALUES))
        project_path = root / ".keel/project.json"
        project = json.loads(project_path.read_text())
        project.pop("stacks", None)
        project.pop("ports", None)
        project_path.write_text(json.dumps(project, indent=2, sort_keys=True) + "\n")
        return root, project_path

    def test_add_database_to_011_project_offers_the_server(self):
        import keel_components as kc
        root, project_path = self._project_011()
        server_before = {p: p.read_bytes() for p in (root / "server").rglob("*") if p.is_file()}
        rules_before = (root / ".claude/rules/server/server.md").read_bytes()
        sc.add_component(root, "db", "keel-postgres@keel", PG_ASSETS, dict(VALUES))
        project = json.loads(project_path.read_text())
        self.assertEqual(project["stacks"]["server"],
                         {"kind": "spring-boot", "wires": {"postgres": "keel-spring-boot:wire-postgres",
                                                           "otel": "keel-spring-boot:wire-otel",
                                                           "kafka": "keel-spring-boot:wire-kafka",
                                                       "keycloak": "keel-spring-boot:wire-keycloak"}})
        self.assertEqual(project["ports"]["server"], {"http": 8080})
        self.assertEqual(kc.candidates(root, "db"), [("server", "keel-spring-boot:wire-postgres")])
        kc.record_wiring(root, "db", "server")
        self.assertEqual(kc.wiring(root), {"db": "server"})
        # The backfill records facts only: the existing component's files are untouched.
        self.assertEqual({p: p.read_bytes() for p in (root / "server").rglob("*") if p.is_file()}, server_before)
        self.assertEqual((root / ".claude/rules/server/server.md").read_bytes(), rules_before)

    def test_add_second_server_to_011_project_takes_the_next_port(self):
        root, project_path = self._project_011()
        sc.add_component(root, "worker", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        ports = json.loads(project_path.read_text())["ports"]
        self.assertEqual(ports, {"server": {"http": 8080}, "worker": {"http": 8081}})

    def test_upgrade_renders_each_component_with_its_own_folder(self):
        root = self.add("api", "worker")
        for name in ("api", "worker"):
            path = root / ".claude/rules" / name / "server.md"
            path.write_text(sc._replace(path.read_text(), {"server-rules": "edited by hand\n"}))
        report = sc.upgrade(root, sc.component_sources(root, "api", SPRING_ASSETS)
                            + sc.component_sources(root, "worker", SPRING_ASSETS))
        self.assertIn("updated .claude/rules/api/server.md: server-rules", report)
        for name in ("api", "worker"):
            block = sc.blocks((root / ".claude/rules" / name / "server.md").read_text())["server-rules"]
            self.assertIn(f"(listed in {name}/CLAUDE.md)", block)
            self.assertNotIn("edited by hand", block)

    def test_state_check_does_not_write_project_json(self):
        root = self.tmp
        sc.new_project(root, dict(VALUES), CORE_ASSETS)
        sc.add_component(root, "server", "keel-spring-boot@keel", SPRING_011, dict(VALUES))
        project_path = root / ".keel/project.json"
        project = json.loads(project_path.read_text())
        project.pop("stacks", None)
        project.pop("ports", None)
        project_path.write_text(json.dumps(project, indent=2, sort_keys=True) + "\n")
        before = project_path.read_text()
        import keel_state
        current = keel_state.project_state(root, CORE_ASSETS.parent, component_assets={"server": SPRING_ASSETS})
        self.assertEqual(project_path.read_text(), before)
        self.assertEqual(current.problems, [])
        # Only the server-rules block is stale: it gained the "Load before editing" list since 0.1.1.
        self.assertEqual(current.pending_upgrade, [".claude/rules/server/server.md (server-rules)"])


def app_assets(where: Path) -> Path:
    """A minimal `role: "app"` stack: a skeleton that uses {{bundle_id}} and two project files."""
    assets = where / "ios" / "assets" / "component"
    files = {
        "stack.json": json.dumps({
            "component": "app", "kind": "ios", "role": "app", "source_dir": "app", "ports": {},
            "wires": {"keycloak": "keel-ios:wire-keycloak"}, "calls": {"spring-boot": "keel-ios:wire-server"},
            "block_files": ["scripts/check-layers"], "bundle_id": "{{bundle_id}}",
            "project_files": {"docs/contracts/ping.md": "contracts/ping.md",
                              "docs/contracts/fixtures/home-ping-response-ok.json":
                                  "contracts/fixtures/home-ping-response-ok.json"},
            "project_file_endpoints": {"docs/contracts/ping.md": "GET /v1/ping"}}),
        "skeleton/project.yml": "name: {{AppName}}\nbundleIdPrefix: {{bundle_id}}\n",
        "skeleton/scripts/check-layers": "#!/usr/bin/env python3\n# keel:begin layers\n# {{bundle_id}}\n# keel:end layers\n",
        "contracts/ping.md": "# GET /v1/ping ({{app_name}})\n",
        "contracts/fixtures/home-ping-response-ok.json": '{"data": {"status": "ok"}, "errors": null, "traceId": "t"}\n',
    }
    for rel, text in files.items():
        (assets / rel).parent.mkdir(parents=True, exist_ok=True)
        (assets / rel).write_text(text)
    return assets


class AppComponentTests(TempDirTest):
    BUNDLE = "com.example.orders.app"

    def setUp(self):
        super().setUp()
        assets_dir = tempfile.TemporaryDirectory()
        self.addCleanup(assets_dir.cleanup)
        self.assets = app_assets(Path(assets_dir.name))

    def add(self, root, **inputs):
        report = []
        written = sc.add_component(root, "app", "keel-ios@keel", self.assets, dict(sc.load_values(root), **inputs),
                                   report=report)
        return written, report

    def test_value_bundle_id(self):
        root = self.project()
        self.add(root, bundle_id=self.BUNDLE)
        self.assertEqual((root / "app/project.yml").read_text(), f"name: Orders\nbundleIdPrefix: {self.BUNDLE}\n")
        record = sc.load_values(root)["stacks"]["app"]
        self.assertEqual(record["bundle_id"], self.BUNDLE)
        self.assertEqual(record["calls"], {"spring-boot": "keel-ios:wire-server"})
        self.assertEqual(record["role"], "app")
        self.assertNotIn("project_files", record)
        self.assertNotIn("project_file_endpoints", record)
        self.assertNotIn("bundle_id", {k for k in sc.load_values(root) if k != "stacks"})

    def test_bad_bundle_id_writes_nothing(self):
        root = self.project()
        before = snapshot(root)
        for bad in ("com..x", "1com.x", "orders", "com.example.", "com.ex ample"):
            with self.assertRaises(sc.ScaffoldError, msg=bad) as caught:
                self.add(root, bundle_id=bad)
            self.assertIn("reverse-DNS", str(caught.exception))
            self.assertIn(repr(bad), str(caught.exception))
            self.assertEqual(snapshot(root), before)

    def test_missing_bundle_id_is_unknown_placeholder(self):
        root = self.project()
        before = snapshot(root)
        with self.assertRaises(sc.ScaffoldError) as caught:
            self.add(root)
        self.assertIn("unknown placeholder {{bundle_id}}", str(caught.exception))
        self.assertEqual(snapshot(root), before)
        # Even when only the record (not a template) uses it.
        (self.assets / "skeleton/project.yml").write_text("name: {{AppName}}\n")
        (self.assets / "skeleton/scripts/check-layers").write_text("#!/usr/bin/env python3\n")
        with self.assertRaises(sc.ScaffoldError) as caught:
            self.add(root)
        self.assertIn("unknown placeholder {{bundle_id}}", str(caught.exception))
        self.assertEqual(snapshot(root), before)

    def test_cli_value(self):
        root = self.project()
        add = ("add-component", "app", "--plugin", "keel-ios@keel", "--assets", str(self.assets), "--root", str(root))
        for bad, expected in ((("--value", "bundle_id"), "NAME=VALUE"),
                              (("--value", "bundle-id=x"), "NAME=VALUE"),
                              (("--value", "app_name=x"), "app_name"),
                              (("--value", "component=x"), "component"),
                              (("--value", "bundle_id=orders"), "reverse-DNS")):
            code, out = run_cli(*add, *bad)
            self.assertEqual(code, 1, out)
            self.assertTrue(out.startswith("ERROR"), out)
            self.assertIn(expected, out)
            self.assertFalse((root / "app").exists())
        code, out = run_cli(*add, "--value", f"bundle_id={self.BUNDLE}")
        self.assertEqual(code, 0, out)
        self.assertIn("WROTE docs/contracts/ping.md (was missing)", out.splitlines())
        self.assertIn("WROTE docs/contracts/fixtures/home-ping-response-ok.json (was missing)", out.splitlines())
        self.assertEqual(sc.load_values(root)["stacks"]["app"]["bundle_id"], self.BUNDLE)

    def test_project_files_only_when_missing(self):
        root = self.project()
        mine = root / "docs/contracts/ping.md"
        mine.parent.mkdir(parents=True, exist_ok=True)
        mine.write_bytes(b"# my ping contract\n")
        written, report = self.add(root, bundle_id=self.BUNDLE)
        self.assertEqual(mine.read_bytes(), b"# my ping contract\n")
        fixture = root / "docs/contracts/fixtures/home-ping-response-ok.json"
        self.assertEqual(json.loads(fixture.read_text())["data"], {"status": "ok"})
        self.assertIn(fixture, written)
        self.assertNotIn(mine, written)
        self.assertEqual(report, ["WROTE docs/contracts/fixtures/home-ping-response-ok.json (was missing)"])
        mine.unlink()
        sc.add_component(root, "app2", "keel-ios@keel", self.assets,
                         dict(sc.load_values(root), bundle_id=self.BUNDLE + "2"))
        self.assertEqual(mine.read_text(), "# GET /v1/ping (orders)\n")

    def test_project_contract_for_the_endpoint_is_kept(self):
        """A4: a project whose own contract already specifies `GET /v1/ping` gets no second one."""
        root = self.project()
        contracts = root / "docs/contracts"
        contracts.mkdir(parents=True, exist_ok=True)
        (contracts / "README.md").write_text("| `ping.md` | `GET /v1/ping` |\n")  # an index is not a contract
        theirs = contracts / "slice0-ping.md"
        theirs.write_text("# Ping\n\n`GET /v1/ping` · auth: none\n")
        written, report = self.add(root, bundle_id=self.BUNDLE)
        self.assertFalse((contracts / "ping.md").exists())
        self.assertEqual(theirs.read_text(), "# Ping\n\n`GET /v1/ping` · auth: none\n")
        self.assertEqual(report, [
            "KEPT docs/contracts/slice0-ping.md: it specifies `GET /v1/ping`, so docs/contracts/ping.md was not written",
            "WROTE docs/contracts/fixtures/home-ping-response-ok.json (was missing)"])

    def test_readme_alone_does_not_count_as_the_contract(self):
        root = self.project()
        contracts = root / "docs/contracts"
        contracts.mkdir(parents=True, exist_ok=True)
        (contracts / "README.md").write_text("| `ping.md` | `GET /v1/ping` |\n")
        (contracts / "orders.md").write_text("`GET /v1/orders` · auth: required\n")
        self.add(root, bundle_id=self.BUNDLE)
        self.assertEqual((contracts / "ping.md").read_text(), "# GET /v1/ping (orders)\n")

    def test_project_files_must_stay_inside(self):
        root = self.project()
        facts = json.loads((self.assets / "stack.json").read_text())
        for bad in ({"../outside.md": "contracts/ping.md"}, {"docs/x.md": "../../../etc/hosts"},
                    {"/tmp/x.md": "contracts/ping.md"}):
            (self.assets / "stack.json").write_text(json.dumps(dict(facts, project_files=bad)))
            before = snapshot(root)
            with self.assertRaises(sc.ScaffoldError):
                self.add(root, bundle_id=self.BUNDLE)
            self.assertEqual(snapshot(root), before)

    def test_app_upgrade_and_later_components_use_recorded_bundle_id(self):
        root = self.project()
        self.add(root, bundle_id=self.BUNDLE)
        self.assertEqual(sc.upgrade(root, sc.component_sources(root, "app", self.assets)), [])
        stored = sc.load_values(root)
        self.assertIs(sc._backfilled(stored, "app", self.assets), stored)
        sc.add_component(root, "api", "keel-spring-boot@keel", SPRING_ASSETS, dict(sc.load_values(root)))
        self.assertEqual(sc.load_values(root)["stacks"]["app"]["bundle_id"], self.BUNDLE)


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
