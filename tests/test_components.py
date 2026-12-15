import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "keel-core" / "lib"))

import keel_components as kc  # noqa: E402

OTEL_ASSETS = ROOT / "tests" / "fixtures" / "assets" / "shared-otel"


def write_empty_obs(root: Path) -> None:
    """The fixture's `obs` block files as added with no clients."""
    empty = {"app_name": "demo", "shared_receivers": "", "shared_pipeline": "", "shared_alerts": "groups: []"}
    for name in json.loads((OTEL_ASSETS / "stack.json").read_text())["block_files"]:
        target = root / "obs" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(kc.keel_scaffold.render((OTEL_ASSETS / "skeleton" / name).read_text(), empty))


def plugin_layout(where: Path) -> Path:
    """A plugins folder with a copy of keel-core and the shared-otel fixture as keel-otel; returns keel-core."""
    core = where / "plugins" / "keel-core"
    for part in ("bin", "lib"):
        shutil.copytree(ROOT / "plugins" / "keel-core" / part, core / part,
                        ignore=shutil.ignore_patterns("__pycache__"))
    (where / "plugins" / "keel-otel" / "assets").mkdir(parents=True)
    (where / "plugins" / "keel-otel" / "assets" / "component").symlink_to(OTEL_ASSETS)
    return core


class ComponentsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def project(self, **values):
        (self.root / ".keel").mkdir(exist_ok=True)
        (self.root / ".keel" / "project.json").write_text(json.dumps(values))

    def test_source_dirs_from_components(self):
        self.project(components={"api": "keel-spring-boot@keel", "orders-db": "keel-postgres@keel",
                                 "ghost": "keel-spring-boot@keel"})
        (self.root / "api").mkdir()
        (self.root / "orders-db").mkdir()
        self.assertEqual(kc.source_dirs(self.root), ["api", "orders-db"])

    def test_source_dirs_default_without_components(self):
        self.project(app_name="x")
        self.assertEqual(kc.source_dirs(self.root), ["server", "app"])
        self.project(components="nope")
        self.assertEqual(kc.components(self.root), {})
        self.assertEqual(kc.source_dirs(self.root), ["server", "app"])

    def test_no_project_file_is_empty(self):
        self.assertEqual(kc.components(self.root), {})
        self.assertEqual(kc.stacks(self.root), {})
        self.assertEqual(kc.state_lines(self.root), [])

    def test_state_lines(self):
        self.project(components={"api": "keel-spring-boot@keel", "orders-db": "keel-postgres@keel",
                                 "billing-db": "keel-postgres@keel", "web": "keel-other@keel"},
                     stacks={"api": {"kind": "spring-boot"}, "orders-db": {"kind": "postgres"},
                             "billing-db": {"kind": "postgres"}},
                     wiring={"orders-db": "api", "billing-db": None})
        self.assertEqual(kc.state_lines(self.root), [
            "`api/` keel-spring-boot@keel (spring-boot), wired to `orders-db/`",
            "`orders-db/` keel-postgres@keel (postgres), wired to `api/`",
            "`billing-db/` keel-postgres@keel (postgres), just the component",
            "`web/` keel-other@keel",
        ])

    def test_state_lines_server_key_with_null(self):
        self.project(components={"api": "keel-spring-boot@keel"}, wiring={"api": None})
        self.assertEqual(kc.state_lines(self.root), ["`api/` keel-spring-boot@keel, just the component"])

    def test_state_lines_database_key_with_null_server(self):
        self.project(components={"orders-db": "keel-postgres@keel", "api": "keel-spring-boot@keel"},
                     wiring={"orders-db": "api", "api": None})
        self.assertEqual(kc.state_lines(self.root), [
            "`orders-db/` keel-postgres@keel, wired to `api/`",
            "`api/` keel-spring-boot@keel, wired to `orders-db/`",
        ])


class WiringTests(unittest.TestCase):
    SKILL = "keel-spring-boot:wire-postgres"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def project(self, folders, **values):
        (self.root / ".keel").mkdir(exist_ok=True)
        base = {
            "components": {"api": "keel-spring-boot@keel", "worker": "keel-spring-boot@keel",
                           "orders-db": "keel-postgres@keel", "billing-db": "keel-postgres@keel",
                           "audit-db": "keel-postgres@keel"},
            "stacks": {"api": {"kind": "spring-boot", "wires": {"postgres": self.SKILL}},
                       "worker": {"kind": "spring-boot", "wires": {"postgres": self.SKILL}},
                       "orders-db": {"kind": "postgres"}, "billing-db": {"kind": "postgres"},
                       "audit-db": {"kind": "postgres"}},
        }
        base.update(values)
        (self.root / ".keel" / "project.json").write_text(json.dumps(base))
        for folder in folders:
            (self.root / folder).mkdir(exist_ok=True)

    ALL = ["api", "worker", "orders-db", "billing-db", "audit-db"]

    def test_candidates_for_new_database(self):
        self.project(self.ALL, wiring={"orders-db": "api"})
        self.assertEqual(kc.candidates(self.root, "billing-db"), [("worker", self.SKILL)])

    def test_candidates_for_new_server(self):
        self.project(self.ALL, wiring={"billing-db": None, "audit-db": "api"})
        self.assertEqual(kc.candidates(self.root, "worker"),
                         [("orders-db", self.SKILL), ("billing-db", self.SKILL)])

    def test_candidates_skip_missing_folders(self):
        self.project(["api", "orders-db"])
        self.assertEqual(kc.candidates(self.root, "orders-db"), [("api", self.SKILL)])
        self.assertEqual(kc.candidates(self.root, "api"), [("orders-db", self.SKILL)])

    def test_record_refuses(self):
        self.project(self.ALL, wiring={"orders-db": "api"})
        for folder, partner, reason in [("ghost", "api", "not a component"),
                                        ("orders-db", "ghost", "not a component"),
                                        ("worker", "orders-db", "already wired to `api`"),
                                        ("billing-db", "api", "already wired to `orders-db`"),
                                        ("api", "worker", "cannot be wired")]:
            with self.assertRaises(kc.keel_scaffold.ScaffoldError) as caught:
                kc.record_wiring(self.root, folder, partner)
            self.assertIn(reason, str(caught.exception))

    def test_record_refuses_missing_folders(self):
        self.project(["api", "orders-db"])
        for folder, partner in [("api", "worker"), ("worker", "orders-db"), ("billing-db", "api")]:
            with self.assertRaises(kc.keel_scaffold.ScaffoldError) as caught:
                kc.record_wiring(self.root, folder, partner)
            self.assertIn("folder is missing", str(caught.exception))
        self.assertNotIn("wiring", json.loads((self.root / ".keel" / "project.json").read_text()))

    def test_wired_database_has_no_candidates(self):
        self.project(self.ALL, wiring={"orders-db": "api"})
        self.assertEqual(kc.candidates(self.root, "orders-db"), [])
        self.assertEqual(kc.candidates(self.root, "api"), [])

    def test_record_none_refused_when_wired(self):
        self.project(self.ALL, wiring={"orders-db": "api"})
        for folder in ("orders-db", "api"):
            with self.assertRaises(kc.keel_scaffold.ScaffoldError) as caught:
                kc.record_wiring(self.root, folder, None)
            self.assertIn("already wired", str(caught.exception))

    def test_record_refuses_self_pairing(self):
        self.project(self.ALL)
        with self.assertRaises(kc.keel_scaffold.ScaffoldError):
            kc.record_wiring(self.root, "api", "api")

    def test_server_none_then_wired_drops_stale_null(self):
        self.project(self.ALL)
        kc.record_wiring(self.root, "api", None)
        saved = json.loads((self.root / ".keel" / "project.json").read_text())
        self.assertEqual(saved["wiring"], {"api": None})
        kc.record_wiring(self.root, "orders-db", "api")
        saved = json.loads((self.root / ".keel" / "project.json").read_text())
        self.assertEqual(saved["wiring"], {"orders-db": "api"})

    def test_record_refuses_kind_without_wire(self):
        self.project(self.ALL, wiring={}, stacks={
            "api": {"kind": "spring-boot", "wires": {"redis": "x:y"}}, "orders-db": {"kind": "postgres"}})
        with self.assertRaises(kc.keel_scaffold.ScaffoldError):
            kc.record_wiring(self.root, "orders-db", "api")

    def test_record_stores_under_database_and_keeps_other_keys(self):
        self.project(self.ALL, app_name="demo", wiring={"api": None})
        kc.record_wiring(self.root, "api", "orders-db")
        kc.record_wiring(self.root, "billing-db", None)
        saved = json.loads((self.root / ".keel" / "project.json").read_text())
        self.assertEqual(saved["wiring"], {"orders-db": "api", "billing-db": None})
        self.assertEqual(saved["app_name"], "demo")

    def test_record_and_cli_roundtrip(self):
        self.project(self.ALL)
        keel = str(ROOT / "plugins" / "keel-core" / "bin" / "keel")

        def run(*args):
            return subprocess.run([sys.executable, keel, *args, "--root", str(self.root)],
                                  capture_output=True, text=True)

        done = run("wiring", "record", "orders-db", "--to", "api")
        self.assertEqual((done.returncode, done.stdout), (0, "WIRED orders-db \u2192 api\n"), done.stderr)
        listed = run("wiring", "candidates", "worker")
        self.assertEqual(listed.stdout, f"audit-db {self.SKILL}\nbilling-db {self.SKILL}\n")  # project.json is saved key-sorted
        none = run("wiring", "record", "billing-db", "--none")
        self.assertEqual(none.stdout, "RECORDED billing-db: just the component\n")
        self.assertNotEqual(run("wiring", "record", "worker", "--to", "orders-db").returncode, 0)


class SharedWiringTests(unittest.TestCase):
    OTEL = "keel-spring-boot:wire-otel"
    PG = "keel-spring-boot:wire-postgres"
    ALL = ["api", "worker", "orders-db", "billing-db", "obs"]
    PG_FACTS = {"kind": "postgres", "database": "demo", "roles": {"monitor": "demo_monitor"}}

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self._plugins = tempfile.TemporaryDirectory()
        self.core = plugin_layout(Path(self._plugins.name))
        self.keel = str(self.core / "bin" / "keel")
        patcher = mock.patch.object(kc.keel_scaffold, "CORE_ROOT", self.core)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._plugins.cleanup)

    def tearDown(self):
        self._tmp.cleanup()

    def project(self, folders, components=None, **values):
        (self.root / ".keel").mkdir(exist_ok=True)
        server = {"kind": "spring-boot", "wires": {"postgres": self.PG, "otel": self.OTEL}}
        base = {
            "components": components or {"obs": "keel-otel@keel", "api": "keel-spring-boot@keel",
                                         "worker": "keel-spring-boot@keel", "orders-db": "keel-postgres@keel"},
            "stacks": {"obs": {"kind": "otel", "role": "shared",
                               "receivers": {"postgres": "receivers/postgresql.yaml"},
                               "client_label": "telemetry to"},
                       "api": dict(server), "worker": dict(server),
                       "orders-db": dict(self.PG_FACTS), "billing-db": dict(self.PG_FACTS),
                       "web": {"kind": "web"}},
            "ports": {"orders-db": {"postgres": 5432}, "billing-db": {"postgres": 5433}},
        }
        base.update(values)
        (self.root / ".keel" / "project.json").write_text(json.dumps(base))
        for folder in folders:
            (self.root / folder).mkdir(exist_ok=True)
        if "obs" in folders:
            write_empty_obs(self.root)

    def saved(self):
        return json.loads((self.root / ".keel" / "project.json").read_text())

    def test_client_skill(self):
        self.project(self.ALL)
        known = kc.stacks(self.root)
        self.assertTrue(kc.is_shared(known["obs"]))
        self.assertFalse(kc.is_shared(known["api"]))
        self.assertEqual(kc.client_skill(known["obs"], known["api"]), self.OTEL)
        self.assertEqual(kc.client_skill(known["obs"], known["orders-db"]), "(receiver)")
        self.assertIsNone(kc.client_skill(known["obs"], known["web"]))
        self.assertIsNone(kc.client_skill(known["obs"], known["obs"]))

    def test_shared_candidates_for_obs(self):
        self.project(self.ALL)
        self.assertEqual(kc.candidates(self.root, "obs"),
                         [("api", self.OTEL), ("worker", self.OTEL), ("orders-db", "(receiver)")])

    def test_shared_candidates_skip_clients(self):
        self.project(self.ALL, shared={"obs": ["worker"]})
        self.assertEqual(kc.candidates(self.root, "obs"), [("api", self.OTEL), ("orders-db", "(receiver)")])

    def test_candidates_for_component_added_after_obs(self):
        comps = {"obs": "keel-otel@keel", "api": "keel-spring-boot@keel", "worker": "keel-spring-boot@keel",
                 "orders-db": "keel-postgres@keel", "billing-db": "keel-postgres@keel"}
        self.project(self.ALL, components=comps, wiring={"orders-db": "api"}, shared={"obs": ["api", "orders-db"]})
        self.assertEqual(kc.candidates(self.root, "billing-db"), [("worker", self.PG), ("obs", "(receiver)")])
        self.assertEqual(kc.candidates(self.root, "worker"), [("billing-db", self.PG), ("obs", self.OTEL)])
        self.assertEqual(kc.candidates(self.root, "api"), [])  # wired one-to-one and already a client

    def test_one_to_one_never_offers_shared(self):
        self.project(self.ALL)
        self.assertEqual(kc.candidates(self.root, "api"), [("orders-db", self.PG), ("obs", self.OTEL)])
        for folder, partner in [("api", "obs"), ("obs", "api"), ("orders-db", "obs"), ("obs", None)]:
            with self.assertRaises(kc.keel_scaffold.ScaffoldError) as caught:
                kc.record_wiring(self.root, folder, partner)
            self.assertIn("shared", str(caught.exception))
        self.assertNotIn("wiring", self.saved())

    def test_record_shared_all_none_and_refusals(self):
        self.project(self.ALL, app_name="demo")
        self.assertEqual(kc.record_shared(self.root, "obs", []), ([], []))
        self.assertEqual(self.saved()["shared"], {"obs": []})
        self.assertEqual(kc.record_shared(self.root, "obs", ["orders-db", "api"]),
                         (["api", "orders-db"], ["updated obs/collector.yaml: otel-receivers, otel-pipelines"]))
        self.assertEqual(kc.record_shared(self.root, "obs", ["api", "worker", "worker"]), (["worker"], []))
        saved = self.saved()
        self.assertEqual(saved["shared"], {"obs": ["api", "orders-db", "worker"]})
        self.assertEqual(saved["app_name"], "demo")
        self.assertEqual(kc.candidates(self.root, "obs"), [])
        for folder, clients, reason in [("ghost", [], "not a component"),
                                        ("obs", ["ghost"], "not a component"),
                                        ("api", ["worker"], "not a shared component"),
                                        ("obs", ["obs"], "cannot be a client"),
                                        ("obs", ["billing-db"], "not a component")]:
            with self.assertRaises(kc.keel_scaffold.ScaffoldError) as caught:
                kc.record_shared(self.root, folder, clients)
            self.assertIn(reason, str(caught.exception))
        (self.root / "worker").rmdir()
        with self.assertRaises(kc.keel_scaffold.ScaffoldError) as caught:
            kc.record_shared(self.root, "obs", ["worker"])
        self.assertIn("folder is missing", str(caught.exception))
        self.assertEqual(self.saved()["shared"], {"obs": ["api", "orders-db", "worker"]})

    def test_record_shared_refuses_client_without_skill(self):
        comps = {"obs": "keel-otel@keel", "web": "keel-other@keel"}
        self.project(["obs", "web"], components=comps)
        with self.assertRaises(kc.keel_scaffold.ScaffoldError) as caught:
            kc.record_shared(self.root, "obs", ["web"])
        self.assertIn("cannot be a client", str(caught.exception))
        self.assertNotIn("shared", self.saved())

    def test_record_shared_refuses_missing_shared_folder(self):
        self.project(["api"])
        with self.assertRaises(kc.keel_scaffold.ScaffoldError) as caught:
            kc.record_shared(self.root, "obs", ["api"])
        self.assertIn("folder is missing", str(caught.exception))

    def test_client_of_shared_keeps_one_to_one(self):
        self.project(self.ALL, wiring={"orders-db": "api"})
        kc.record_shared(self.root, "obs", ["api", "orders-db"])
        self.assertEqual(self.saved()["wiring"], {"orders-db": "api"})
        kc.record_wiring(self.root, "worker", None)
        self.assertEqual(self.saved()["shared"], {"obs": ["api", "orders-db"]})

    def test_state_lines_shared_and_missing_client(self):
        self.project(self.ALL, wiring={"orders-db": "api"}, shared={"obs": ["api", "orders-db", "worker"]})
        (self.root / "worker").rmdir()
        self.assertEqual(kc.state_lines(self.root), [
            "`obs/` keel-otel@keel (otel), clients: api, orders-db",
            "`api/` keel-spring-boot@keel (spring-boot), wired to `orders-db/`, telemetry to `obs/`",
            "`worker/` keel-spring-boot@keel (spring-boot), telemetry to `obs/`",
            "`orders-db/` keel-postgres@keel (postgres), wired to `api/`, telemetry to `obs/`",
        ])
        self.assertEqual(kc.candidates(self.root, "obs"), [])

    def test_candidates_skip_deleted_folders(self):
        self.project(self.ALL, shared={"obs": ["api"]})
        (self.root / "worker").rmdir()
        self.assertEqual(kc.candidates(self.root, "obs"), [("orders-db", "(receiver)")])
        comps = {"obs": "keel-otel@keel", "billing-db": "keel-postgres@keel"}
        self.project(["billing-db"], components=comps)
        shutil.rmtree(self.root / "obs")
        self.assertEqual(kc.candidates(self.root, "billing-db"), [])

    def test_shared_lists_drop_non_strings(self):
        self.project(self.ALL, shared={"obs": ["api", 3, None], "x": "nope"})
        self.assertEqual(kc.shared(self.root), {"obs": ["api"]})

    def test_state_lines_shared_just_the_component(self):
        self.project(self.ALL, shared={"obs": []})
        self.assertEqual(kc.state_lines(self.root)[:2], [
            "`obs/` keel-otel@keel (otel), just the component",
            "`api/` keel-spring-boot@keel (spring-boot)",
        ])

    def test_cli_shared(self):
        self.project(self.ALL)
        keel = self.keel

        def run(*args):
            return subprocess.run([sys.executable, keel, *args, "--root", str(self.root)],
                                  capture_output=True, text=True)

        listed = run("wiring", "candidates", "obs")
        self.assertEqual(listed.stdout, f"api {self.OTEL}\nworker {self.OTEL}\norders-db (receiver)\n", listed.stderr)
        none = run("wiring", "record", "obs", "--none")
        self.assertEqual((none.returncode, none.stdout), (0, "RECORDED obs: just the component\n"), none.stderr)
        one = run("wiring", "record", "api", "--to", "obs")
        self.assertEqual((one.returncode, one.stdout), (0, "CLIENT api \u2192 obs\n"), one.stderr)
        other = run("wiring", "record", "obs", "--to", "orders-db")
        self.assertEqual(other.stdout, "CLIENT orders-db \u2192 obs\n"
                         "updated obs/collector.yaml: otel-receivers, otel-pipelines\n", other.stderr)
        rest = run("wiring", "record", "obs", "--all")
        self.assertEqual(rest.stdout, "CLIENT worker \u2192 obs\n", rest.stderr)
        self.assertEqual(self.saved()["shared"], {"obs": ["api", "orders-db", "worker"]})
        again = run("wiring", "record", "api", "--to", "obs")
        self.assertEqual((again.returncode, again.stdout), (0, "`api` is already a client of `obs`\n"), again.stderr)
        nothing = run("wiring", "record", "obs", "--all")
        self.assertEqual((nothing.returncode, nothing.stdout), (0, "no new clients for `obs`\n"), nothing.stderr)
        none_now = run("wiring", "record", "obs", "--none")
        self.assertEqual(none_now.returncode, 1)
        self.assertIn("`obs` already has clients: api, orders-db, worker", none_now.stdout)
        self.assertEqual(self.saved()["shared"], {"obs": ["api", "orders-db", "worker"]})
        refused = run("wiring", "record", "api", "--all")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("not a shared component", refused.stdout)

    def test_cli_shared_all_without_candidates(self):
        self.project(["obs"], components={"obs": "keel-otel@keel"})
        done = subprocess.run([sys.executable, self.keel, "wiring", "record", "obs", "--all", "--root", str(self.root)],
                              capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout),
                         (0, "RECORDED obs: just the component (no components to wire)\n"), done.stderr)
        self.assertEqual(self.saved()["shared"], {"obs": []})

    def test_record_shared_none_refused_with_clients(self):
        self.project(self.ALL, shared={"obs": ["api"]})
        with self.assertRaises(kc.keel_scaffold.ScaffoldError) as caught:
            kc.record_shared(self.root, "obs", [])
        self.assertIn("`obs` already has clients: api", str(caught.exception))


def kafka_layout(where: Path, obs_receivers_kafka: bool = True) -> Path:
    """plugin_layout plus keel-kafka; with `obs_receivers_kafka` False, keel-otel is a copy of shared-otel whose
    stack.json lists no kafka receiver."""
    core = plugin_layout(where)
    if not obs_receivers_kafka:
        otel = where / "plugins" / "keel-otel" / "assets" / "component"
        otel.unlink()
        shutil.copytree(OTEL_ASSETS, otel)
        facts = json.loads((otel / "stack.json").read_text())
        del facts["receivers"]["kafka"]
        (otel / "stack.json").write_text(json.dumps(facts))
    kafka = where / "plugins" / "keel-kafka" / "assets" / "component"
    kafka.mkdir(parents=True)
    (kafka / "stack.json").write_text(json.dumps({"component": "kafka", "kind": "kafka", "role": "shared",
                                                  "source_dir": "kafka", "client_label": "events via",
                                                  "block_files": []}))
    return core


class SharedOfSharedTests(unittest.TestCase):
    OTEL = "keel-spring-boot:wire-otel"
    KAFKA = "keel-spring-boot:wire-kafka"
    PG = "keel-spring-boot:wire-postgres"
    ALL = ["obs", "kafka", "api", "orders-db"]

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.layout()

    def layout(self, obs_receivers_kafka=True):
        plugins = tempfile.TemporaryDirectory()
        self.addCleanup(plugins.cleanup)
        self.core = kafka_layout(Path(plugins.name), obs_receivers_kafka)
        self.keel = str(self.core / "bin" / "keel")
        patcher = mock.patch.object(kc.keel_scaffold, "CORE_ROOT", self.core)
        patcher.start()
        self.addCleanup(patcher.stop)

    def project(self, folders=None, receivers=None, **values):
        (self.root / ".keel").mkdir(exist_ok=True)
        base = {
            "app_name": "demo",
            "components": {"obs": "keel-otel@keel", "kafka": "keel-kafka@keel", "api": "keel-spring-boot@keel",
                           "orders-db": "keel-postgres@keel"},
            "stacks": {"obs": {"kind": "otel", "role": "shared",
                               "receivers": receivers or {"postgres": "receivers/postgresql.yaml",
                                                          "kafka": "receivers/kafka_metrics.yaml"},
                               "client_label": "telemetry to"},
                       "kafka": {"kind": "kafka", "role": "shared", "client_label": "events via"},
                       "api": {"kind": "spring-boot",
                               "wires": {"postgres": self.PG, "otel": self.OTEL, "kafka": self.KAFKA}},
                       "orders-db": {"kind": "postgres"}},
            "ports": {"orders-db": {"postgres": 5432}, "kafka": {"kafka": 9092, "kafka_collector": 9094}},
        }
        base.update(values)
        (self.root / ".keel" / "project.json").write_text(json.dumps(base))
        for folder in self.ALL if folders is None else folders:
            (self.root / folder).mkdir(exist_ok=True)
        if (self.root / "obs").is_dir():
            write_empty_obs(self.root)

    def saved(self):
        return json.loads((self.root / ".keel" / "project.json").read_text())

    def run_keel(self, *args):
        return subprocess.run([sys.executable, self.keel, *args, "--root", str(self.root)],
                              capture_output=True, text=True)

    def test_kafka_is_a_receiver_client_of_obs(self):
        self.project()
        known = kc.stacks(self.root)
        self.assertEqual(kc.client_skill(known["obs"], known["kafka"]), "(receiver)")
        self.assertIsNone(kc.client_skill(known["kafka"], known["obs"]))
        self.assertEqual(kc.owner_of(known, "kafka", "obs"), ("obs", "kafka"))
        self.assertEqual(kc.owner_of(known, "obs", "kafka"), ("obs", "kafka"))
        self.assertEqual(kc.owner_of(known, "api", "kafka"), ("kafka", "api"))
        self.assertEqual(kc.owner_of(known, "kafka", "api"), ("kafka", "api"))
        self.assertIsNone(kc.owner_of(known, "api", "orders-db"))
        self.assertIsNone(kc.owner_of(known, "kafka", "kafka"))

    def test_candidates_both_orders(self):
        self.project()
        self.assertEqual(kc.candidates(self.root, "kafka"), [("api", self.KAFKA), ("obs", "(receiver)")])
        self.assertIn(("kafka", "(receiver)"), kc.candidates(self.root, "obs"))

    def test_record_either_order(self):
        for args in (("kafka", "--to", "obs"), ("obs", "--to", "kafka")):
            self.project()
            done = self.run_keel("wiring", "record", *args)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(done.stdout, "CLIENT kafka → obs\n"
                                          "updated obs/collector.yaml: otel-receivers, otel-pipelines\n"
                                          "updated obs/grafana/alerting/infra.yaml: otel-infra-alerts\n")
            self.assertEqual(self.saved()["shared"], {"obs": ["kafka"]})
            collector = kc.keel_scaffold.blocks((self.root / "obs" / "collector.yaml").read_text())
            self.assertEqual(collector, {
                "otel-receivers": "  kafka_metrics/kafka:\n"
                                  '    brokers: ["host.docker.internal:9094"]\n'
                                  "    scrapers: [brokers, topics, consumers]\n"
                                  "    collection_interval: 15s\n",
                "otel-pipelines": "    metrics/infra:\n"
                                  "      receivers:\n"
                                  "        - kafka_metrics/kafka\n"
                                  "      processors: [memory_limiter, batch]\n"
                                  "      exporters: [otlp_http]\n"})
            self.assertNotIn("skipped", (self.root / "obs" / "collector.yaml").read_text())
            alerts = kc.keel_scaffold.blocks((self.root / "obs" / "grafana/alerting/infra.yaml").read_text())
            self.assertIn("      - uid: kafka-consumer-lag\n", alerts["otel-infra-alerts"])
            (self.root / ".keel" / "project.json").unlink()
        self.project()
        everyone = self.run_keel("wiring", "record", "kafka", "--all")
        self.assertEqual((everyone.returncode, everyone.stdout), (0, "CLIENT api → kafka\n"), everyone.stderr)
        self.assertEqual(self.saved()["shared"], {"kafka": ["api"]})

    def test_obs_all_records_only_own_clients(self):
        # R15 / I1: `--all` on obs leaves a shared client (kafka) to its own explicit record, so "Not now" records nothing.
        self.project(folders=["obs", "kafka", "api"])
        self.assertEqual(kc.candidates(self.root, "obs"), [("kafka", "(receiver)"), ("api", self.OTEL)])
        everyone = self.run_keel("wiring", "record", "obs", "--all")
        self.assertEqual((everyone.returncode, everyone.stdout), (0, "CLIENT api → obs\n"), everyone.stderr)
        self.assertEqual(self.saved()["shared"], {"obs": ["api"]})
        self.assertNotIn("kafka", (self.root / "obs" / "collector.yaml").read_text())
        self.assertEqual(kc.candidates(self.root, "obs"), [("kafka", "(receiver)")])
        again = self.run_keel("wiring", "record", "obs", "--all")
        self.assertEqual((again.returncode, again.stdout), (0, "no new clients for `obs`\n"), again.stderr)
        explicit = self.run_keel("wiring", "record", "kafka", "--to", "obs")
        self.assertEqual(explicit.returncode, 0, explicit.stdout + explicit.stderr)
        self.assertTrue(explicit.stdout.startswith("CLIENT kafka → obs\n"), explicit.stdout)
        self.assertEqual(self.saved()["shared"], {"obs": ["api", "kafka"]})

    def test_obs_all_with_only_a_shared_candidate_records_just_the_component(self):
        self.project(folders=["obs", "kafka"])
        done = self.run_keel("wiring", "record", "obs", "--all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.saved()["shared"], {"obs": []})

    def test_existing_kafka_under_obs_stays(self):
        self.project(folders=["obs", "kafka", "api"], shared={"obs": ["kafka"]})
        done = self.run_keel("wiring", "record", "obs", "--all")
        self.assertEqual((done.returncode, done.stdout.splitlines()[0]), (0, "CLIENT api → obs"), done.stderr)
        self.assertEqual(self.saved()["shared"], {"obs": ["kafka", "api"]})
        self.assertIn("telemetry to `obs/`", "\n".join(kc.state_lines(self.root)))

    def test_record_refuses_two_shared_neither_receiving(self):
        self.project(receivers={"postgres": "receivers/postgresql.yaml"})
        self.layout(obs_receivers_kafka=False)
        refused = self.run_keel("wiring", "record", "kafka", "--to", "obs")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("cannot be a client", refused.stdout)
        self.assertNotIn("shared", self.saved())

    def test_not_now_keeps_candidate(self):
        self.project()
        self.assertIn(("obs", "(receiver)"), kc.candidates(self.root, "kafka"))
        kc.record_shared(self.root, "kafka", ["api"])
        self.assertEqual(kc.candidates(self.root, "kafka"), [("obs", "(receiver)")])
        kc.record_shared(self.root, "obs", ["kafka"])
        self.assertEqual(kc.candidates(self.root, "kafka"), [])

    def test_kafka_client_needs_no_database(self):
        self.project()
        added, _ = kc.record_shared(self.root, "obs", ["kafka"])
        self.assertEqual(added, ["kafka"])
        self.assertEqual(self.saved()["shared"], {"obs": ["kafka"]})
        with self.assertRaises(kc.keel_scaffold.ScaffoldError) as caught:
            kc.record_shared(self.root, "obs", ["orders-db"])
        self.assertEqual(str(caught.exception), kc.keel_scaffold.receiver_gap_message("orders-db"))
        self.assertEqual(self.saved()["shared"], {"obs": ["kafka"]})

    def test_unupgraded_obs_record_offers_kafka(self):
        self.project(receivers={"postgres": "receivers/postgresql.yaml"})
        self.assertIn(("kafka", "(receiver)"), kc.candidates(self.root, "obs"))
        self.assertIn(("obs", "(receiver)"), kc.candidates(self.root, "kafka"))
        self.assertEqual(kc.shared_stack_facts(self.root, "obs")["receivers"],
                         {"postgres": "receivers/postgresql.yaml", "kafka": "receivers/kafka_metrics.yaml",
                          "keycloak": "receivers/keycloak.yaml"})
        self.assertEqual(kc.shared_stack_facts(self.root, "obs")["client_label"], "telemetry to")
        kc.record_shared(self.root, "obs", ["kafka"])
        self.assertEqual(self.saved()["shared"], {"obs": ["kafka"]})

    def test_shared_stack_facts_without_plugin_is_the_record(self):
        self.project(receivers={"postgres": "receivers/postgresql.yaml"},
                     components={"obs": "keel-missing@keel", "kafka": "keel-kafka@keel"})
        self.assertEqual(kc.shared_stack_facts(self.root, "obs"), kc.stacks(self.root)["obs"])

    def test_state_lines_kafka(self):
        self.project(shared={"kafka": ["api"], "obs": ["kafka"]})
        lines = kc.state_lines(self.root)
        self.assertIn("`kafka/` keel-kafka@keel (kafka), clients: api, telemetry to `obs/`", lines)
        self.assertIn("`api/` keel-spring-boot@keel (spring-boot), events via `kafka/`", lines)


class IamSharedTests(unittest.TestCase):
    """The Keycloak `iam` component: wired by servers, a receiver client of obs."""
    KC = "keel-spring-boot:wire-keycloak"
    OTEL = "keel-spring-boot:wire-otel"
    PG = "keel-spring-boot:wire-postgres"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        plugins = tempfile.TemporaryDirectory()
        self.addCleanup(plugins.cleanup)
        self.core = plugin_layout(Path(plugins.name))
        keycloak = Path(plugins.name) / "plugins" / "keel-keycloak" / "assets"
        keycloak.mkdir(parents=True)
        (keycloak / "component").symlink_to(ROOT / "plugins" / "keel-keycloak" / "assets" / "component")
        self.keel = str(self.core / "bin" / "keel")
        patcher = mock.patch.object(kc.keel_scaffold, "CORE_ROOT", self.core)
        patcher.start()
        self.addCleanup(patcher.stop)
        otel = json.loads((OTEL_ASSETS / "stack.json").read_text())
        (self.root / ".keel").mkdir()
        project = {
            "app_name": "demo",
            "components": {"obs": "keel-otel@keel", "iam": "keel-keycloak@keel", "api": "keel-spring-boot@keel",
                           "db": "keel-postgres@keel"},
            "stacks": {"obs": {"kind": "otel", "role": "shared", "receivers": otel["receivers"],
                               "client_alerts": otel["client_alerts"], "client_label": "telemetry to"},
                       "iam": {"kind": "keycloak", "role": "shared", "client_label": "sign-in via"},
                       "api": {"kind": "spring-boot",
                               "wires": {"postgres": self.PG, "otel": self.OTEL, "keycloak": self.KC}},
                       "db": {"kind": "postgres"}},
            "ports": {"db": {"postgres": 5432}, "iam": {"keycloak": 8180, "keycloak_management": 9180}},
        }
        (self.root / ".keel" / "project.json").write_text(json.dumps(project))
        for folder in ("obs", "iam", "api", "db"):
            (self.root / folder).mkdir()
        write_empty_obs(self.root)

    def saved(self):
        return json.loads((self.root / ".keel" / "project.json").read_text())

    def run_keel(self, *args):
        return subprocess.run([sys.executable, self.keel, *args, "--root", str(self.root)],
                              capture_output=True, text=True)

    def test_iam_candidates_servers_only(self):
        self.assertEqual(kc.candidates(self.root, "iam"), [("api", self.KC), ("obs", "(receiver)")])
        done = self.run_keel("wiring", "record", "iam", "--all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stdout.splitlines()[0], "CLIENT api \u2192 iam")  # the empty iam folder lacks its block files
        self.assertEqual(self.saved()["shared"], {"iam": ["api"]})

    def test_iam_reports_to_obs_either_order(self):
        for args in (("iam", "--to", "obs"), ("obs", "--to", "iam")):
            (self.root / ".keel" / "project.json").write_text(json.dumps(self.saved() | {"shared": {}}))
            done = self.run_keel("wiring", "record", *args)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(self.saved()["shared"], {"obs": ["iam"]})

    def test_state_lines_iam(self):
        (self.root / ".keel" / "project.json").write_text(json.dumps(
            self.saved() | {"shared": {"iam": ["api"], "obs": ["iam"]}}))
        lines = kc.state_lines(self.root)
        self.assertIn("`iam/` keel-keycloak@keel (keycloak), clients: api, telemetry to `obs/`", lines)
        self.assertTrue(any(line.startswith("`api/`") and line.endswith(", sign-in via `iam/`") for line in lines), lines)


class AppTests(unittest.TestCase):
    """An app component (`role: "app"`): calls one server, signs in via `iam` once its server does."""
    IOS_KC = "keel-ios:wire-keycloak"
    SERVER = "keel-ios:wire-server"
    KC = "keel-spring-boot:wire-keycloak"
    PG = "keel-spring-boot:wire-postgres"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        plugins = tempfile.TemporaryDirectory()
        self.addCleanup(plugins.cleanup)
        self.core = plugin_layout(Path(plugins.name))
        keycloak = Path(plugins.name) / "plugins" / "keel-keycloak" / "assets"
        keycloak.mkdir(parents=True)
        (keycloak / "component").symlink_to(ROOT / "plugins" / "keel-keycloak" / "assets" / "component")
        self.keel = str(self.core / "bin" / "keel")
        patcher = mock.patch.object(kc.keel_scaffold, "CORE_ROOT", self.core)
        patcher.start()
        self.addCleanup(patcher.stop)
        app = {"kind": "ios", "role": "app", "wires": {"keycloak": self.IOS_KC},
               "calls": {"spring-boot": self.SERVER}, "block_files": ["scripts/check-layers"],
               "bundle_id": "com.example.demo.app"}
        (self.root / ".keel").mkdir()
        self.write({
            "app_name": "demo",
            "components": {"iam": "keel-keycloak@keel", "api": "keel-spring-boot@keel", "db": "keel-postgres@keel",
                           "app": "keel-ios@keel", "app2": "keel-ios@keel"},
            "stacks": {"iam": {"kind": "keycloak", "role": "shared", "client_label": "sign-in via"},
                       "api": {"kind": "spring-boot", "wires": {"postgres": self.PG, "keycloak": self.KC}},
                       "db": {"kind": "postgres"}, "app": app, "app2": dict(app)},
            "ports": {"db": {"postgres": 5432}, "iam": {"keycloak": 8180, "keycloak_management": 9180}},
        })
        for folder in ("iam", "api", "db", "app", "app2"):
            (self.root / folder).mkdir()

    def write(self, project):
        (self.root / ".keel" / "project.json").write_text(json.dumps(project))

    def saved(self):
        return json.loads((self.root / ".keel" / "project.json").read_text())

    def run_keel(self, *args):
        return subprocess.run([sys.executable, self.keel, *args, "--root", str(self.root)],
                              capture_output=True, text=True)

    def test_app_is_neither_server_nor_infrastructure(self):
        facts = kc.stacks(self.root)["app"]
        self.assertTrue(kc.is_app(facts))
        self.assertFalse(kc.is_app(kc.stacks(self.root)["api"]))
        self.assertFalse(kc._is_server(facts))
        self.assertFalse(kc._is_infrastructure(facts))
        self.assertEqual(kc.client_skill(kc.stacks(self.root)["iam"], facts), self.IOS_KC)

    def test_app_never_offered_database(self):
        self.assertEqual(kc.candidates(self.root, "app"), [("api", self.SERVER)])
        self.assertEqual(kc.candidates(self.root, "db"), [("api", self.PG)])
        self.assertEqual(kc.candidates(self.root, "api"), [("db", self.PG), ("iam", self.KC)])
        with self.assertRaises(kc.keel_scaffold.ScaffoldError):
            kc.record_wiring(self.root, "app", "db")
        with self.assertRaises(kc.keel_scaffold.ScaffoldError):
            kc.record_wiring(self.root, "db", "app")
        with self.assertRaises(kc.keel_scaffold.ScaffoldError):
            kc.record_wiring(self.root, "app", "app2")
        self.assertNotIn("calls", self.saved())
        self.assertNotIn("wiring", self.saved())

    def test_record_calls_many_apps_one_server(self):
        kc.record_wiring(self.root, "db", "api")
        done = self.run_keel("wiring", "record", "app", "--to", "api")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stdout.strip(), "CALLS app → api")
        kc.record_wiring(self.root, "api", "app2")
        self.assertEqual(kc.calls(self.root), {"app": "api", "app2": "api"})
        self.assertEqual(kc.wiring(self.root), {"db": "api"})
        self.assertEqual(kc.candidates(self.root, "app"), [])
        self.assertEqual(kc.candidates(self.root, "api"), [("iam", self.KC)])
        done = self.run_keel("wiring", "record", "app", "--to", "api")
        self.assertEqual(done.returncode, 1)
        self.assertIn("`app` already calls `api`", done.stdout)
        with self.assertRaises(kc.keel_scaffold.ScaffoldError):
            kc.record_calls(self.root, "app", None)
        self.assertEqual(kc.calls(self.root), {"app": "api", "app2": "api"})

    def test_record_calls_none_then_server(self):
        done = self.run_keel("wiring", "record", "app", "--none")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stdout.strip(), "RECORDED app: just the component")
        self.assertEqual(kc.calls(self.root), {"app": None})
        self.assertEqual(kc.candidates(self.root, "app"), [("api", self.SERVER)])
        kc.record_calls(self.root, "app", "api")
        self.assertEqual(kc.calls(self.root), {"app": "api"})

    def test_record_calls_refuses_server_kind_without_call(self):
        stacks = self.saved()["stacks"]
        stacks["app"]["calls"] = {"node": self.SERVER}
        self.write(self.saved() | {"stacks": stacks})
        self.assertEqual(kc.candidates(self.root, "app"), [])
        with self.assertRaises(kc.keel_scaffold.ScaffoldError) as caught:
            kc.record_calls(self.root, "app", "api")
        self.assertIn("`app` (ios) has no call wiring for `api` (spring-boot)", str(caught.exception))

    def test_iam_offered_after_server_joins(self):
        self.assertNotIn("iam", [partner for partner, _ in kc.candidates(self.root, "app")])
        self.assertEqual(kc.candidates(self.root, "iam"), [("api", self.KC)])
        kc.record_calls(self.root, "app", "api")
        self.assertNotIn("iam", [partner for partner, _ in kc.candidates(self.root, "app")])
        done = self.run_keel("wiring", "candidates", "app")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stdout.splitlines(),
                         ["`iam` is offered once `app` calls a server that signs in via `iam`"])
        refused = self.run_keel("wiring", "record", "iam", "--to", "app")
        self.assertEqual(refused.returncode, 1, refused.stdout)
        self.assertIn("`iam` is offered once `app` calls a server that signs in via `iam`", refused.stdout)
        self.assertEqual(self.saved().get("shared", {}), {})
        done = self.run_keel("wiring", "record", "iam", "--all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.saved()["shared"], {"iam": ["api"]})
        self.assertEqual(kc.candidates(self.root, "app"), [("iam", self.IOS_KC)])
        self.assertEqual(kc.candidates(self.root, "iam"), [("app", self.IOS_KC)])
        done = self.run_keel("wiring", "candidates", "app")
        self.assertEqual(done.stdout.splitlines(), [f"iam {self.IOS_KC}"])
        done = self.run_keel("wiring", "record", "app", "--to", "iam")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stdout.splitlines()[0], "CLIENT app → iam")
        self.assertEqual(self.saved()["shared"], {"iam": ["api", "app"]})
        self.assertNotIn("app2", [partner for partner, _ in kc.candidates(self.root, "iam")])

    def test_apps_left_behind_are_offered_later_partners(self):
        """add-component's "Apps left behind" step: a server or iam that arrives after the app is offered to it."""
        kc.record_calls(self.root, "app", "api")
        done = self.run_keel("wiring", "record", "iam", "--all")  # iam added after the app: only api is a candidate
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.saved()["shared"], {"iam": ["api"]})
        self.assertEqual(kc.candidates(self.root, "app"), [("iam", self.IOS_KC)])
        self.assertEqual(kc.candidates(self.root, "app2"), [("api", self.SERVER)])  # absent call: servers offered
        # An app that answered "Not now" before any server existed (`calls.app: null`) is offered a server added later.
        project = self.saved()
        del project["components"]["api"], project["stacks"]["api"]
        self.write(project | {"calls": {}, "shared": {}})
        self.assertEqual(kc.candidates(self.root, "app"), [])
        kc.record_calls(self.root, "app", None)
        self.write(self.saved() | {"components": self.saved()["components"] | {"api": "keel-spring-boot@keel"},
                                   "stacks": self.saved()["stacks"] | {"api": {"kind": "spring-boot",
                                                                              "wires": {"keycloak": self.KC}}}})
        self.assertEqual(kc.calls(self.root), {"app": None})
        self.assertEqual(kc.candidates(self.root, "app"), [("api", self.SERVER)])
        done = self.run_keel("wiring", "candidates", "app")
        self.assertEqual(done.stdout.splitlines()[0], f"api {self.SERVER}")

    def test_state_lines_server_none_called_by_app(self):
        self.write(self.saved() | {"wiring": {"api": None}, "calls": {"app": "api"}})
        lines = kc.state_lines(self.root)
        self.assertIn("`api/` keel-spring-boot@keel (spring-boot), called by `app/`", lines)
        self.write(self.saved() | {"calls": {}})
        self.assertIn("`api/` keel-spring-boot@keel (spring-boot), just the component", kc.state_lines(self.root))

    def test_state_lines_app(self):
        self.write(self.saved() | {"wiring": {"db": "api"}, "calls": {"app": "api", "app2": None},
                                   "shared": {"iam": ["api", "app"]}})
        self.assertEqual(kc.state_lines(self.root), [
            "`iam/` keel-keycloak@keel (keycloak), clients: api, app",
            "`api/` keel-spring-boot@keel (spring-boot), wired to `db/`, called by `app/`, sign-in via `iam/`",
            "`db/` keel-postgres@keel (postgres), wired to `api/`",
            "`app/` keel-ios@keel (ios), calls `api/`, sign-in via `iam/`",
            "`app2/` keel-ios@keel (ios), just the component",
        ])
        self.write(self.saved() | {"calls": {"app": "api", "app2": "api"}})
        self.assertIn("`api/` keel-spring-boot@keel (spring-boot), wired to `db/`, called by `app/`, `app2/`, "
                      "sign-in via `iam/`", kc.state_lines(self.root))


class NoAppTests(unittest.TestCase):
    """A Slice 3 project (no app): `keel state` and the recorded keys are exactly as before."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        (self.root / ".keel").mkdir()
        wires = {"postgres": "keel-spring-boot:wire-postgres", "otel": "keel-spring-boot:wire-otel",
                 "kafka": "keel-spring-boot:wire-kafka", "keycloak": "keel-spring-boot:wire-keycloak"}
        project = {
            "app_name": "demo",
            "components": {"api": "keel-spring-boot@keel", "worker": "keel-spring-boot@keel",
                           "db": "keel-postgres@keel", "spare-db": "keel-postgres@keel", "obs": "keel-otel@keel",
                           "kafka": "keel-kafka@keel", "iam": "keel-keycloak@keel"},
            "stacks": {"api": {"kind": "spring-boot", "wires": wires}, "worker": {"kind": "spring-boot", "wires": wires},
                       "db": {"kind": "postgres"}, "spare-db": {"kind": "postgres"},
                       "obs": {"kind": "otel", "role": "shared", "client_label": "telemetry to"},
                       "kafka": {"kind": "kafka", "role": "shared", "client_label": "events via"},
                       "iam": {"kind": "keycloak", "role": "shared", "client_label": "sign-in via"}},
            "wiring": {"db": "api", "spare-db": None},
            "shared": {"obs": ["api", "db", "kafka", "iam"], "kafka": ["api", "worker"], "iam": ["api"]},
        }
        (self.root / ".keel" / "project.json").write_text(json.dumps(project))
        for folder in project["components"]:
            (self.root / folder).mkdir()

    def test_no_app_state_unchanged(self):
        self.assertEqual("\n".join(kc.state_lines(self.root)), "\n".join([
            "`api/` keel-spring-boot@keel (spring-boot), wired to `db/`, telemetry to `obs/`, events via `kafka/`, "
            "sign-in via `iam/`",
            "`worker/` keel-spring-boot@keel (spring-boot), events via `kafka/`",
            "`db/` keel-postgres@keel (postgres), wired to `api/`, telemetry to `obs/`",
            "`spare-db/` keel-postgres@keel (postgres), just the component",
            "`obs/` keel-otel@keel (otel), clients: api, db, kafka, iam",
            "`kafka/` keel-kafka@keel (kafka), clients: api, worker, telemetry to `obs/`",
            "`iam/` keel-keycloak@keel (keycloak), clients: api, telemetry to `obs/`",
        ]))
        self.assertEqual(kc.calls(self.root), {})
        kc.record_wiring(self.root, "worker", None)
        self.assertNotIn("calls", json.loads((self.root / ".keel" / "project.json").read_text()))


if __name__ == "__main__":
    unittest.main()


class AddComponentSkillTests(unittest.TestCase):
    SKILL = Path(__file__).resolve().parents[1] / "plugins/keel-core/skills/add-component/SKILL.md"

    def test_out_of_date_blocks_are_upgraded_before_scaffolding(self):
        """A3: a project made before 0.1.2 failed `./dev.sh up` after adding `iam` until `/keel-core:upgrade`."""
        text = self.SKILL.read_text()
        check = text.index("Keel blocks out of date")
        self.assertLess(check, text.index("/<stack>:scaffold <folder>"))
        step = text[check - 400:check + 600]
        self.assertIn("`keel state`", step)
        self.assertIn("/keel-core:upgrade", step)
        self.assertIn("AskUserQuestion", step)

    def test_apps_left_behind_are_asked_only_about_the_component_just_added(self):
        """An app that answered "Not now" is not asked again each time anything else is added."""
        text = self.SKILL.read_text()
        step = " ".join(text[text.index("8. Apps left behind."):].split())
        self.assertIn("only when the component just added is a server or `<iam>`", step)
        self.assertIn("about the component just added", step)
        self.assertIn("is not asked again", step)
        self.assertIn("A database, telemetry or Kafka added asks no app anything", step)
