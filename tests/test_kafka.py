"""The keel-kafka component assets: ports, rendering, pinned images, loopback ports, the setup gate, the CI job, and
(KEEL_E2E=1 with Docker) the local stack itself."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "keel-core" / "lib"))

import keel_scaffold as sc  # noqa: E402

KEEL = ROOT / "plugins" / "keel-core" / "bin" / "keel"
CORE_ASSETS = ROOT / "plugins" / "keel-core" / "assets"
KAFKA_ASSETS = ROOT / "plugins" / "keel-kafka" / "assets" / "component"
KAFKA_ID = "keel-kafka@keel"
BROKER_IMAGE = "apache/kafka:4.3.2"
REGISTRY_IMAGE = "confluentinc/cp-schema-registry:8.3.3"
# The VOLUMEs each image declares (`docker inspect --format '{{json .Config.Volumes}}' <image>`).
IMAGE_VOLUMES = {BROKER_IMAGE: ("/etc/kafka/secrets", "/mnt/shared/config", "/var/lib/kafka/data"),
                 REGISTRY_IMAGE: ("/etc/schema-registry/secrets",)}
VALUES = {"app_name": "order-hub", "AppName": "OrderHub", "base_pkg": "com.example.orderhub",
          "keel_repo": "AlexanderDavies/keel", "keel_ref": "stable"}


def compose_service(compose, service):
    match = re.search(rf"(?ms)^  {service}:\n(.*?)(?=^  \S|^\S|\Z)", compose)
    return match.group(1) if match else ""


class KafkaComponentTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        sc.new_project(self.root, dict(VALUES), CORE_ASSETS)

    def tearDown(self):
        self._tmp.cleanup()

    def add(self, folder="kafka"):
        return sc.add_component(self.root, folder, KAFKA_ID, KAFKA_ASSETS, dict(VALUES))

    def project(self):
        return json.loads((self.root / ".keel/project.json").read_text())

    def test_add_kafka_ports_and_render(self):
        written = self.add()
        project = self.project()
        self.assertEqual(project["ports"]["kafka"], {"kafka": 9092, "kafka_collector": 9094, "schema_registry": 8081})
        self.assertEqual(project["stacks"]["kafka"]["role"], "shared")
        self.assertEqual(project["stacks"]["kafka"]["client_label"], "events via")
        compose = (self.root / "kafka/docker-compose.yml").read_text()
        self.assertIn("name: order-hub-kafka\n", compose)
        for mapping in ('"127.0.0.1:9092:9092"', '"127.0.0.1:9094:9094"', '"127.0.0.1:8081:8081"'):
            self.assertIn(mapping, compose)
        self.assertIn("HOST://localhost:9092", compose)
        self.assertIn("COLLECTOR://host.docker.internal:9094", compose)
        for name in ("topics.sh", "lib/topics-lib.sh", "README.md", "CLAUDE.md", "schemas/README.md",
                     "runbooks/consumer-lag.md", "runbooks/dead-letters.md"):
            self.assertTrue((self.root / "kafka" / name).is_file(), name)
        self.assertTrue((self.root / ".claude/rules/kafka/kafka.md").read_text().startswith(
            '---\npaths: ["kafka/**"]\n'))
        self.assertIn("  kafka\n", (self.root / "dev.sh").read_text())
        self.assertIn("  kafka:\n", (self.root / ".github/workflows/keel.yml").read_text())
        self.assertIn("| kafka | Kafka (broker + Schema Registry) | keel-kafka |",
                      (self.root / "docs/specs/product.md").read_text())
        self.assertIn("docker volume rm order-hub-kafka_kafka-data", (self.root / "kafka/README.md").read_text())
        for path in written:
            if path.is_file() and (self.root / "kafka" in path.parents or self.root / ".claude/rules" in path.parents):
                self.assertNotIn("{{", path.read_text(), path)
        for path in (self.root / ".github/workflows/keel.yml", self.root / "dev.sh", self.root / "docs/specs/product.md"):
            self.assertIsNone(sc.PLACEHOLDER.search(path.read_text()), path)  # keel.yml keeps GitHub's ${{ }}

        # The Keel-owned helper is refreshed by `keel upgrade`; the project's topics.sh is never touched.
        lib, topics = self.root / "kafka/lib/topics-lib.sh", self.root / "kafka/topics.sh"
        self.assertIn("kafka-topics-lib", sc.blocks(lib.read_text()))
        declared = topics.read_text() + "topic order-hub.orders.order-placed --partitions 3 --value order-placed.avsc\n"
        topics.write_text(declared)
        lib.write_text(lib.read_text().replace("DLQ_RETENTION_MS=1209600000", "DLQ_RETENTION_MS=1"))
        report = sc.upgrade(self.root, sc.component_sources(self.root, "kafka", KAFKA_ASSETS))
        self.assertIn("updated kafka/lib/topics-lib.sh: kafka-topics-lib", report)
        self.assertEqual(lib.read_text(), (KAFKA_ASSETS / "skeleton/lib/topics-lib.sh").read_text())
        self.assertEqual(topics.read_text(), declared)

    def test_runbooks_name_the_alerts_for_any_folder(self):
        # The obs alert uids are `<kafka folder>-consumer-lag` and `-dead-letters`; the obs folder is not always `obs`.
        self.add("events")
        for name, uid in (("consumer-lag", "events-consumer-lag"), ("dead-letters", "events-dead-letters")):
            text = (self.root / "events/runbooks" / f"{name}.md").read_text()
            self.assertIn(f"Alert `{uid}`", text, name)
            self.assertNotIn(f"`kafka-{name}`", text, name)
            self.assertNotIn("`obs/grafana", text, name)

    def test_registry_port_skips_one_a_server_recorded(self):
        project = self.project()
        project["ports"] = {"api": {"http": 8081}}
        (self.root / ".keel/project.json").write_text(json.dumps(project))
        self.add()
        self.assertEqual(self.project()["ports"]["kafka"],
                         {"kafka": 9092, "kafka_collector": 9094, "schema_registry": 8082})
        self.assertIn('"127.0.0.1:8082:8081"', (self.root / "kafka/docker-compose.yml").read_text())

    def test_images_pinned_and_loopback(self):
        stack = json.loads((KAFKA_ASSETS / "stack.json").read_text())
        self.assertEqual(stack["image"], BROKER_IMAGE)
        self.assertEqual(stack["registry_image"], REGISTRY_IMAGE)
        found = 0
        for path in KAFKA_ASSETS.rglob("*"):
            if path.is_file():
                text = path.read_text()
                self.assertNotIn(":latest", text, path)
                for image in re.findall(r"(?:apache/kafka|confluentinc/cp-[\w-]+)(?::[\w.-]+)?", text):
                    found += 1
                    self.assertIn(image, (BROKER_IMAGE, REGISTRY_IMAGE), path)
        self.assertGreaterEqual(found, 4)
        compose = (KAFKA_ASSETS / "skeleton/docker-compose.yml").read_text()
        published = re.findall(r'(?m)^      - "([^" ]*:\d+)"$', compose)
        self.assertEqual(len(published), 3, published)
        for mapping in published:
            self.assertTrue(mapping.startswith("127.0.0.1:{{port_"), mapping)
        self.assertIn('KAFKA_AUTO_CREATE_TOPICS_ENABLE: "false"', compose)
        self.assertIn("SCHEMA_REGISTRY_SCHEMA_COMPATIBILITY_LEVEL: backward_transitive", compose)
        broker = compose_service(compose, "broker")
        self.assertIn("kafka-broker-api-versions.sh --bootstrap-server broker:29092", broker)
        self.assertIn("kafka-data:/var/lib/kafka/data", broker)
        self.assertRegex(compose, r"(?m)^volumes:\n  kafka-data:$")

    def test_image_volumes_all_mounted(self):
        """Each path an image declares as VOLUME is mounted (named volume or tmpfs) in every service that uses the
        image; otherwise Docker makes an anonymous volume that `dev.sh down` leaves behind."""
        compose = (KAFKA_ASSETS / "skeleton/docker-compose.yml").read_text()
        services = re.findall(r"(?m)^  (\w+):\n", compose[compose.index("\nservices:"):compose.index("\nvolumes:")])
        self.assertEqual(services, ["broker", "registry", "setup", "ready"])
        checked = set()
        for service in services:
            body = compose_service(compose, service)
            image = re.search(r"(?m)^    image: (\S+)$", body).group(1)
            mounts = set(re.findall(r"(?m)^      - (?:[\w-]+:)?(/[\w/.-]+)$", body))
            for path in IMAGE_VOLUMES[image]:
                self.assertIn(path, mounts, (service, path))
            checked.add(image)
        self.assertEqual(checked, set(IMAGE_VOLUMES))
        broker = compose_service(compose, "broker")
        self.assertIn("      - kafka-data:/var/lib/kafka/data\n", broker)
        self.assertNotIn("/var/lib/kafka/data", broker[broker.index("tmpfs:"):broker.index("healthcheck:")])

    def test_setup_gates_ready(self):
        compose = (KAFKA_ASSETS / "skeleton/docker-compose.yml").read_text()
        ready, setup = compose_service(compose, "ready"), compose_service(compose, "setup")
        self.assertRegex(ready, r"depends_on:\n      setup:\n        condition: service_completed_successfully")
        self.assertRegex(setup, r"broker:\n        condition: service_healthy")
        self.assertRegex(setup, r"registry:\n        condition: service_healthy")
        self.assertIn('restart: "no"', setup)
        self.assertIn("./:/kafka:ro", setup)
        self.assertIn("sh lib/topics-lib.sh check {{app_name}} && sh lib/topics-lib.sh apply broker:29092 && "
                      "sh lib/topics-lib.sh register http://registry:8081", setup)
        registry = compose_service(compose, "registry")
        self.assertRegex(registry, r"broker:\n        condition: service_healthy")
        self.assertIn("exec 3<>/dev/tcp/localhost/8081", registry)

    def test_ci_job_history(self):
        job = (KAFKA_ASSETS / "ci-job.yml").read_text()
        self.assertTrue(job.startswith("  {{component}}:\n"))
        self.assertIn("fetch-depth: 0", job)
        self.assertIn("sh lib/topics-lib.sh check {{app_name}}", job)
        self.assertIn("docker compose up -d --wait broker registry", job)
        self.assertIn("sh lib/topics-lib.sh history-check http://localhost:{{port_schema_registry}}", job)
        self.assertIn("github.event.pull_request.base.sha", job)
        self.assertIn("github.event.before", job)
        self.assertRegex(job, r"if: always\(\)\n\s+(?:working-directory: \{\{component\}\}\n\s+)?run: docker compose "
                              r"down -v")

    def test_ci_job_base_resolution(self):
        """The job's base step: the PR base, the push's before, else the merge-base with origin/<default>, else no
        base (skipped)."""
        job = (KAFKA_ASSETS / "ci-job.yml").read_text()
        script = re.search(r"(?ms)- name: Resolve the schema history base\n.*?run: \|\n(.*?)(?=^      - )", job)
        self.assertIsNotNone(script, job)
        body = "\n".join(line[10:] for line in script.group(1).splitlines())
        with tempfile.TemporaryDirectory() as repo:
            git = ["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t"]
            subprocess.run(["git", "init", "-q", repo], check=True)
            subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "one"], check=True)
            first = subprocess.run(git + ["rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()

            def base(**env):
                with tempfile.NamedTemporaryFile("r") as out:
                    full = dict(os.environ, EVENT="push", PR_BASE="", PUSH_BEFORE="", DEFAULT_BRANCH="main",
                                GITHUB_OUTPUT=out.name)
                    full.update(env)
                    result = subprocess.run(["bash", "-c", body], cwd=repo, env=full, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    return dict(line.split("=", 1) for line in out.read().splitlines())

            self.assertEqual(base(EVENT="pull_request", PR_BASE=first), {"base": first})
            self.assertEqual(base(PUSH_BEFORE=first), {"base": first})
            self.assertEqual(base(PUSH_BEFORE="0" * 40), {"base": ""})
            self.assertEqual(base(PUSH_BEFORE="1" * 40), {"base": ""})
            # origin/main moved on past the branch point: the base is where this branch left it, not its tip.
            subprocess.run(git + ["checkout", "-q", "-b", "feature"], check=True)
            subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "feature"], check=True)
            subprocess.run(git + ["checkout", "-q", "-b", "upstream", first], check=True)
            subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "upstream"], check=True)
            subprocess.run(git + ["update-ref", "refs/remotes/origin/main", "upstream"], check=True)
            subprocess.run(git + ["checkout", "-q", "feature"], check=True)
            self.assertEqual(base(PUSH_BEFORE="0" * 40), {"base": first})
            self.assertEqual(base(PUSH_BEFORE="1" * 40), {"base": first})

    def test_rules_digest(self):
        rules = (KAFKA_ASSETS / "rules/kafka.md").read_text()
        self.assertTrue(rules.startswith('---\npaths: ["{{component}}/**"]\n---\n'))
        self.assertIn("kafka-rules", sc.blocks(rules))
        for needle in ("keel-kafka:topics-and-schemas", "keel-kafka:producers-and-consumers", "BACKWARD_TRANSITIVE",
                       "topics.sh", ".dlq"):
            self.assertIn(needle, rules, needle)
        # Avro values are binary (Confluent wire format): replay is byte for byte, never through the console tools.
        dead_letters = (KAFKA_ASSETS / "skeleton/runbooks/dead-letters.md").read_text()
        self.assertNotIn("kafka-console-producer.sh --bootstrap-server", dead_letters)
        for needle in ("ByteArrayDeserializer", "ByteArraySerializer", "kafka_dlt-", "print.headers=true"):
            self.assertIn(needle, dead_letters, needle)
        readme = (KAFKA_ASSETS / "skeleton/README.md").read_text()
        for needle in ("../dev.sh up", "docker volume rm {{app_name}}-{{component}}_kafka-data",
                       "Confluent Community License", "TLS", "SASL", "ACL", "--delete"):
            self.assertIn(needle, readme, needle)


KAFKA = ROOT / "plugins" / "keel-kafka"
SPRING_SKILLS = ROOT / "plugins" / "keel-spring-boot" / "skills"


def split_frontmatter(path):
    """(frontmatter text, body) of a skill or agent file."""
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", path.read_text(), re.DOTALL)
    return match.group(1), match.group(2)


class KafkaSkillsTests(unittest.TestCase):
    def skill(self, name):
        return split_frontmatter(KAFKA / "skills" / name / "SKILL.md")

    def test_kafka_skills_and_reviewer(self):
        for name in ("topics-and-schemas", "producers-and-consumers", "scaffold", "refresh"):
            meta, text = self.skill(name)
            self.assertRegex(meta, r"(?m)^name: " + name + "$", name)
            self.assertRegex(meta, r"(?m)^description: Use when ", name)
            self.assertLessEqual(len(text.splitlines()), 150, name)
        topics = self.skill("topics-and-schemas")[1]
        for needle in ("BACKWARD_TRANSITIVE", "default", "tombstone", ".dlq", "topic ", "kafka/topics.sh",
                       "--partitions <n> --value <file.avsc>", "--retention <N>d|<N>h|-1", "--cleanup delete|compact",
                       "--key <field>", "--no-dlq", "14d", "auto.register.schemas=false", "history-check",
                       "keel-kafka:producers-and-consumers"):
            self.assertIn(needle, topics, needle)
        producers = self.skill("producers-and-consumers")[1]
        for needle in ("acks=all", "idempotent", "outbox", "span link", "dead-letter", "enable.idempotence=true",
                       "delivery.timeout.ms", "request.timeout.ms", "enable.auto.commit=false", "read_committed",
                       "traceparent", "keel-otel:telemetry", "keel-kafka:topics-and-schemas", "TLS", "SASL", "ACL",
                       "redelivered", "byte for byte"):
            self.assertIn(needle, producers, needle)
        self.assertNotIn("kafka-console-producer", producers)

        meta, scaffold = self.skill("scaffold")
        self.assertRegex(meta, r"(?m)^disable-model-invocation: true$")
        for needle in ("$ARGUMENTS", "--plugin keel-kafka@keel", '"${CLAUDE_PLUGIN_ROOT}/assets/component"',
                       "docker compose config -q", "topics-lib.sh check", "keel-specs check", "git commit",
                       "keel checkpoint", "keel wiring candidates <folder>", "as in `/keel-core:add-component`"):
            self.assertIn(needle, scaffold, needle)
        meta, refresh = self.skill("refresh")
        # /keel-core:upgrade invokes each refresh skill itself, so (as keel-otel's and keel-postgres's) it stays
        # model-invocable.
        self.assertNotIn("disable-model-invocation", meta)
        for needle in ("keel-kafka@keel", 'keel upgrade --component <folder> "${CLAUDE_PLUGIN_ROOT}/assets/component"',
                       "`removed by project: <id> in <file>`", "lib/topics-lib.sh"):
            self.assertIn(needle, refresh, needle)
        self.assertNotIn("missing block", refresh)

        meta, reviewer = split_frontmatter(KAFKA / "agents/reviewer.md")
        self.assertRegex(meta, r"(?m)^name: reviewer$")
        self.assertRegex(meta, r"(?m)^description: Use when ")
        self.assertEqual(re.findall(r"(?m)^  - (keel-kafka:[\w-]+)$", meta),
                         ["keel-kafka:topics-and-schemas", "keel-kafka:producers-and-consumers"])
        self.assertNotIn("Agent", re.search(r"(?m)^tools: (.*)$", meta).group(1))
        rows = re.findall(r"(?m)^\| (\d+) \|", reviewer)
        self.assertEqual(rows, [str(n) for n in range(1, 23)])

        for path in sorted(SPRING_SKILLS.rglob("*.md")):
            text = path.read_text()
            for stale in ("queue/create-topics.sh", "src/main/avro", "ConfluentKafkaContainer"):
                self.assertNotIn(stale, text, f"{path.relative_to(ROOT)}: {stale}")
        events = (SPRING_SKILLS / "events-and-messaging/SKILL.md").read_text()
        section = re.split(r"(?m)^#{1,3} ", events.split("### 11.5", 1)[1], maxsplit=1)[0]
        for needle in ("kafka/topics.sh", "../kafka/schemas", "${KAFKA_CONSUMER_GROUP:<folder>}",
                       "keel-kafka:topics-and-schemas", "keel-kafka:producers-and-consumers", "never committed",
                       "`<topic>.DLT`", "DeadLetterSubjects", "keel-spring-boot:wire-kafka` sets up"):
            self.assertIn(needle, section, needle)
        testing = (SPRING_SKILLS / "testing/SKILL.md").read_text()
        self.assertIn("`KafkaContainer` (`apache/kafka:4.3.2`)", testing)
        self.assertIn("confluentinc/cp-schema-registry:8.3.3", testing)
        resilience = (SPRING_SKILLS / "resilience/SKILL.md").read_text()
        self.assertIn("`delivery.timeout.ms=30000` with `request.timeout.ms=10000`", resilience)
        self.assertIn("spring-boot-starter-kafka", (SPRING_SKILLS / "tooling-and-release/SKILL.md").read_text())

    def test_failed_sends_log_no_record(self):
        """A failed send is logged by topic and cause: never the key or value (adoption issue 21)."""
        _, rule = self.skill("producers-and-consumers")
        section = rule.split("## 1.", 1)[1].split("\n## ", 1)[0]
        self.assertIn("includeContents", section)
        wire = (SPRING_SKILLS / "wire-kafka/SKILL.md").read_text()
        handler = wire.split("## 4. The error handler", 1)[1].split("\n## ", 1)[0]
        self.assertIn("(references/send-logs.md)", handler)
        logs = (SPRING_SKILLS / "wire-kafka/references/send-logs.md").read_text()
        for needle in ("ProducerListener<Object, Object> kafkaProducerListener()", "setIncludeContents(false)",
                       ".setProducerListener(", "KafkaUtils.setProducerRecordFormatter(r -> r.topic())",
                       "failedSendLogsNoKeyOrValue", "org.springframework.kafka.core"):
            self.assertIn(needle, logs, needle)
        self.assertIn("max.block.ms=10000", section)
        self.assertIn("`max.block.ms: 10000`", wire)
        events = (SPRING_SKILLS / "events-and-messaging/SKILL.md").read_text()
        self.assertIn("given the app's `kafkaProducerListener`", events)
        api = ROOT / "tests" / "fixtures" / "wire-kafka" / "api" / "src"
        config = (api / "main/java/com/example/orders/common/config/KafkaConfig.java").read_text()
        self.assertIn("ProducerListener<Object, Object> kafkaProducerListener()", config)
        self.assertIn("setIncludeContents(false)", config)
        self.assertIn("KafkaUtils.setProducerRecordFormatter(r -> r.topic())", config)
        self.assertIn("max.block.ms: 10000", (api / "main/resources/application.yml").read_text())
        self.assertEqual(config.count(".setProducerListener("), 2, "both dead-letter templates")
        wiring = (api / "integrationTest/java/com/example/orders/KafkaWiringIntegrationTest.java").read_text()
        self.assertIn("failedSendLogsNoKeyOrValue", wiring)


def docker_missing():
    if shutil.which("docker") is None:
        return "requires the docker CLI on PATH"
    if subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        return "requires a running Docker daemon (docker info failed)"
    return None


def volume_names():
    return subprocess.run(["docker", "volume", "ls", "-q"], capture_output=True, text=True, check=True,
                          timeout=60).stdout.split()


E2E = os.environ.get("KEEL_E2E") == "1"
DOCKER_MISSING = docker_missing() if E2E else None
SCHEMA = {"type": "record", "name": "OrderPlaced", "namespace": "stackup.events",
          "fields": [{"name": "orderId", "type": "string"}]}


@unittest.skipUnless(E2E, "set KEEL_E2E=1 to run")
@unittest.skipIf(DOCKER_MISSING is not None, DOCKER_MISSING or "")
class KafkaStackE2ETest(unittest.TestCase):
    def test_stack_up(self):
        root = Path(tempfile.mkdtemp(prefix="keel-kafka-e2e-"))
        self.addCleanup(shutil.rmtree, root, True)
        subprocess.run(["python3", str(KEEL), "new-project", "--name", "stackup", "--root", str(root)], check=True,
                       capture_output=True)
        subprocess.run(["python3", str(KEEL), "add-component", "kafka", "--plugin", KAFKA_ID, "--assets",
                        str(KAFKA_ASSETS), "--root", str(root)], check=True, capture_output=True)
        compose = ["docker", "compose", "-f", str(root / "kafka/docker-compose.yml")]
        # Last in, first out: dev.sh down, then the volume, then the folder.
        self.addCleanup(subprocess.run, ["docker", "volume", "rm", "-f", "stackup-kafka_kafka-data"],
                        capture_output=True)
        self.addCleanup(subprocess.run, compose + ["down", "-v", "--remove-orphans"], capture_output=True)
        self.addCleanup(subprocess.run, ["./dev.sh", "down"], cwd=root, capture_output=True)

        topic = "stackup.orders.order-placed"
        with (root / "kafka/topics.sh").open("a") as topics:
            topics.write(f"topic {topic} --partitions 3 --key orderId --value order-placed.avsc\n")
        schema = root / "kafka/schemas/order-placed.avsc"
        schema.write_text(json.dumps(SCHEMA, indent=2) + "\n")

        volumes_before = set(volume_names())
        up = subprocess.run(["./dev.sh", "up"], cwd=root, capture_output=True, text=True, timeout=300)
        self.assertEqual(up.returncode, 0, up.stdout + up.stderr)
        listed = subprocess.run(compose + ["exec", "-T", "broker", "/opt/kafka/bin/kafka-topics.sh",
                                           "--bootstrap-server", "broker:29092", "--list"],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertIn(topic, listed.stdout.split())
        self.assertIn(topic + ".dlq", listed.stdout.split())
        port = json.loads((root / ".keel/project.json").read_text())["ports"]["kafka"]["schema_registry"]
        url = f"http://localhost:{port}/config/{topic}-value?defaultToGlobal=true"
        with urllib.request.urlopen(url, timeout=10) as answer:
            self.assertEqual(json.loads(answer.read())["compatibilityLevel"], "BACKWARD_TRANSITIVE")

        renamed = dict(SCHEMA, fields=[{"name": "orderNumber", "type": "string"}])
        schema.write_text(json.dumps(renamed, indent=2) + "\n")
        started = time.monotonic()
        up = subprocess.run(["./dev.sh", "up"], cwd=root, capture_output=True, text=True, timeout=180)
        self.assertLess(time.monotonic() - started, 120)
        self.assertNotEqual(up.returncode, 0, up.stdout + up.stderr)
        self.assertIn(f"{topic}-value", up.stdout + up.stderr)

        # `dev.sh down` keeps only the named data volume: nothing anonymous is left behind.
        down = subprocess.run(["./dev.sh", "down"], cwd=root, capture_output=True, text=True, timeout=120)
        self.assertEqual(down.returncode, 0, down.stdout + down.stderr)
        self.assertEqual(set(volume_names()) - volumes_before, {"stackup-kafka_kafka-data"})


if __name__ == "__main__":
    unittest.main()
