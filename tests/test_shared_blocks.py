"""A shared component's Keel-owned blocks, rendered from the recorded clients (no Docker involved)."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "keel-core" / "lib"))

import keel_components as kc  # noqa: E402
import keel_scaffold as sc  # noqa: E402

CORE_ASSETS = ROOT / "plugins" / "keel-core" / "assets"
PG_ASSETS = ROOT / "plugins" / "keel-postgres" / "assets" / "component"
OTEL_ASSETS = ROOT / "tests" / "fixtures" / "assets" / "shared-otel"
VALUES = {"app_name": "order-hub", "AppName": "OrderHub", "base_pkg": "com.example.orderhub",
          "keel_repo": "AlexanderDavies/keel", "keel_ref": "stable"}
PIPELINE = ("    metrics/infra:\n"
            "      receivers:\n"
            "{ids}"
            "      processors: [memory_limiter, batch]\n"
            "      exporters: [otlp_http]\n")
PROJECT_PROCESSOR = "processors:\n  attributes/mine:\n    actions: []\n"


def check_indentation(test, text):
    """Structural YAML check: two-space steps, and a line only goes deeper under a line that opens a map."""
    previous = None
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        test.assertEqual(indent % 2, 0, f"line {number}: odd indent: {line!r}")
        test.assertNotIn("\t", line[:indent], f"line {number}: tab indent")
        if previous is not None and indent > previous[0]:
            test.assertTrue(previous[1].endswith(":"), f"line {number}: deeper than a non-map line: {line!r}")
            test.assertEqual(indent, previous[0] + 2, f"line {number}: indented more than one step: {line!r}")
        previous = (indent, stripped)


class SharedBlocksTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        sc.new_project(self.root, dict(VALUES), CORE_ASSETS)
        for folder in ("orders-db", "billing-db"):
            sc.add_component(self.root, folder, "keel-postgres@keel", PG_ASSETS, dict(VALUES))
        sc.add_component(self.root, "obs", "keel-otel@keel", OTEL_ASSETS, dict(VALUES))
        self.collector = self.root / "obs" / "collector.yaml"

    def tearDown(self):
        self._tmp.cleanup()

    def record(self, clients):
        return kc.record_shared(self.root, "obs", clients, assets=OTEL_ASSETS)[0]

    def edit_project(self, change):
        path = self.root / ".keel/project.json"
        project = json.loads(path.read_text())
        change(project)
        path.write_text(json.dumps(project, indent=2, sort_keys=True) + "\n")

    def refresh(self):
        return sc.upgrade(self.root, sc.component_sources(self.root, "obs", OTEL_ASSETS))

    def port(self, folder):
        return json.loads((self.root / ".keel/project.json").read_text())["ports"][folder]["postgres"]

    def receiver(self, folder):
        sql = "order_hub"
        return (f"  postgresql/{folder}:\n"
                f"    endpoint: host.docker.internal:{self.port(folder)}\n"
                "    transport: tcp\n"
                f"    username: {sql}_monitor\n"
                "    password: local-only-monitor\n"
                f"    databases: [{sql}]\n"
                "    collection_interval: 15s\n"
                "    tls:\n"
                "      insecure: true\n")

    def blocks(self):
        return sc.blocks(self.collector.read_text())

    def test_blocks_zero_one_two_clients(self):
        self.assertEqual(self.record([]), [])
        text = self.collector.read_text()
        self.assertEqual(self.blocks(), {"otel-receivers": "\n", "otel-pipelines": "\n"})
        self.assertNotIn("metrics/infra", text)
        check_indentation(self, text)

        self.assertEqual(self.record(["orders-db"]), ["orders-db"])
        text = self.collector.read_text()
        self.assertEqual(self.blocks()["otel-receivers"], self.receiver("orders-db"))
        self.assertIn("host.docker.internal:5432", text)
        self.assertEqual(self.blocks()["otel-pipelines"], PIPELINE.format(ids="        - postgresql/orders-db\n"))
        check_indentation(self, text)

        self.assertEqual(self.record(["billing-db"]), ["billing-db"])
        text = self.collector.read_text()
        self.assertEqual(self.blocks()["otel-receivers"], self.receiver("orders-db") + self.receiver("billing-db"))
        self.assertIn("host.docker.internal:5433", text)
        self.assertEqual(self.blocks()["otel-pipelines"], PIPELINE.format(
            ids="        - postgresql/orders-db\n        - postgresql/billing-db\n"))
        self.assertEqual(text.count("metrics/infra:"), 1)
        check_indentation(self, text)

    def test_project_edits_survive(self):
        self.collector.write_text(self.collector.read_text().replace("processors:\n", PROJECT_PROCESSOR, 1))
        self.record(["orders-db"])
        self.assertIn(PROJECT_PROCESSOR, self.collector.read_text())
        self.assertIn("postgresql/orders-db:", self.collector.read_text())

        self.refresh()
        self.assertIn(PROJECT_PROCESSOR, self.collector.read_text())

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sc.main(["upgrade", "--root", str(self.root), "--assets", str(CORE_ASSETS),
                            "--component", "obs", str(OTEL_ASSETS)])
        self.assertEqual(code, 0, buffer.getvalue())
        text = self.collector.read_text()
        self.assertIn(PROJECT_PROCESSOR, text)
        self.assertIn("postgresql/orders-db:", text)
        for source in sc.component_sources(self.root, "obs", OTEL_ASSETS):
            values = dict(sc.load_values(self.root), **source.values)
            self.assertEqual(sc.stale_blocks(source.project_file.read_text(), source.template_file.read_text(),
                                             source.routing, values), [], source.project_file)
        check_indentation(self, text)

    def test_record_without_docker(self):
        empty = self.root / "no-docker-bin"
        empty.mkdir()
        with mock.patch.dict(os.environ, {"PATH": str(empty)}):
            self.assertEqual(self.record(["orders-db", "billing-db"]), ["billing-db", "orders-db"])
        self.assertIn("postgresql/billing-db:", self.blocks()["otel-receivers"])
        self.assertIn("- postgresql/billing-db", self.blocks()["otel-pipelines"])

    def test_record_finds_the_shared_plugin_assets(self):
        plugins = self.root / "plugins-layout"
        (plugins / "keel-core").mkdir(parents=True)
        (plugins / "keel-otel" / "assets").mkdir(parents=True)
        (plugins / "keel-otel" / "assets" / "component").symlink_to(OTEL_ASSETS)
        with mock.patch.object(sc, "CORE_ROOT", plugins / "keel-core"):
            kc.record_shared(self.root, "obs", ["orders-db"])
        self.assertIn("postgresql/orders-db:", self.blocks()["otel-receivers"])

    def test_deleted_client_dropped(self):
        self.record(["orders-db", "billing-db"])
        shutil.rmtree(self.root / "billing-db")
        self.assertEqual(self.refresh(), ["updated obs/collector.yaml: otel-receivers, otel-pipelines"])
        self.assertEqual(self.blocks()["otel-receivers"], self.receiver("orders-db"))
        self.assertEqual(self.blocks()["otel-pipelines"], PIPELINE.format(ids="        - postgresql/orders-db\n"))

    def test_old_style_client_skipped_and_refused(self):
        def drop_monitor(project):
            del project["stacks"]["billing-db"]["roles"]["monitor"]
            del project["stacks"]["orders-db"]["database"]
        self.edit_project(drop_monitor)
        before = (self.root / ".keel/project.json").read_bytes()
        for client in ("billing-db", "orders-db"):
            with self.assertRaises(sc.ScaffoldError) as caught:
                self.record([client])
            self.assertIn(f"`{client}` was added before Keel recorded a monitor role", str(caught.exception))
            self.assertIn("re-add it", str(caught.exception))
        self.assertEqual((self.root / ".keel/project.json").read_bytes(), before)

        self.edit_project(lambda project: project.update(shared={"obs": ["billing-db", "orders-db"]}))
        self.refresh()
        receivers = self.blocks()["otel-receivers"]
        self.assertNotIn("postgresql/", receivers)
        self.assertIn("# skipped: `billing-db` was added before Keel recorded a monitor role", receivers)
        self.assertIn("# skipped: `orders-db` was added before", receivers)
        self.assertEqual(self.blocks()["otel-pipelines"], "\n")
        self.assertNotRegex(self.collector.read_text(), r"username: *\n|databases: \[\]")
        check_indentation(self, self.collector.read_text())

    def test_missing_assets_refuses_without_recording(self):
        before = (self.root / ".keel/project.json").read_bytes()
        empty = self.root / "no-plugins" / "keel-core"
        empty.mkdir(parents=True)
        with mock.patch.object(sc, "CORE_ROOT", empty):
            with self.assertRaises(sc.ScaffoldError) as caught:
                kc.record_shared(self.root, "obs", ["orders-db"])
        self.assertEqual(str(caught.exception),
                         "cannot find the assets of keel-otel@keel: is the plugin installed and reloaded?")
        self.assertEqual((self.root / ".keel/project.json").read_bytes(), before)

    def test_deleted_collector_reported(self):
        self.collector.unlink()
        plugins = self.root / "plugins-layout"
        (plugins / "keel-core").mkdir(parents=True)
        (plugins / "keel-otel" / "assets").mkdir(parents=True)
        (plugins / "keel-otel" / "assets" / "component").symlink_to(OTEL_ASSETS)
        buffer = io.StringIO()
        with mock.patch.object(sc, "CORE_ROOT", plugins / "keel-core"), contextlib.redirect_stdout(buffer):
            code = sc.main(["wiring", "record", "obs", "--to", "orders-db", "--root", str(self.root)])
        self.assertEqual((code, buffer.getvalue()),
                         (0, "CLIENT orders-db \u2192 obs\nmissing file obs/collector.yaml\n"))

    def test_record_leaves_claude_md_and_rules(self):
        assets = self.root / "otel-assets"
        shutil.copytree(OTEL_ASSETS, assets)
        (assets / "CLAUDE.md").write_text("# obs\n<!-- keel:begin otel -->\nold {{component}}\n<!-- keel:end otel -->\n")
        (assets / "rules").mkdir()
        (assets / "rules" / "otel.md").write_text("<!-- keel:begin otel-rules -->\nold rules\n<!-- keel:end otel-rules -->\n")
        shutil.rmtree(self.root / "obs")
        shutil.rmtree(self.root / ".claude" / "rules" / "obs", ignore_errors=True)
        self.edit_project(lambda project: [project[key].pop("obs") for key in ("components", "stacks", "ports")])
        sc.add_component(self.root, "obs", "keel-otel@keel", assets, dict(VALUES))
        (assets / "CLAUDE.md").write_text("# obs\n<!-- keel:begin otel -->\nnew {{component}}\n<!-- keel:end otel -->\n")
        (assets / "rules" / "otel.md").write_text("<!-- keel:begin otel-rules -->\nnew rules\n<!-- keel:end otel-rules -->\n")
        claude, rules = self.root / "obs" / "CLAUDE.md", self.root / ".claude" / "rules" / "obs" / "otel.md"
        before = (claude.read_bytes(), rules.read_bytes())
        _, report = kc.record_shared(self.root, "obs", ["orders-db"], assets=assets)
        self.assertEqual(report, ["updated obs/collector.yaml: otel-receivers, otel-pipelines"])
        self.assertEqual((claude.read_bytes(), rules.read_bytes()), before)
        self.assertIn("old obs", claude.read_text())
        sc.upgrade(self.root, sc.component_sources(self.root, "obs", assets))  # refresh still renders everything
        self.assertIn("new obs", claude.read_text())
        self.assertIn("new rules", rules.read_text())


if __name__ == "__main__":
    unittest.main()
