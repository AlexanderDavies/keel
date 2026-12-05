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
        return kc.record_shared(self.root, "obs", clients, assets=OTEL_ASSETS)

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


if __name__ == "__main__":
    unittest.main()
