"""End-to-end check: a Spring Boot server, a Kafka and obs, from the Keel CLI to Grafana LGTM.

`api` is wired to `kafka` and `obs`, and `kafka` to `obs`. The test proves: `dev.sh up` creates the declared topic,
its dead-letter topic and its value subject; `api` passes `./gradlew check` with both wirings (Kafka and telemetry);
the Collector's Kafka receiver puts broker and consumer-lag metrics in Prometheus; Grafana provisions the lag and
dead-letter alerts; and the CI schema history check passes a compatible change and fails a breaking one.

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
    "keel-kafka@keel": REPO / "plugins" / "keel-kafka" / "assets" / "component",
    "keel-otel@keel": REPO / "plugins" / "keel-otel" / "assets" / "component",
}
FIXTURES = Path(__file__).resolve().parent / "fixtures"
OTEL_FIXTURE = FIXTURES / "wire-otel" / "api"
KAFKA_FIXTURE = FIXTURES / "wire-kafka" / "api"
COMPONENTS = (("api", "keel-spring-boot@keel"), ("kafka", "keel-kafka@keel"), ("obs", "keel-otel@keel"))
COMPOSE_PROJECTS = ("orders-kafka", "orders-obs")  # name: {{app_name}}-{{component}}
TEST_DIR = "src/integrationTest/java/com/example/orders"
TOPIC = "orders.orders.order-placed"
SUBJECT = TOPIC + "-value"
GROUP = "e2e"
SCHEMA = {"type": "record", "name": "OrderPlaced", "namespace": "orders.events",
          "fields": [{"name": "orderId", "type": "string"}]}
WAIT = 60  # seconds: every poll below is bounded by this
GIT = ["git", "-c", "user.name=keel-e2e", "-c", "user.email=keel-e2e@example.invalid", "-c", "commit.gpgsign=false",
       "-c", "core.hooksPath=/dev/null"]


def kill_group(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def run(args, cwd=None, timeout=120, stdin=None):
    """Runs `args` in its own session with a hard timeout. On timeout or interrupt the whole process group is killed
    (Gradle's single-use daemon and forked JVMs included) and the error propagates."""
    process = subprocess.Popen(list(args), cwd=cwd, stdin=subprocess.PIPE if stdin is not None else None,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        out, err = process.communicate(input=stdin, timeout=timeout)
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


def mounted_volumes():
    """Every volume the containers of this test's compose projects mount. The image's own VOLUMEs (apache/kafka
    declares three) are anonymous: they carry no compose label, and `docker compose down -v` after `dev.sh down`
    no longer finds them, so they are named here before the containers go."""
    names = set()
    for project in COMPOSE_PROJECTS:
        label = "label=com.docker.compose.project=%s" % project
        ids = run(["docker", "ps", "-a", "-q", "--filter", label], timeout=60).stdout.split()
        if ids:
            out = run(["docker", "inspect", "--format",
                       '{{range .Mounts}}{{if eq .Type "volume"}}{{.Name}} {{end}}{{end}}', *ids], timeout=60).stdout
            names.update(out.split())
    return sorted(names)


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
class KafkaE2ETest(unittest.TestCase):
    def setUp(self):
        taken = leftovers()
        if taken:
            self.skipTest("compose projects %s already exist: %s" % (", ".join(COMPOSE_PROJECTS), taken))
        self.timings = []
        self.started = time.time()
        self.root = Path(tempfile.mkdtemp(prefix="keel-kafka-e2e-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        keel("new-project", "--name", "orders", "--root", str(self.root))
        for folder, plugin in COMPONENTS:
            keel("add-component", folder, "--plugin", plugin, "--assets", str(ASSETS[plugin]),
                 "--root", str(self.root))
        # Cleanups run last in, first out: the containers go, then nothing of this test's compose projects may be
        # left, then the temp dir goes.
        self.addCleanup(self.assert_nothing_left)
        self.addCleanup(self.tear_down_containers)

    # --- helpers -------------------------------------------------------------------------------------------------

    def run_in(self, cwd, *args, timeout=120, stdin=None):
        return run(args, cwd=cwd, timeout=timeout, stdin=stdin)

    def compose(self, folder, *args, timeout=120, stdin=None):
        return self.run_in(self.root, "docker", "compose", "-f", str(self.root / folder / "docker-compose.yml"), *args,
                           timeout=timeout, stdin=stdin)

    def broker(self, tool, *args, timeout=120, stdin=None):
        """A Kafka CLI tool inside the broker container, on the internal listener."""
        return self.compose("kafka", "exec", "-T", "broker", "/opt/kafka/bin/" + tool,
                            "--bootstrap-server", "broker:29092", *args, timeout=timeout, stdin=stdin)

    def tear_down_containers(self):
        """Every step runs even when an earlier one times out; the leftover check reports what survived."""
        try:
            self.volumes = mounted_volumes()
        except subprocess.TimeoutExpired:
            self.volumes = []
        steps = [lambda: self.run_in(self.root, "./dev.sh", "down")]
        steps += [lambda p=p: self.compose(p, "down", "-v", "--remove-orphans") for p in ("obs", "kafka")]
        steps += [lambda: self.volumes and self.run_in(self.root, "docker", "volume", "rm", "-f", *self.volumes)]
        for step in steps:
            try:
                step()
            except subprocess.TimeoutExpired:
                pass

    def assert_nothing_left(self):
        self.assertEqual(leftovers(), [], "containers, volumes or networks left behind")
        if self.volumes:
            out = run(["docker", "volume", "ls", "-q"], timeout=60).stdout.split()
            self.assertEqual(sorted(set(self.volumes) & set(out)), [], "volumes left behind")

    def phase(self, name):
        now = time.time()
        self.timings.append("%s %.0fs" % (name, now - self.started))
        self.started = now
        if os.environ.get("KEEL_E2E_TIMINGS") == "1":
            print("  [timing] " + self.timings[-1], file=sys.stderr)

    def http(self, url, timeout=5.0):
        """(status, body) for a GET; (None, error) when nothing answers."""
        try:
            with urllib.request.urlopen(url, timeout=max(timeout, 0.1)) as response:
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

    def git(self, *args):
        result = self.run_in(self.root, *GIT, *args, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def history_check(self, ports, base):
        registry = "http://localhost:%d" % ports["kafka"]["schema_registry"]
        return self.run_in(self.root / "kafka", "sh", "lib/topics-lib.sh", "history-check", registry, base)

    # --- fixtures ------------------------------------------------------------------------------------------------

    def apply_otel(self, ports):
        """wire-otel's delta on api: the fixture's files with its literal values substituted (CLAUDE.md's project
        note is documentation, so it is left out)."""
        for src in sorted(p for p in OTEL_FIXTURE.rglob("*") if p.is_file() and p.name != "CLAUDE.md"):
            text = src.read_text()
            if src.name == "application.yml":
                text = replace_once(self, text, "http://localhost:4318",
                                    "http://localhost:%d" % ports["obs"]["otlp_http"], count=3)
                text = replace_once(self, text, "${SERVER_PORT:8080}", "${SERVER_PORT:%d}" % ports["api"]["http"])
            dest = self.root / "api" / src.relative_to(OTEL_FIXTURE)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text)

    def apply_kafka(self, ports):
        """wire-kafka's delta on top of api's wire-otel files. Both fixtures hold a whole build.gradle and
        application.yml, so only what the wire-kafka skill adds is taken: the Confluent repository, the Avro block,
        the dependencies and the `spring.kafka` block (its ports substituted). App `orders`, component `api` and
        folder `kafka` match the fixture's literals."""
        api = self.root / "api"
        for rel in ("src/main/java/com/example/orders/common/config/KafkaConfig.java",
                    TEST_DIR + "/KafkaWiringIntegrationTest.java"):
            dest = api / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text((KAFKA_FIXTURE / rel).read_text())

        kafka_gradle = (KAFKA_FIXTURE / "build.gradle").read_text()
        gradle_path = api / "build.gradle"
        gradle = gradle_path.read_text()
        repository = between(self, kafka_gradle, "    maven {\n", "includeGroup 'io.confluent' }"
                             "   // Confluent's Avro serializer, nothing else\n    }\n")
        central = "repositories {\n    mavenCentral()\n"
        gradle = replace_once(self, gradle, central, central + repository)
        avro = between(self, kafka_gradle, "// Kafka event classes", "// generated code is not ours to style\n")
        gradle = replace_once(self, gradle, "\nspotless {\n", "\n" + avro + "\nspotless {\n")
        deps = between(self, kafka_gradle, "    // Kafka (keel-spring-boot:wire-kafka)",
                       "'io.confluent:kafka-avro-serializer:8.3.3'\n")
        test_starter = "    testImplementation 'org.springframework.boot:spring-boot-starter-test'\n"
        gradle = replace_once(self, gradle, test_starter, deps + "\n" + test_starter)
        grafana = "    testImplementation 'org.testcontainers:testcontainers-grafana'\n"
        test_deps = between(self, kafka_gradle, "    testImplementation 'org.springframework.boot:spring-boot-testc",
                            "testcontainers-junit-jupiter'\n")
        gradle = replace_once(self, gradle, grafana, grafana + test_deps)
        gradle_path.write_text(gradle)

        kafka_yml = (KAFKA_FIXTURE / "src/main/resources/application.yml").read_text()
        block = between(self, kafka_yml, "  # kafka (../kafka, keel-kafka)", "observation-enabled: true"
                        "          # traceparent header on every send\n")
        block = replace_once(self, block, "localhost:9092}", "localhost:%d}" % ports["kafka"]["kafka"])
        block = replace_once(self, block, "http://localhost:8081}",
                             "http://localhost:%d}" % ports["kafka"]["schema_registry"])
        yml_path = api / "src/main/resources/application.yml"
        anchor = "      enabled: true\nserver:\n"  # the end of spring:'s threads, where wire-kafka puts its block
        yml_path.write_text(replace_once(self, yml_path.read_text(), anchor,
                                         anchor.replace("server:", block + "server:")))

    def declare_topic(self):
        with (self.root / "kafka/topics.sh").open("a") as topics:
            topics.write("topic %s --partitions 1 --key orderId --value order-placed.avsc\n" % TOPIC)
        self.write_schema(SCHEMA)

    def write_schema(self, schema):
        (self.root / "kafka/schemas/order-placed.avsc").write_text(json.dumps(schema, indent=2) + "\n")

    # --- queries (through Grafana's datasource proxy; only Grafana and OTLP are published) ------------------------

    def prometheus(self, ports, query, deadline):
        url = "http://127.0.0.1:%d/api/datasources/proxy/uid/prometheus/api/v1/query?%s" % (
            ports["obs"]["grafana"], urllib.parse.urlencode({"query": query}))
        status, body = self.http(url, timeout=min(5.0, deadline - time.time()))
        return json.loads(body).get("data", {}).get("result", []) if status == 200 else []

    def alert_rules(self, ports, deadline):
        url = "http://127.0.0.1:%d/api/v1/provisioning/alert-rules" % ports["obs"]["grafana"]
        status, body = self.http(url, timeout=min(5.0, deadline - time.time()))
        return {rule["uid"] for rule in json.loads(body)} if status == 200 else set()

    # --- the test ------------------------------------------------------------------------------------------------

    def test_server_kafka_and_obs(self):
        keel("wiring", "record", "api", "--to", "kafka", "--root", str(self.root))
        keel("wiring", "record", "api", "--to", "obs", "--root", str(self.root))
        keel("wiring", "record", "kafka", "--to", "obs", "--root", str(self.root))
        project = json.loads((self.root / ".keel" / "project.json").read_text())
        self.assertEqual(project["shared"], {"kafka": ["api"], "obs": ["api", "kafka"]})
        ports = project["ports"]
        collector = (self.root / "obs/collector.yaml").read_text()
        self.assertIn('kafka_metrics/kafka:\n    brokers: ["host.docker.internal:%d"]'
                      % ports["kafka"]["kafka_collector"], collector)

        self.declare_topic()
        self.apply_otel(ports)
        self.apply_kafka(ports)
        self.phase("project")

        up = self.run_in(self.root, "./dev.sh", "up", timeout=300)
        self.assertEqual(up.returncode, 0, up.stdout + up.stderr)
        listed = self.broker("kafka-topics.sh", "--list")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertIn(TOPIC, listed.stdout.split())
        self.assertIn(TOPIC + ".dlq", listed.stdout.split())
        status, body = self.http("http://localhost:%d/subjects" % ports["kafka"]["schema_registry"])
        self.assertEqual(status, 200, body)
        self.assertIn(SUBJECT, json.loads(body))
        self.phase("dev.sh up")

        check = self.run_in(self.root / "api", "./gradlew", "check", "--no-daemon", "--console=plain", timeout=900)
        self.assertEqual(check.returncode, 0, check.stdout[-6000:] + check.stderr[-4000:])
        reports = self.root / "api/build/test-results/integrationTest"
        for test in ("KafkaWiringIntegrationTest", "TelemetryWiringIntegrationTest", "PingIntegrationTest"):
            report = reports / ("TEST-com.example.orders.%s.xml" % test)
            self.assertRegex(report.read_text(), r'tests="[1-9]\d*" skipped="0" failures="0" errors="0"', report)
        self.phase("api ./gradlew check")

        # Lag: two records on the topic, a group that has handled one. The broker does not validate values, so plain
        # bytes do for offsets.
        produced = self.broker("kafka-console-producer.sh", "--topic", TOPIC, stdin="first\nsecond\n")
        self.assertEqual(produced.returncode, 0, produced.stdout + produced.stderr)
        consumed = self.broker("kafka-console-consumer.sh", "--topic", TOPIC, "--group", GROUP, "--from-beginning",
                               "--max-messages", "1", "--command-property", "max.poll.records=1",
                               "--timeout-ms", "30000")
        self.assertEqual(consumed.returncode, 0, consumed.stdout + consumed.stderr)
        self.assertEqual(consumed.stdout.split(), ["first"], consumed.stderr)
        self.phase("produce two, consume one")

        def prometheus(query, check=bool):
            return lambda deadline: check(self.prometheus(ports, query, deadline))

        def lag_of_one(samples):
            return any(s["metric"].get("topic") == TOPIC and s["value"][1] == "1" for s in samples)

        self.await_all({
            "Prometheus kafka_brokers": prometheus("kafka_brokers"),
            'Prometheus kafka_consumer_group_lag_sum_ratio{group="%s", topic="%s"} = 1' % (GROUP, TOPIC): prometheus(
                'kafka_consumer_group_lag_sum_ratio{group="%s"}' % GROUP, lag_of_one),
            "Grafana alert rules kafka-consumer-lag and kafka-dead-letters": lambda deadline: {
                "kafka-consumer-lag", "kafka-dead-letters"} <= self.alert_rules(ports, deadline),
        })
        self.phase("Kafka metrics and alerts in LGTM")

        # The CI schema history check, against this project's own registry, in a git repository of the project.
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "orders: first schema")
        added = dict(SCHEMA, fields=SCHEMA["fields"] + [{"name": "note", "type": ["null", "string"], "default": None}])
        self.write_schema(added)
        self.git("commit", "-q", "-am", "orders: a field with a default")
        passed = self.history_check(ports, "HEAD~1")
        self.assertEqual(passed.returncode, 0, passed.stdout + passed.stderr)
        self.assertIn("%s: compatible with its history at HEAD~1" % SUBJECT, passed.stdout)

        renamed = dict(added, fields=[{"name": "orderNumber", "type": "string"}] + added["fields"][1:])
        self.write_schema(renamed)
        self.git("commit", "-q", "-am", "orders: rename orderId")
        failed = self.history_check(ports, "HEAD~1")
        self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
        self.assertIn("schema order-placed.avsc for %s is incompatible with its history at HEAD~1" % SUBJECT,
                      failed.stderr)
        self.phase("schema history check")


if __name__ == "__main__":
    unittest.main()
