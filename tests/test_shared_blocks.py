"""A shared component's Keel-owned blocks, rendered from the recorded clients (no Docker involved)."""
import contextlib
import io
import json
import os
import re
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
KAFKA_ASSETS = ROOT / "plugins" / "keel-kafka" / "assets" / "component"
KEYCLOAK_ASSETS = ROOT / "plugins" / "keel-keycloak" / "assets" / "component"
VALUES = {"app_name": "order-hub", "AppName": "OrderHub", "base_pkg": "com.example.orderhub",
          "keel_repo": "AlexanderDavies/keel", "keel_ref": "stable"}
PIPELINE = ("    metrics/infra:\n"
            "      receivers:\n"
            "{ids}"
            "      processors: [memory_limiter, batch]\n"
            "      exporters: [otlp_http]\n")
PROJECT_PROCESSOR = "processors:\n  attributes/mine:\n    actions: []\n"
KAFKA_RECEIVER = ("  kafka_metrics/kafka:\n"
                  '    brokers: ["host.docker.internal:9094"]\n'
                  "    scrapers: [brokers, topics, consumers]\n"
                  "    collection_interval: 15s\n")
KEYCLOAK_RECEIVER = ("  prometheus/iam:\n"
                     "    config:\n"
                     "      scrape_configs:\n"
                     "        - job_name: iam\n"
                     "          scrape_interval: 15s\n"
                     "          metrics_path: /metrics\n"
                     "          static_configs:\n"
                     "            - targets: [host.docker.internal:9180]\n")
COLLECTOR_REPORT = "updated obs/collector.yaml: otel-receivers, otel-pipelines"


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
            test.assertTrue(previous[1].endswith(":") or previous[1].startswith("- "), f"line {number}: deeper than a non-map line: {line!r}")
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
        self.infra = self.root / "obs" / "grafana" / "alerting" / "infra.yaml"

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

    def add_kafka(self):
        sc.add_component(self.root, "kafka", "keel-kafka@keel", KAFKA_ASSETS, dict(VALUES))

    def test_receivers_postgres_and_kafka(self):
        self.add_kafka()
        self.assertEqual(json.loads((self.root / ".keel/project.json").read_text())["ports"]["kafka"]["kafka_collector"],
                         9094)
        self.record(["orders-db"])
        self.record(["kafka"])
        self.assertEqual(json.loads((self.root / ".keel/project.json").read_text())["shared"]["obs"],
                         ["orders-db", "kafka"])
        text = self.collector.read_text()
        self.assertEqual(self.blocks()["otel-receivers"], self.receiver("orders-db") + KAFKA_RECEIVER)
        self.assertEqual(self.blocks()["otel-pipelines"], PIPELINE.format(
            ids="        - postgresql/orders-db\n        - kafka_metrics/kafka\n"))
        self.assertNotIn("skipped", text)
        self.assertNotIn("monitor role", text)
        check_indentation(self, text)

    def test_receivers_and_alerts_three_kinds(self):
        self.add_kafka()
        sc.add_component(self.root, "iam", "keel-keycloak@keel", KEYCLOAK_ASSETS, dict(VALUES))
        self.record(["orders-db"])
        self.record(["kafka"])
        self.record(["iam"])
        self.assertEqual(json.loads((self.root / ".keel/project.json").read_text())["shared"]["obs"],
                         ["orders-db", "kafka", "iam"])
        self.assertEqual(self.blocks()["otel-receivers"], self.receiver("orders-db") + KAFKA_RECEIVER + KEYCLOAK_RECEIVER)
        self.assertEqual(self.blocks()["otel-pipelines"], PIPELINE.format(
            ids="        - postgresql/orders-db\n        - kafka_metrics/kafka\n        - prometheus/iam\n"))
        check_indentation(self, self.collector.read_text())
        block = sc.blocks(self.infra.read_text())["otel-infra-alerts"]
        self.assertEqual(re.findall(r"(?m)^    name: (\S+)$", block), ["kafka-kafka", "keycloak-iam"])
        self.assertEqual(re.findall(r"(?m)^      - uid: (\S+)$", block),
                         ["kafka-consumer-lag", "kafka-dead-letters", "iam-failed-logins", "iam-lockouts"])
        self.assertEqual(re.findall(r"(?m)^          runbook_url: (\S+)$", block)[2:],
                         ["iam/runbooks/failed-logins.md", "iam/runbooks/lockouts.md"])
        for path in ("iam/runbooks/failed-logins.md", "iam/runbooks/lockouts.md"):
            self.assertTrue((self.root / path).is_file(), path)
        self.assertIn('\n                sum(increase(keycloak_user_events_total{realm="order-hub",event="login",'
                      'error!=""}[10m])) > 20\n', block)
        self.assertIn('\n                sum(increase(keycloak_user_events_total{realm="order-hub",'
                      'event=~"user_disabled_by_.*_lockout"}[10m])) > 0\n', block)
        self.assertEqual(re.findall(r"(?m)^        noDataState: (\S+)$", block), ["OK"] * 4)
        self.assertNotIn("{{", block)

    def test_kafka_alone_has_no_postgres_gap(self):
        self.add_kafka()
        _, report = kc.record_shared(self.root, "obs", ["kafka"], assets=OTEL_ASSETS)
        self.assertEqual(report, [COLLECTOR_REPORT, "updated obs/grafana/alerting/infra.yaml: otel-infra-alerts"])
        self.assertEqual(self.blocks(), {"otel-receivers": KAFKA_RECEIVER,
                                         "otel-pipelines": PIPELINE.format(ids="        - kafka_metrics/kafka\n")})

    def test_alerts_block_zero_and_one(self):
        self.assertEqual(self.record([]), [])
        self.assertEqual(sc.blocks(self.infra.read_text()), {"otel-infra-alerts": "groups: []\n"})
        self.assertTrue(self.infra.read_text().startswith("apiVersion: 1\n# "))
        self.record(["orders-db"])  # a Postgres client has no alert template
        self.assertEqual(sc.blocks(self.infra.read_text()), {"otel-infra-alerts": "groups: []\n"})
        mine = "# my own note, outside the block\n"
        self.infra.write_text(self.infra.read_text().replace("apiVersion: 1\n", "apiVersion: 1\n" + mine, 1))
        self.collector.write_text(self.collector.read_text().replace("processors:\n", PROJECT_PROCESSOR, 1))

        self.add_kafka()
        _, report = kc.record_shared(self.root, "obs", ["kafka"], assets=OTEL_ASSETS)
        self.assertEqual(report, [COLLECTOR_REPORT, "updated obs/grafana/alerting/infra.yaml: otel-infra-alerts"])
        text = self.infra.read_text()
        self.assertIn(mine, text)
        block = sc.blocks(text)["otel-infra-alerts"]
        self.assertTrue(block.startswith("groups:\n  - orgId: 1\n    name: kafka-kafka\n    folder: order-hub\n"
                                         "    interval: 1m\n    rules:\n"), block)
        for line in block.splitlines()[1:]:
            self.assertTrue(line == "" or line.startswith("  "), line)
        self.assertEqual(re.findall(r"(?m)^      - uid: (\S+)$", block), ["kafka-consumer-lag", "kafka-dead-letters"])
        self.assertEqual(re.findall(r"(?m)^          runbook_url: (\S+)$", block),
                         ["kafka/runbooks/consumer-lag.md", "kafka/runbooks/dead-letters.md"])
        for path in ("kafka/runbooks/consumer-lag.md", "kafka/runbooks/dead-letters.md"):
            self.assertTrue((self.root / path).is_file(), path)
        self.assertIn('\n                max by (group, topic) (kafka_consumer_group_lag_sum_ratio{topic=~"order-hub\\\\..*"})'
                      ' > 1000\n', block)
        self.assertIn("\n                sum by (topic) (increase(kafka_partition_current_offset_ratio"
                      '{topic=~"order-hub\\\\..*\\\\.dlq"}[10m])) > 0\n', block)
        self.assertEqual(re.findall(r"(?m)^        for: (\S+)$", block), ["10m", "0m"])
        self.assertEqual(re.findall(r"(?m)^        noDataState: (\S+)$", block), ["OK", "OK"])
        self.assertNotIn("{{", block)

        self.assertEqual(self.refresh(), [])
        self.assertEqual(self.infra.read_text(), text)
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sc.main(["upgrade", "--root", str(self.root), "--assets", str(CORE_ASSETS),
                            "--component", "obs", str(OTEL_ASSETS)])
        self.assertEqual(code, 0, buffer.getvalue())
        self.assertEqual(self.infra.read_text(), text)
        self.assertIn(PROJECT_PROCESSOR, self.collector.read_text())

        shutil.rmtree(self.root / "kafka")
        self.assertEqual(self.refresh(), ["updated obs/collector.yaml: otel-receivers, otel-pipelines",
                                          "updated obs/grafana/alerting/infra.yaml: otel-infra-alerts"])
        self.assertEqual(sc.blocks(self.infra.read_text()), {"otel-infra-alerts": "groups: []\n"})
        self.assertIn(mine, self.infra.read_text())

    def test_missing_infra_yaml_reported(self):
        self.infra.unlink()
        self.add_kafka()
        _, report = kc.record_shared(self.root, "obs", ["orders-db", "kafka"], assets=OTEL_ASSETS)
        self.assertEqual(report, [COLLECTOR_REPORT, "missing file obs/grafana/alerting/infra.yaml"])
        self.assertEqual(self.blocks()["otel-receivers"], KAFKA_RECEIVER + self.receiver("orders-db"))
        self.assertFalse(self.infra.exists())
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sc.main(["upgrade", "--root", str(self.root), "--assets", str(CORE_ASSETS),
                            "--component", "obs", str(OTEL_ASSETS)])
        self.assertEqual(code, 0, buffer.getvalue())
        self.assertIn("missing file obs/grafana/alerting/infra.yaml\n", buffer.getvalue())
        self.assertFalse(self.infra.exists())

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
            message = str(caught.exception)
            self.assertIn(f"`{client}` has no monitor role recorded", message)
            self.assertIn("run `keel upgrade`", message)
            self.assertIn(f"add `database` and `roles.monitor` to `stacks.{client}` by hand", message)
            self.assertIn("development volume is recreated", message)
            self.assertNotIn("re-add", message)
        self.assertEqual((self.root / ".keel/project.json").read_bytes(), before)

        self.edit_project(lambda project: project.update(shared={"obs": ["billing-db", "orders-db"]}))
        self.refresh()
        receivers = self.blocks()["otel-receivers"]
        self.assertNotIn("postgresql/", receivers)
        self.assertIn("# skipped: `billing-db` has no monitor role recorded", receivers)
        self.assertIn("# skipped: `orders-db` has no monitor role recorded", receivers)
        self.assertNotIn("re-add", receivers)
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


SPRING_ASSETS = ROOT / "plugins" / "keel-spring-boot" / "assets" / "component"


class PartOneProjectTests(unittest.TestCase):
    """A project recorded by Slice 3 part 1: its `stacks` predate `wires.otel` and `roles.monitor`."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.project_file = self.root / ".keel/project.json"
        sc.new_project(self.root, dict(VALUES), CORE_ASSETS)
        sc.add_component(self.root, "api", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES))
        sc.add_component(self.root, "orders-db", "keel-postgres@keel", PG_ASSETS, dict(VALUES))
        project = json.loads(self.project_file.read_text())
        del project["stacks"]["api"]["wires"]["otel"]
        del project["stacks"]["orders-db"]["roles"]["monitor"]
        project["stacks"]["orders-db"]["roles"]["owner"] = "kept_owner"  # a value the project set: never overwritten
        self.project_file.write_text(json.dumps(project, indent=2, sort_keys=True) + "\n")

    def tearDown(self):
        self._tmp.cleanup()

    def run_keel(self, *args):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sc.main([*args, "--root", str(self.root)])
        return code, buffer.getvalue()

    def upgrade(self):
        return self.run_keel("upgrade", "--assets", str(CORE_ASSETS), "--component", "api", str(SPRING_ASSETS),
                             "--component", "orders-db", str(PG_ASSETS))

    def test_upgrade_fills_missing_facts_then_obs_offers_and_records_both(self):
        code, out = self.upgrade()
        self.assertEqual(code, 0, out)
        stacks = json.loads(self.project_file.read_text())["stacks"]
        self.assertEqual(stacks["api"]["wires"], {"postgres": "keel-spring-boot:wire-postgres",
                                                  "otel": "keel-spring-boot:wire-otel",
                                                  "kafka": "keel-spring-boot:wire-kafka",
                                                  "keycloak": "keel-spring-boot:wire-keycloak"})
        self.assertEqual(stacks["orders-db"]["roles"], {"owner": "kept_owner", "app": "order_hub_app",
                                                        "monitor": "order_hub_monitor"})
        self.assertEqual(stacks["orders-db"]["database"], "order_hub")
        settled = self.project_file.read_bytes()
        self.assertEqual(self.upgrade()[0], 0)
        self.assertEqual(self.project_file.read_bytes(), settled)  # nothing missing: project.json is not rewritten

        sc.add_component(self.root, "obs", "keel-otel@keel", OTEL_ASSETS, dict(VALUES))
        self.assertEqual(kc.candidates(self.root, "obs"),
                         [("api", "keel-spring-boot:wire-otel"), ("orders-db", "(receiver)")])
        plugins = self.root / "plugins-layout"
        (plugins / "keel-core").mkdir(parents=True)
        (plugins / "keel-otel" / "assets").mkdir(parents=True)
        (plugins / "keel-otel" / "assets" / "component").symlink_to(OTEL_ASSETS)
        with mock.patch.object(sc, "CORE_ROOT", plugins / "keel-core"):
            code, out = self.run_keel("wiring", "record", "obs", "--all")
        self.assertEqual(code, 0, out)
        self.assertIn("CLIENT api \u2192 obs\nCLIENT orders-db \u2192 obs\n", out)
        self.assertNotIn("ERROR", out)
        self.assertIn("postgresql/orders-db:", sc.blocks((self.root / "obs/collector.yaml").read_text())["otel-receivers"])

    def test_merge_adds_missing_keys_only(self):
        facts = {"kind": "x", "wires": {"a": "1", "b": "2"}, "roles": {"m": "{{app_name_sql}}_m"}, "list": [1]}
        record = {"kind": "mine", "wires": {"a": "kept"}, "roles": "not a dict", "extra": True}
        self.assertEqual(sc._merge_missing(record, facts),
                         {"kind": "mine", "wires": {"a": "kept", "b": "2"}, "roles": "not a dict", "extra": True,
                          "list": [1]})
        self.assertEqual(record, {"kind": "mine", "wires": {"a": "kept"}, "roles": "not a dict", "extra": True})


if __name__ == "__main__":
    unittest.main()
