"""End-to-end check: two Spring Boot services, a Postgres and obs, from the Keel CLI to Grafana LGTM.

`api` is wired to `orders-db` and both servers and the database are clients of `obs`. The test proves the path
Keel CLI → dev.sh → Collector → LGTM: traces reach Tempo per service, Postgres metrics reach Prometheus
through the Collector's receiver, server logs reach Loki with their trace id, and the Collector masks an email
and a secret header.

Skipped unless KEEL_E2E=1, the local JDK is Java 25 and Docker is running (slow: real containers and Gradle builds).
Set KEEL_E2E_TIMINGS=1 to print how long each phase took.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
KEEL = REPO / "plugins" / "keel-core" / "bin" / "keel"
ASSETS = {
    "keel-spring-boot@keel": REPO / "plugins" / "keel-spring-boot" / "assets" / "component",
    "keel-postgres@keel": REPO / "plugins" / "keel-postgres" / "assets" / "component",
    "keel-otel@keel": REPO / "plugins" / "keel-otel" / "assets" / "component",
}
FIXTURES = Path(__file__).resolve().parent / "fixtures"
OTEL_FIXTURE = FIXTURES / "wire-otel" / "api"
PG_FIXTURE = FIXTURES / "wire-postgres"
COMPONENTS = (("api", "keel-spring-boot@keel"), ("worker", "keel-spring-boot@keel"),
              ("orders-db", "keel-postgres@keel"), ("obs", "keel-otel@keel"))
SERVERS = ("api", "worker")
COMPOSE_PROJECTS = ("orders-orders-db", "orders-obs")  # name: {{app_name}}-{{component}}
TEST_DIR = "src/integrationTest/java/com/example/orders"
WAIT = 60  # seconds: every poll below is bounded by this
# Spring MVC logs each request at DEBUG inside the request's span, so Loki gets a server log line with a trace id.
# An argument, not an environment variable: Boot lowercases those, and logger names are case-sensitive.
REQUEST_LOGS = "--args=--logging.level.org.springframework.web.servlet.DispatcherServlet=DEBUG"
PROBE = "keel-e2e-redaction"  # service.name of the hand-made OTLP log record
EMAIL = "alice@example.com"
AUTHORIZATION = "Basic dXNlcjpsb2NhbC1vbmx5"


def kill_group(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def run(args, cwd=None, timeout=120):
    """Runs `args` in its own session with a hard timeout. On timeout or interrupt the whole process group is killed
    (Gradle's single-use daemon and forked JVMs included) and the error propagates."""
    process = subprocess.Popen(list(args), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               start_new_session=True)
    try:
        out, err = process.communicate(timeout=timeout)
    except BaseException:
        kill_group(process)
        process.communicate()
        raise
    return subprocess.CompletedProcess(process.args, process.returncode, out, err)


def keel(*args):
    result = run(["python3", str(KEEL), *args], timeout=60)
    if result.returncode != 0:
        raise subprocess.CalledProcessError(result.returncode, result.args, result.stdout, result.stderr)
    return result


def java_is_25():
    try:
        out = run(["java", "-version"], timeout=60).stderr
    except (OSError, subprocess.TimeoutExpired):
        return False
    return re.search(r'version "25[."]', out) is not None


def docker_missing():
    """Names the missing Docker prerequisite, or returns None when Docker is usable."""
    if shutil.which("docker") is None:
        return "requires the docker CLI on PATH"
    try:
        if run(["docker", "info"], timeout=60).returncode != 0:
            return "requires a running Docker daemon (docker info failed)"
        if run(["docker", "compose", "version"], timeout=60).returncode != 0:
            return "requires the docker compose plugin"
    except subprocess.TimeoutExpired as e:
        return "requires a responsive Docker (%s)" % e
    return None


def leftovers():
    """Containers, volumes and networks of this test's compose projects, as `kind name` lines."""
    found = []
    for project in COMPOSE_PROJECTS:
        label = "label=com.docker.compose.project=%s" % project
        for kind, cmd in (("container", ["docker", "ps", "-a"]), ("volume", ["docker", "volume", "ls"]),
                          ("network", ["docker", "network", "ls"])):
            out = run(cmd + ["--filter", label, "--format", "{{.Name}}"], timeout=60).stdout
            found += ["%s %s" % (kind, name) for name in out.split()]
    return found


def replace_once(test, text, old, new, count=1):
    test.assertEqual(text.count(old), count, old)
    return text.replace(old, new)


def between(test, text, start, end):
    """The text from `start` up to and including `end` (each must occur once)."""
    match = re.search(re.escape(start) + ".*?" + re.escape(end), text, re.S)
    test.assertIsNotNone(match, start)
    return match.group(0)


E2E = os.environ.get("KEEL_E2E") == "1"
# Probed only when the e2e tests are asked for, so a plain unittest run starts no java or docker process.
DOCKER_MISSING = docker_missing() if E2E else None
JAVA_25 = java_is_25() if E2E else False


@unittest.skipUnless(E2E, "set KEEL_E2E=1 to run")
@unittest.skipUnless(JAVA_25, "requires Java 25")
@unittest.skipIf(DOCKER_MISSING is not None, DOCKER_MISSING or "")
class OtelE2ETest(unittest.TestCase):
    def setUp(self):
        taken = leftovers()
        if taken:
            self.skipTest("compose projects %s already exist: %s" % (", ".join(COMPOSE_PROJECTS), taken))
        self.timings = []
        self.started = time.time()
        self.root = Path(tempfile.mkdtemp(prefix="keel-otel-e2e-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        keel("new-project", "--name", "orders", "--root", str(self.root))
        for folder, plugin in COMPONENTS:
            keel("add-component", folder, "--plugin", plugin, "--assets", str(ASSETS[plugin]),
                 "--root", str(self.root))
        # Cleanups run last in, first out: the servers stop first (registered when started), then the containers go,
        # then nothing of this test's compose projects may be left, then the temp dir goes.
        self.addCleanup(self.assert_nothing_left)
        self.addCleanup(self.tear_down_containers)

    # --- helpers -------------------------------------------------------------------------------------------------

    def run_in(self, cwd, *args, timeout=120):
        return run(args, cwd=cwd, timeout=timeout)

    def compose(self, folder, *args):
        return self.run_in(self.root, "docker", "compose", "-f", str(self.root / folder / "docker-compose.yml"), *args)

    def tear_down_containers(self):
        """Every step runs even when an earlier one times out; the leftover check reports what survived."""
        steps = [lambda: self.run_in(self.root, "./dev.sh", "down")]
        steps += [lambda p=p: self.compose(p, "down", "-v", "--remove-orphans") for p in ("obs", "orders-db")]
        for step in steps:
            try:
                step()
            except subprocess.TimeoutExpired:
                pass

    def assert_nothing_left(self):
        self.assertEqual(leftovers(), [], "containers, volumes or networks left behind")

    def phase(self, name):
        now = time.time()
        self.timings.append("%s %.0fs" % (name, now - self.started))
        self.started = now
        if os.environ.get("KEEL_E2E_TIMINGS") == "1":
            print("  [timing] " + self.timings[-1], file=sys.stderr)

    def http(self, url, data=None, timeout=5.0):
        """(status, body) for a GET, or a JSON POST when `data` is given; (None, error) when nothing answers."""
        headers = {"Content-Type": "application/json"} if data is not None else {}
        request = urllib.request.Request(url, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=max(timeout, 0.1)) as response:
                return response.status, response.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(errors="replace")
        except (urllib.error.URLError, OSError) as e:
            return None, str(e)

    def await_all(self, checks, bound=WAIT):
        """Polls every 1 s until each check returns true; fails naming every check still missing after `bound` s."""
        deadline = time.time() + bound
        missing = dict(checks)
        while True:
            for name in [n for n, check in missing.items() if check(deadline)]:
                del missing[name]
            if not missing or time.time() >= deadline:
                break
            time.sleep(min(1.0, max(deadline - time.time(), 0)))
        if missing:
            self.fail("Missing after %d s: %s" % (bound, "; ".join(missing)))

    # --- fixtures ------------------------------------------------------------------------------------------------

    def apply_otel(self, server, ports):
        """wire-otel's delta on `server`: the fixture's files with its literal values substituted (CLAUDE.md's
        project note is documentation, so it is left out)."""
        for src in sorted(p for p in OTEL_FIXTURE.rglob("*") if p.is_file() and p.name != "CLAUDE.md"):
            text = src.read_text()
            if src.name == "application.yml":
                text = replace_once(self, text, "${OTEL_SERVICE_NAME:api}", "${OTEL_SERVICE_NAME:%s}" % server)
                text = replace_once(self, text, "http://localhost:4318",
                                    "http://localhost:%d" % ports["obs"]["otlp_http"], count=3)
                text = replace_once(self, text, "${SERVER_PORT:8080}", "${SERVER_PORT:%d}" % ports[server]["http"])
            if src.name == "TelemetryWiringIntegrationTest.java":
                text = replace_once(self, text, 'SERVICE = "api"', 'SERVICE = "%s"' % server)
            dest = self.root / server / src.relative_to(OTEL_FIXTURE)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text)

    def apply_postgres(self, ports):
        """wire-postgres's delta on top of api's wire-otel files. Its fixture predates the telemetry defaults, so its
        whole build.gradle and application.yml are never copied: only what the wire-postgres skill adds."""
        api = self.root / "api"
        pg_api = PG_FIXTURE / "api"
        for rel in ("IntegrationTestBase.java", "PostgresWiringIntegrationTest.java"):
            (api / TEST_DIR / rel).write_text((pg_api / TEST_DIR / rel).read_text())
        migration = "orders-db/migrations/V1__create_wiring_check.sql"
        (self.root / migration).write_text((PG_FIXTURE / migration).read_text())
        # Every @SpringBootTest extends IntegrationTestBase: the context needs the database.
        for name in ("PingIntegrationTest.java", "TelemetryWiringIntegrationTest.java"):
            path = api / TEST_DIR / name
            stem = name[:-len(".java")]
            path.write_text(replace_once(self, path.read_text(), "class %s {" % stem,
                                         "class %s extends IntegrationTestBase {" % stem))
        self.assertEqual((api / TEST_DIR / "PingIntegrationTest.java").read_text(),
                         (pg_api / TEST_DIR / "PingIntegrationTest.java").read_text())

        pg_gradle = (pg_api / "build.gradle").read_text()
        gradle_path = api / "build.gradle"
        gradle = gradle_path.read_text()
        deps = between(self, pg_gradle, "    // Postgres (orders-db)", "runtimeOnly 'org.postgresql:postgresql'\n")
        test_starter = "    testImplementation 'org.springframework.boot:spring-boot-starter-test'\n"
        gradle = replace_once(self, gradle, test_starter, deps + "\n" + test_starter)
        grafana = "    testImplementation 'org.testcontainers:testcontainers-grafana'\n"
        gradle = replace_once(self, gradle, grafana,
                              grafana + "    testImplementation 'org.testcontainers:testcontainers-postgresql'\n")
        resources = between(self, pg_gradle, "// orders-db/migrations is the one copy", "\n}\n")
        version_filter = between(self, gradle, "// service.version in application.yml", "\n}\n")
        gradle = replace_once(self, gradle, version_filter, version_filter + "\n" + resources)
        gradle_path.write_text(gradle)

        pg_yml = (pg_api / "src/main/resources/application.yml").read_text()
        datasource = re.search(r"  # orders-db\..*?transactional-lock[^\n]*\n", pg_yml, re.S).group(0)
        datasource = replace_once(self, datasource, "localhost:5432/",
                                  "localhost:%d/" % ports["orders-db"]["postgres"])
        yml_path = api / "src/main/resources/application.yml"
        yml = yml_path.read_text()
        anchor = "      enabled: true\nserver:\n"  # the end of spring:, where wire-postgres puts its block
        yml = replace_once(self, yml, anchor, anchor.replace("server:", datasource + "server:"))
        yml_path.write_text(yml)

    # --- servers -------------------------------------------------------------------------------------------------

    def start_server(self, server):
        env = {k: v for k, v in os.environ.items()
               if k not in ("OTEL_EXPORTER_OTLP_ENDPOINT", "OTLP_HTTP_URL", "OTEL_SERVICE_NAME", "SERVER_PORT")}
        log = open(self.root / ("%s-bootRun.log" % server), "w")
        # Its own process group: stopping it kills Gradle, its single-use daemon and the app JVM together.
        process = subprocess.Popen(["./gradlew", "bootRun", "--no-daemon", "--console=plain", REQUEST_LOGS],
                                   cwd=self.root / server, stdout=log, stderr=subprocess.STDOUT, env=env,
                                   start_new_session=True)
        self.addCleanup(self.stop_server, process, log)
        return process

    def stop_server(self, process, log):
        for sig, wait in ((signal.SIGTERM, 20), (signal.SIGKILL, 10)):
            try:
                os.killpg(process.pid, sig)
            except ProcessLookupError:
                break
            try:
                process.wait(wait)
                break
            except subprocess.TimeoutExpired:
                continue
        kill_group(process)  # the group outlives its leader when a child ignored SIGTERM
        log.close()

    def server_log(self, server):
        return (self.root / ("%s-bootRun.log" % server)).read_text(errors="replace")[-4000:]

    # --- queries (through Grafana's datasource proxy; only Grafana and OTLP are published) ------------------------

    def grafana(self, ports, uid, path, params, deadline):
        url = "http://127.0.0.1:%d/api/datasources/proxy/uid/%s%s?%s" % (
            ports["obs"]["grafana"], uid, path, urllib.parse.urlencode(params))
        status, body = self.http(url, timeout=min(5.0, deadline - time.time()))
        return json.loads(body) if status == 200 else None

    def tempo_traces(self, ports, service, deadline):
        found = self.grafana(ports, "tempo", "/api/search", {"tags": "service.name=%s" % service, "limit": 100},
                             deadline)
        return {t["traceID"].rjust(32, "0"): t.get("rootServiceName") for t in (found or {}).get("traces", [])}

    def prometheus(self, ports, query, deadline):
        found = self.grafana(ports, "prometheus", "/api/v1/query", {"query": query}, deadline)
        return (found or {}).get("data", {}).get("result", [])

    def loki(self, ports, query, since, deadline):
        found = self.grafana(ports, "loki", "/loki/api/v1/query_range",
                             {"query": query, "start": str(int(since * 1e9)), "limit": 100}, deadline)
        return (found or {}).get("data", {}).get("result", [])

    def redaction_probe(self, ports, deadline):
        """The probe's log lines are in Loki and every one is masked."""
        streams = self.loki(ports, '{service_name="%s"}' % PROBE, self.t0, deadline)
        lines = [line for stream in streams for _, line in stream["values"]]
        if not lines:
            return False
        self.assertFalse([line for line in lines if EMAIL in line], lines)
        self.assertIn("order placed for ****", lines)
        for stream in streams:
            self.assertEqual(stream["stream"].get("http_request_header_authorization"), "****", stream["stream"])
            self.assertNotIn(AUTHORIZATION, json.dumps(stream))
        return True

    # --- the test ------------------------------------------------------------------------------------------------

    def test_services_database_and_obs(self):
        self.t0 = time.time()
        keel("wiring", "record", "orders-db", "--to", "api", "--root", str(self.root))
        for client in ("api", "worker", "orders-db"):
            keel("wiring", "record", client, "--to", "obs", "--root", str(self.root))
        project = json.loads((self.root / ".keel" / "project.json").read_text())
        self.assertEqual(project["wiring"], {"orders-db": "api"})
        self.assertEqual(project["shared"], {"obs": ["api", "worker", "orders-db"]})
        ports = project["ports"]
        collector = (self.root / "obs/collector.yaml").read_text()
        self.assertIn("postgresql/orders-db:\n    endpoint: host.docker.internal:%d" % ports["orders-db"]["postgres"],
                      collector)

        for server in SERVERS:
            self.apply_otel(server, ports)
        self.apply_postgres(ports)
        for path in (p for p in (self.root / "worker").rglob("*") if p.is_file()):
            self.assertNotIn("orders-db", path.read_text(errors="ignore"), path)
        self.assertIn("${OTEL_SERVICE_NAME:worker}",
                      (self.root / "worker/src/main/resources/application.yml").read_text())
        self.phase("project")

        up = self.run_in(self.root, "./dev.sh", "up", timeout=300)
        self.assertEqual(up.returncode, 0, up.stdout + up.stderr)
        # The Collector's health port is not published: ask from inside its compose network, once, straight away.
        health = self.compose("obs", "exec", "-T", "lgtm", "curl", "-sf", "http://collector:13133/")
        self.assertEqual(health.returncode, 0, health.stdout + health.stderr)
        self.assertIn("Server available", health.stdout)
        otlp = "http://127.0.0.1:%d/v1/logs" % ports["obs"]["otlp_http"]
        status, body = self.http(otlp, data=b'{"resourceLogs":[]}')
        self.assertEqual(status, 200, body)
        self.phase("dev.sh up")

        # Redaction backstop: a log record straight to the Collector, with an email and a secret-named attribute.
        record = {"resourceLogs": [{
            "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": PROBE}},
                                        {"key": "service.namespace", "value": {"stringValue": "orders"}}]},
            "scopeLogs": [{"scope": {"name": "keel-e2e"}, "logRecords": [{
                "timeUnixNano": str(time.time_ns()), "severityText": "INFO",
                "body": {"stringValue": "order placed for %s" % EMAIL},
                "attributes": [{"key": "http.request.header.authorization",
                                "value": {"stringValue": AUTHORIZATION}}]}]}]}]}
        status, body = self.http(otlp, data=json.dumps(record).encode())
        self.assertEqual(status, 200, body)

        # The monitor role exists, is in pg_monitor and cannot read an application table.
        member = self.compose("orders-db", "exec", "-T", "postgres", "psql", "-U", "postgres", "-d", "orders", "-tAc",
                              "SELECT pg_has_role('orders_monitor', 'pg_monitor', 'member')")
        self.assertEqual(member.stdout.strip(), "t", member.stdout + member.stderr)
        denied = self.compose("orders-db", "exec", "-T", "postgres", "psql", "-U", "orders_monitor", "-d", "orders",
                              "-tAc", "SELECT count(*) FROM wiring_check")
        self.assertNotEqual(denied.returncode, 0, denied.stdout)
        self.assertIn("permission denied for table wiring_check", denied.stderr)
        self.phase("redaction probe and monitor role")

        for server in SERVERS:
            check = self.run_in(self.root / server, "./gradlew", "check", "--no-daemon", "--console=plain", timeout=600)
            self.assertEqual(check.returncode, 0, server + "\n" + check.stdout[-6000:] + check.stderr[-4000:])
            reports = self.root / server / "build/test-results/integrationTest"
            tests = ["TelemetryWiringIntegrationTest", "PingIntegrationTest"]
            tests += ["PostgresWiringIntegrationTest"] if server == "api" else []
            for test in tests:
                report = reports / ("TEST-com.example.orders.%s.xml" % test)
                self.assertRegex(report.read_text(), r'tests="[1-9]\d*" skipped="0" failures="0" errors="0"', report)
            self.phase("%s ./gradlew check" % server)

        processes = {server: self.start_server(server) for server in SERVERS}

        def healthy(server):
            def check(deadline):
                self.assertIsNone(processes[server].poll(), server + " bootRun exited\n" + self.server_log(server))
                url = "http://127.0.0.1:%d/actuator/health" % ports[server]["http"]
                status, body = self.http(url, timeout=min(2.0, deadline - time.time()))
                return status == 200 and '"UP"' in body
            return check

        self.await_all({"%s /actuator/health UP" % s: healthy(s) for s in SERVERS})
        self.phase("bootRun to healthy")

        trace_ids = {}
        for server in SERVERS:
            with urllib.request.urlopen("http://127.0.0.1:%d/v1/ping" % ports[server]["http"], timeout=5) as response:
                self.assertEqual(response.status, 200, server)
                trace_ids[server] = response.headers["X-Trace-Id"]
            self.assertRegex(trace_ids[server], r"^[0-9a-f]{32}$")

        def tempo(server):
            return lambda deadline: self.tempo_traces(ports, server, deadline).get(trace_ids[server]) == server

        def prometheus(query, labels=None):
            def check(deadline):
                return any(all(sample["metric"].get(k) == v for k, v in (labels or {}).items())
                           for sample in self.prometheus(ports, query, deadline))
            return check

        def loki_trace(server):
            query = '{service_name="%s", service_namespace="orders"} | trace_id="%s"' % (server, trace_ids[server])
            return lambda deadline: bool(self.loki(ports, query, self.t0, deadline))

        pg = "host.docker.internal:%d" % ports["orders-db"]["postgres"]
        checks = {}
        for server in SERVERS:
            checks["Tempo search service.name=%s finds trace %s" % (server, trace_ids[server])] = tempo(server)
            checks["Prometheus http_server_request_duration_seconds_count for %s" % server] = prometheus(
                'http_server_request_duration_seconds_count{service_name="%s", service_namespace="orders"}' % server)
        checks["Prometheus postgresql_backends for orders-db (%s)" % pg] = prometheus(
            "postgresql_backends", {"instance": pg, "postgresql_database_name": "orders"})
        checks["Loki log line for api with trace_id %s" % trace_ids["api"]] = loki_trace("api")
        checks["Loki redacted log line from %s" % PROBE] = lambda deadline: self.redaction_probe(ports, deadline)
        self.await_all(checks)
        # Separate services: each search holds its own request (so it answered) and not the other's.
        found = {server: self.tempo_traces(ports, server, time.time() + 5) for server in SERVERS}
        for server, other in (("api", "worker"), ("worker", "api")):
            self.assertIn(trace_ids[server], found[server], server)
            self.assertNotIn(trace_ids[other], found[server], server)
        self.phase("telemetry in LGTM")


if __name__ == "__main__":
    unittest.main()
