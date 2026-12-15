"""The keel-postgres component assets: rendering, ports, recorded facts, pinned images, valid compose."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "keel-core" / "lib"))

import keel_scaffold as sc  # noqa: E402

CORE_ASSETS = ROOT / "plugins" / "keel-core" / "assets"
PG_ASSETS = ROOT / "plugins" / "keel-postgres" / "assets" / "component"
PLUGIN_ID = "keel-postgres@keel"
VALUES = {"app_name": "order-hub", "AppName": "OrderHub", "base_pkg": "com.example.orderhub",
          "keel_repo": "AlexanderDavies/keel", "keel_ref": "stable"}
DOCKER = shutil.which("docker") is not None


class PostgresComponentTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        sc.new_project(self.root, dict(VALUES), CORE_ASSETS)

    def tearDown(self):
        self._tmp.cleanup()

    def add(self, *folders):
        written = []
        for folder in folders:
            written += sc.add_component(self.root, folder, PLUGIN_ID, PG_ASSETS, dict(VALUES))
        return written

    def project(self):
        return json.loads((self.root / ".keel/project.json").read_text())

    def test_add_two_databases(self):
        written = self.add("orders-db", "billing-db")
        ports = self.project()["ports"]
        self.assertEqual(ports["orders-db"], {"postgres": 5432})
        self.assertEqual(ports["billing-db"], {"postgres": 5433})
        for folder, port in (("orders-db", 5432), ("billing-db", 5433)):
            compose = (self.root / folder / "docker-compose.yml").read_text()
            self.assertIn(f"name: order-hub-{folder}\n", compose)
            self.assertIn(f'"{port}:5432"', compose)
            self.assertIn("FLYWAY_INIT_SQL: SET lock_timeout = '5s'", compose)
            self.assertIn('FLYWAY_POSTGRESQL_TRANSACTIONAL_LOCK: "false"', compose)
            self.assertIn("shared_preload_libraries=pg_stat_statements", compose)
            self.assertIn("log_min_duration_statement=200ms", compose)
            self.assertIn("./initdb:/docker-entrypoint-initdb.d", compose)
            sql = (self.root / folder / "initdb/01-roles.sql").read_text()
            self.assertIn("CREATE ROLE order_hub_app LOGIN", sql)
            self.assertIn("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO order_hub_app", sql)
            self.assertIn("ALTER DEFAULT PRIVILEGES FOR ROLE order_hub_owner", sql)
            self.assertIn("CREATE ROLE order_hub_owner LOGIN", sql)
            self.assertNotRegex("\n".join(l for l in sql.splitlines() if not l.startswith("--")), r"(?i)\bSUPERUSER\b")
            self.assertIn("ALTER DATABASE order_hub OWNER TO order_hub_owner", sql)
            self.assertIn("REVOKE ALL ON TABLE %s FROM order_hub_app", sql)
            self.assertIn("POSTGRES_USER: postgres", compose)
            self.assertNotRegex(sql, r"(?i)GRANT[^;]*\b(ALL|CREATE|DROP)\b[^;]*TO order_hub_app")
            self.assertTrue((self.root / folder / "migrations/.gitkeep").exists())
        entries = (self.root / "dev.sh").read_text()
        self.assertIn("orders-db", entries)
        self.assertIn("billing-db", entries)
        for path in written:
            if path.is_file():
                self.assertIsNone(sc.PLACEHOLDER.search(path.read_text()), path)
        for path in (self.root / ".github/workflows/keel.yml", self.root / "dev.sh", self.root / "docs/specs/product.md"):
            self.assertIsNone(sc.PLACEHOLDER.search(path.read_text()), path)
        ci = (self.root / ".github/workflows/keel.yml").read_text()
        self.assertIn("orders-db/initdb/*.sql", ci)
        self.assertLess(ci.index("orders-db/initdb/*.sql"), ci.index("flyway/flyway:13.13.0 migrate"))
        self.assertIn("-e FLYWAY_POSTGRESQL_TRANSACTIONAL_LOCK=false", ci)
        self.assertTrue((self.root / ".claude/rules/orders-db/postgres.md").read_text()
                        .startswith('---\npaths: ["orders-db/**"]\n'))

    def test_stack_facts_recorded_rendered(self):
        self.add("orders-db")
        stack = self.project()["stacks"]["orders-db"]
        self.assertEqual(stack["roles"], {"owner": "order_hub_owner", "app": "order_hub_app",
                                          "monitor": "order_hub_monitor"})
        self.assertEqual(stack["timeouts"]["idle_in_transaction"], "10s")
        self.assertEqual(stack["database"], "order_hub")
        self.assertEqual(stack["kind"], "postgres")

    def test_monitor_role_recorded(self):
        self.add("orders-db")
        self.assertEqual(self.project()["stacks"]["orders-db"]["roles"]["monitor"], "order_hub_monitor")

    def test_roles_script_creates_monitor(self):
        self.add("orders-db")
        sql = (self.root / "orders-db/initdb/01-roles.sql").read_text()
        self.assertIn("CREATE ROLE order_hub_monitor LOGIN PASSWORD 'local-only-monitor'", sql)
        self.assertIn("GRANT pg_monitor TO order_hub_monitor", sql)
        grants = re.findall(r"GRANT\b[^;]*\bTO order_hub_monitor\b", sql)
        self.assertEqual(grants, ["GRANT pg_monitor TO order_hub_monitor"])

    def test_schema_overview_edits_survive_upgrade(self):
        # The schema overview is the project's to fill: it sits outside the Keel-owned block.
        self.add("orders-db")
        claude = self.root / "orders-db/CLAUDE.md"
        text = claude.read_text()
        self.assertNotIn("## Schema overview", sc.blocks(text)["postgres"])
        row = "| orders | Order | 90 days | no |\n"
        edited = text.replace("| | | | |\n", row, 1)
        self.assertIn(row, edited)
        claude.write_text(edited)
        sources = sc.component_sources(self.root, "orders-db", PG_ASSETS)
        for project_file, template_file, routing, values in sources:
            self.assertEqual(sc.stale_blocks(project_file.read_text(), template_file.read_text(), routing, values), [])
        self.assertEqual(sc.upgrade(self.root, sources), [])
        self.assertIn(row, claude.read_text())

    def test_images_pinned(self):
        stack = json.loads((PG_ASSETS / "stack.json").read_text())
        self.assertRegex(stack["image"], r"^postgres:18\.\d+$")
        self.assertRegex(stack["flyway_image"], r"^flyway/flyway:\d+\.\d+\.\d+$")
        self.assertNotIn("latest", stack["flyway_image"])
        # every image reference in the assets (compose, CI docker run, stack.json) is one of the two pinned tags
        pinned = (stack["image"], stack["flyway_image"])
        found = 0
        for path in PG_ASSETS.rglob("*"):
            if path.is_file() and path.suffix in (".yml", ".json", ".md", ".sql"):
                for image in re.findall(r"(?<![\w/.-])(?:postgres|flyway/flyway):[\w.]+", path.read_text()):
                    if re.fullmatch(r"postgres:\d{4,5}", image):
                        continue  # a host:port, not an image
                    found += 1
                    self.assertIn(image, pinned, path)
        self.assertGreaterEqual(found, 5)

    def test_up_wait_covers_the_migrations(self):
        # `docker compose up --wait` counts a started one-shot as ready; a service that needs Flyway to finish with
        # exit 0 makes `./dev.sh up` wait for the migrations and fail when one fails.
        compose = (PG_ASSETS / "skeleton/docker-compose.yml").read_text()
        self.assertRegex(compose, r"(?m)^  migrated:\n(    .*\n)*?    depends_on:\n      flyway:\n"
                                  r"        condition: service_completed_successfully\n")

    def test_readiness_waits_for_tcp(self):
        # Over the Unix socket pg_isready also answers initdb's temporary server, so Flyway could start before
        # Postgres listens on TCP (found adopting the reference app).
        for asset in ("skeleton/docker-compose.yml", "ci-job.yml"):
            text = (PG_ASSETS / asset).read_text()
            self.assertIn("pg_isready -h 127.0.0.1 ", text, asset)
            self.assertNotRegex(text, r"pg_isready -U", asset)

    @unittest.skipUnless(DOCKER, "docker not available")
    def test_compose_is_valid(self):
        self.add("orders-db")
        result = subprocess.run(["docker", "compose", "-f", str(self.root / "orders-db/docker-compose.yml"),
                                 "config", "-q"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
