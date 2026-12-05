"""End-to-end check: two Spring Boot services, each wired to its own Postgres database.

Skipped unless KEEL_E2E=1, the local JDK is Java 25 and Docker is running (slow: real containers and Gradle builds).
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
KEEL = REPO / "plugins" / "keel-core" / "bin" / "keel"
SPRING_ASSETS = REPO / "plugins" / "keel-spring-boot" / "assets" / "component"
POSTGRES_ASSETS = REPO / "plugins" / "keel-postgres" / "assets" / "component"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "wire-postgres"
PAIRS = (("api", "orders-db"), ("worker", "billing-db"))


def keel(*args):
    return subprocess.run(["python3", str(KEEL), *args], check=True, capture_output=True, text=True)


def java_is_25():
    try:
        out = subprocess.run(["java", "-version"], capture_output=True, text=True).stderr
    except OSError:
        return False
    return re.search(r'version "25[."]', out) is not None


def docker_missing():
    """Names the missing Docker prerequisite, or returns None when Docker is usable."""
    if shutil.which("docker") is None:
        return "requires the docker CLI on PATH"
    if subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        return "requires a running Docker daemon (docker info failed)"
    if subprocess.run(["docker", "compose", "version"], capture_output=True).returncode != 0:
        return "requires the docker compose plugin"
    return None


E2E = os.environ.get("KEEL_E2E") == "1"
# Probed only when the e2e tests are asked for, so a plain unittest run starts no java or docker process.
DOCKER_MISSING = docker_missing() if E2E else None
JAVA_25 = java_is_25() if E2E else False


@unittest.skipUnless(E2E, "set KEEL_E2E=1 to run")
@unittest.skipUnless(JAVA_25, "requires Java 25")
@unittest.skipIf(DOCKER_MISSING is not None, DOCKER_MISSING or "")
class PostgresE2ETest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="keel-pg-e2e-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        keel("new-project", "--name", "orders", "--root", str(self.root))
        for server, _ in PAIRS:
            keel("add-component", server, "--plugin", "keel-spring-boot@keel",
                 "--assets", str(SPRING_ASSETS), "--root", str(self.root))
        for _, db in PAIRS:
            keel("add-component", db, "--plugin", "keel-postgres@keel",
                 "--assets", str(POSTGRES_ASSETS), "--root", str(self.root))
        # Runs before the temp dir is removed (cleanups are last in, first out), even when an assertion fails.
        self.addCleanup(self.tear_down_containers)

    def run_in(self, cwd, *args):
        return subprocess.run(list(args), cwd=cwd, capture_output=True, text=True)

    def compose(self, db, *args):
        return self.run_in(self.root, "docker", "compose", "-f", str(self.root / db / "docker-compose.yml"), *args)

    def tear_down_containers(self):
        self.run_in(self.root, "./dev.sh", "down")
        for _, db in PAIRS:
            self.compose(db, "down", "-v", "--remove-orphans")

    def apply_fixture(self, server, db, ports):
        """Copies the wire-postgres fixture (written for api + orders-db) onto one server/database pair."""
        for src in sorted(p for p in FIXTURE.rglob("*") if p.is_file()):
            rel = src.relative_to(FIXTURE).as_posix()
            top, rest = rel.split("/", 1)
            dest = self.root / {"api": server, "orders-db": db}[top] / rest
            text = src.read_text().replace("orders-db", db)
            if src.name == "application.yml":
                for old, new in (("localhost:5432/", "localhost:%d/" % ports[db]["postgres"]),
                                 ("${SERVER_PORT:8080}", "${SERVER_PORT:%d}" % ports[server]["http"])):
                    self.assertEqual(text.count(old), 1, old)
                    text = text.replace(old, new)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text)

    def postgres_container(self, db):
        out = self.compose(db, "ps", "--all", "--format", "json").stdout
        rows = [json.loads(line) for line in out.splitlines() if line.strip()]
        if len(rows) == 1 and isinstance(rows[0], list):
            rows = rows[0]
        by_service = {row["Service"]: row for row in rows}
        self.assertIn("postgres", by_service, out)
        self.assertIn("flyway", by_service, out)
        self.assertEqual(by_service["flyway"]["ExitCode"], 0, out)
        return by_service["postgres"]["Name"]

    def test_two_services_two_databases(self):
        for server, db in PAIRS:
            keel("wiring", "record", db, "--to", server, "--root", str(self.root))
        project = json.loads((self.root / ".keel" / "project.json").read_text())
        self.assertEqual(project["wiring"], {db: server for server, db in PAIRS})
        for server, db in PAIRS:
            self.apply_fixture(server, db, project["ports"])
        for server, db in PAIRS:
            # Each server points at its own database, not at the fixture's orders-db.
            self.assertIn("'../%s/migrations'" % db, (self.root / server / "build.gradle").read_text())
            base = self.root / server / "src/integrationTest/java/com/example/orders/IntegrationTestBase.java"
            self.assertIn("../%s/initdb" % db, base.read_text())
        for path in (p for p in (self.root / "worker").rglob("*") if p.is_file() and "build" not in p.parts):
            self.assertNotIn("orders-db", path.read_text(errors="ignore"), path)

        up = self.run_in(self.root, "./dev.sh", "up")
        self.assertEqual(up.returncode, 0, up.stdout + up.stderr)

        names, volumes = set(), set()
        for _, db in PAIRS:
            name = self.postgres_container(db)
            inspect = json.loads(self.run_in(self.root, "docker", "inspect", name).stdout)[0]
            self.assertEqual(inspect["State"]["Health"]["Status"], "healthy", name)
            volume = [m["Name"] for m in inspect["Mounts"] if m["Destination"] == "/var/lib/postgresql"]
            self.assertEqual(len(volume), 1, inspect["Mounts"])
            names.add(name)
            volumes.add(volume[0])
            # The Flyway sidecar migrated this database as the owner.
            owner = self.compose(db, "exec", "-T", "postgres", "psql", "-U", "postgres", "-d", "orders", "-tAc",
                                 "SELECT tableowner FROM pg_tables WHERE tablename = 'wiring_check'")
            self.assertEqual(owner.stdout.strip(), "orders_owner", owner.stdout + owner.stderr)
        self.assertEqual(len(names), 2, names)
        self.assertEqual(len(volumes), 2, volumes)

        for server, _ in PAIRS:
            check = self.run_in(self.root / server, "./gradlew", "check", "--console=plain")
            self.assertEqual(check.returncode, 0, server + "\n" + check.stdout[-6000:] + check.stderr[-4000:])
            report = (self.root / server / "build/test-results/integrationTest"
                      / "TEST-com.example.orders.PostgresWiringIntegrationTest.xml")
            self.assertRegex(report.read_text(), r'tests="[1-9]\d*" skipped="0" failures="0" errors="0"')

        down = self.run_in(self.root, "./dev.sh", "down")
        self.assertEqual(down.returncode, 0, down.stdout + down.stderr)


@unittest.skipUnless(E2E, "set KEEL_E2E=1 to run")
@unittest.skipIf(DOCKER_MISSING is not None, DOCKER_MISSING or "")
class FailedMigrationE2ETest(unittest.TestCase):
    def test_failed_migration_fails_dev_sh_up(self):
        root = Path(tempfile.mkdtemp(prefix="keel-pg-e2e-"))
        self.addCleanup(shutil.rmtree, root, True)
        keel("new-project", "--name", "orders", "--root", str(root))
        keel("add-component", "orders-db", "--plugin", "keel-postgres@keel",
             "--assets", str(POSTGRES_ASSETS), "--root", str(root))
        compose = ["docker", "compose", "-f", str(root / "orders-db/docker-compose.yml")]
        self.addCleanup(subprocess.run, compose + ["down", "-v", "--remove-orphans"], capture_output=True)
        (root / "orders-db/migrations/V1__broken.sql").write_text("SELEC 1;\n")
        up = subprocess.run(["./dev.sh", "up"], cwd=root, capture_output=True, text=True)
        self.assertNotEqual(up.returncode, 0, up.stdout + up.stderr)
        self.assertIn("flyway", up.stdout + up.stderr)


if __name__ == "__main__":
    unittest.main()
