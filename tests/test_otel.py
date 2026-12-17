"""The keel-otel component assets: ports, rendering, pinned images, the health gate, the pipeline, a valid config."""
import contextlib
import io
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

import keel_components as kc  # noqa: E402
import keel_scaffold as sc  # noqa: E402

CORE_ASSETS = ROOT / "plugins" / "keel-core" / "assets"
PG_ASSETS = ROOT / "plugins" / "keel-postgres" / "assets" / "component"
OTEL_ASSETS = ROOT / "plugins" / "keel-otel" / "assets" / "component"
KAFKA_ASSETS = ROOT / "plugins" / "keel-kafka" / "assets" / "component"
KEYCLOAK_ASSETS = ROOT / "plugins" / "keel-keycloak" / "assets" / "component"
FIXTURE = ROOT / "tests" / "fixtures" / "assets" / "shared-otel"
OTEL_ID = "keel-otel@keel"
COLLECTOR_IMAGE = "otel/opentelemetry-collector-contrib:0.166.0"
BACKEND_IMAGE = "grafana/otel-lgtm:0.42.0"
VALUES = {"app_name": "order-hub", "AppName": "OrderHub", "base_pkg": "com.example.orderhub",
          "keel_repo": "AlexanderDavies/keel", "keel_ref": "stable"}
METRIC = "http_server_request_duration_seconds"


def docker_available():
    if shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


def pipelines(collector):
    """{pipeline name: processors list} for every pipeline under `service.pipelines`."""
    found, name = {}, None
    for line in collector[collector.index("\nservice:"):].splitlines():
        header = re.match(r"^    ([\w/-]+):\s*$", line)
        if header:
            name = header.group(1)
        processors = re.match(r"^      processors: \[(.*)\]\s*$", line)
        if processors and name:
            found[name] = [p.strip() for p in processors.group(1).split(",")]
    return found


def compose_service(compose, service):
    match = re.search(rf"(?ms)^  {service}:\n(.*?)(?=^  \S|^\S|\Z)", compose)
    return match.group(1) if match else ""


class OtelComponentTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        sc.new_project(self.root, dict(VALUES), CORE_ASSETS)

    def tearDown(self):
        self._tmp.cleanup()

    def add(self, folder, plugin_id=OTEL_ID, assets=OTEL_ASSETS):
        return sc.add_component(self.root, folder, plugin_id, assets, dict(VALUES))

    def project(self):
        return json.loads((self.root / ".keel/project.json").read_text())

    def test_add_obs_ports_and_render(self):
        written = self.add("obs")
        self.assertEqual(self.project()["ports"]["obs"], {"otlp_grpc": 4317, "otlp_http": 4318, "grafana": 3000})
        self.assertEqual(self.project()["stacks"]["obs"]["role"], "shared")
        compose = (self.root / "obs/docker-compose.yml").read_text()
        self.assertIn("name: order-hub-obs\n", compose)
        for mapping in ('"127.0.0.1:4317:4317"', '"127.0.0.1:4318:4318"', '"127.0.0.1:3000:3000"'):
            self.assertIn(mapping, compose)
        for name in ("collector.yaml", "README.md", "CLAUDE.md", "grafana/dashboards/red.json",
                     "grafana/dashboards/collector.json"):
            self.assertTrue((self.root / "obs" / name).is_file(), name)
        self.assertTrue((self.root / ".claude/rules/obs/otel.md").read_text().startswith('---\npaths: ["obs/**"]\n'))
        self.assertIn("  obs\n", (self.root / "dev.sh").read_text())
        self.assertIn("  obs:\n", (self.root / ".github/workflows/keel.yml").read_text())
        self.assertIn("| obs | OpenTelemetry (Collector + Grafana LGTM) | keel-otel |",
                      (self.root / "docs/specs/product.md").read_text())
        for path in written:
            if path.is_file() and (self.root / "obs" in path.parents or self.root / ".claude/rules" in path.parents):
                self.assertNotIn("{{", path.read_text(), path)
        for path in (self.root / ".github/workflows/keel.yml", self.root / "dev.sh", self.root / "docs/specs/product.md"):
            self.assertIsNone(sc.PLACEHOLDER.search(path.read_text()), path)  # keel.yml keeps GitHub's ${{ }}
        for path in (OTEL_ASSETS / "skeleton/grafana").rglob("*.json"):
            json.loads(path.read_text())

    def test_obs_ports_skip_ports_recorded_in_this_project_only(self):
        """Allocation is per project: it skips this project's recorded ports, never probes the host or another
        project (two projects on one machine both get the defaults until one moves a port by hand)."""
        project = self.project()
        project["ports"] = {"other": {"http": 4318}}
        (self.root / ".keel/project.json").write_text(json.dumps(project))
        self.add("obs")
        self.assertEqual(self.project()["ports"]["obs"], {"otlp_grpc": 4317, "otlp_http": 4319, "grafana": 3000})
        compose = (self.root / "obs/docker-compose.yml").read_text()
        self.assertIn('"127.0.0.1:4319:4318"', compose)
        with tempfile.TemporaryDirectory() as other:
            sc.new_project(Path(other), dict(VALUES), CORE_ASSETS)
            sc.add_component(Path(other), "obs", OTEL_ID, OTEL_ASSETS, dict(VALUES))
            ports = json.loads((Path(other) / ".keel/project.json").read_text())["ports"]["obs"]
        self.assertEqual(ports, {"otlp_grpc": 4317, "otlp_http": 4318, "grafana": 3000})

    def test_images_pinned(self):
        stack = json.loads((OTEL_ASSETS / "stack.json").read_text())
        self.assertEqual(stack["collector_image"], COLLECTOR_IMAGE)
        self.assertEqual(stack["backend_image"], BACKEND_IMAGE)
        found = 0
        for path in OTEL_ASSETS.rglob("*"):
            if path.is_file() and path.suffix in (".yml", ".yaml", ".json", ".md"):
                text = path.read_text()
                self.assertNotIn(":latest", text, path)
                for image in re.findall(r"(?:otel/opentelemetry-collector[\w-]*|grafana/otel-lgtm)(?::[\w.]+)?", text):
                    found += 1
                    self.assertIn(image, (COLLECTOR_IMAGE, BACKEND_IMAGE), path)
        self.assertGreaterEqual(found, 4)
        collector = (OTEL_ASSETS / "skeleton/collector.yaml").read_text()
        self.assertRegex(collector, r"(?m)^exporters:\n  otlp_http:\n    endpoint: http://lgtm:4318$")
        for path in OTEL_ASSETS.rglob("*"):
            if path.is_file():
                self.assertNotIn("otlphttp", path.read_text(), path)

    def test_health_gate(self):
        compose = (OTEL_ASSETS / "skeleton/docker-compose.yml").read_text()
        lgtm, collector = compose_service(compose, "lgtm"), compose_service(compose, "collector")
        self.assertIn("healthcheck:", lgtm)
        self.assertIn("curl -sf http://collector:13133/ && curl -sf http://localhost:3000/api/health", lgtm)
        self.assertNotIn("healthcheck:", collector)
        self.assertIn('extra_hosts: ["host.docker.internal:host-gateway"]', collector)
        self.assertIn('"127.0.0.1:{{port_grafana}}:3000"', lgtm)
        self.assertNotRegex(lgtm, r":431[78]\"")  # the backend's own OTLP ports stay inside the project
        collector_yaml = (OTEL_ASSETS / "skeleton/collector.yaml").read_text()
        self.assertRegex(collector_yaml, r"(?m)^  health_check:\n    endpoint: 0\.0\.0\.0:13133$")
        self.assertRegex(collector_yaml, r"(?m)^  extensions: \[health_check\]$")

    def test_processor_order(self):
        self.add("orders-db", "keel-postgres@keel", PG_ASSETS)
        self.add("obs")
        kc.record_shared(self.root, "obs", ["orders-db"], OTEL_ASSETS)
        found = pipelines((self.root / "obs/collector.yaml").read_text())
        self.assertEqual(set(found), {"traces", "metrics", "logs", "metrics/infra"})
        for name, processors in found.items():
            self.assertEqual(processors[0], "memory_limiter", name)
            self.assertEqual(processors[-1], "batch", name)
        for name in ("traces", "metrics", "logs"):
            self.assertEqual(found[name], ["memory_limiter", "resource_detection", "redaction", "batch"], name)

    def test_redaction_patterns(self):
        collector = (OTEL_ASSETS / "skeleton/collector.yaml").read_text()
        self.assertIn("allow_all_keys: true", collector)
        self.assertRegex(collector, r"(?m)^    summary: silent$")  # no attribute that would split metric series
        section = collector[collector.index("  redaction:"):collector.index("  batch:")]
        keys = re.findall(r"(?m)^      - '(.+)'$", section[section.index("blocked_key_patterns:"):
                                                             section.index("blocked_values:")])
        values = re.findall(r"(?m)^      - '(.+)'$", section[section.index("blocked_values:"):])
        for key in ("authorization", "http.request.header.authorization", "http.request.header.cookie",
                    "http.request.header.set-cookie", "http.request.header.x-api-key", "db.password", "Password",
                    "client_secret", "api_key"):
            self.assertTrue(any(re.search(k, key) for k in keys), key)
        for key in ("http.route", "order.id", "user.tokens_used", "http.request.header.accept", "db.system.name"):
            self.assertFalse(any(re.search(k, key) for k in keys), key)
        samples = ("jane.doe@example.com", "Bearer eyJhbGciOiJIUzI1NiJ9.e30.abc", "4111 1111 1111 1111",
                   "4111-1111-1111-1111", "4111111111111111", "5555 5555 5555 4444", "2223003122003222",
                   "3782 822463 10005", "6011111111111117", "card 4012888888881881 declined",
                   "https://api.example.com/cb?access_token=abc123&state=x", "/login?id_token=xyz.def",
                   "GET /v1?apikey=s3cr3t", "?page=2&api_key=s3cr3t", "url.query: token=s3cr3t",
                   "refresh_token=abc", "/r?API-KEY=s3cr3t",
                   "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxMjMifQ.c2lnbmF0dXJl",
                   "jwt eyJhbGciOiJIUzI1NiJ9.e30.abc in a log line")
        for sample in samples:
            self.assertTrue(any(re.search(v, sample) for v in values), sample)
        for harmless in ("order 42", "2026-12-06T10:00:00Z", "trace 4bf92f3577b34da6a3ce929d0e0e4736",
                         "1234567890123456", "1796509055895", "550e8400-e29b-41d4-a716-446655440000",
                         "id 9007199254740993", "tokens_used=5", "llm.tokens_used=5", "?sort=token&page=2",
                         "mytoken=abc", "apikeys_count=3", "dGhpcyBpcyBub3QgYSBqd3Q=", "eyJhbGciOiJIUzI1NiJ9",
                         "version 1.2.3", "ZXhhbXBsZQ.c2Vjb25k.dGhpcmQ"):
            self.assertFalse(any(re.search(v, harmless) for v in values), harmless)

    def test_memory_limit_fixed(self):
        collector = (OTEL_ASSETS / "skeleton/collector.yaml").read_text()
        self.assertRegex(collector, r"(?m)^  memory_limiter:\n    check_interval: 1s\n    limit_mib: 512\n"
                                    r"    spike_limit_mib: 128$")

    def test_host_ports_loopback_only(self):
        compose = (OTEL_ASSETS / "skeleton/docker-compose.yml").read_text()
        published = re.findall(r'(?m)^      - "([^"]*:\d+)"$', compose)
        self.assertEqual(len(published), 3, published)
        for mapping in published:
            self.assertTrue(mapping.startswith("127.0.0.1:{{port_"), mapping)

    def test_receiver_template_matches_fixture(self):
        for name in ("receivers/postgresql.yaml", "receivers/kafka_metrics.yaml", "alerts/kafka.yaml",
                     "receivers/keycloak.yaml", "alerts/keycloak.yaml",
                     "skeleton/grafana/alerting/infra.yaml"):
            self.assertEqual((OTEL_ASSETS / name).read_text(), (FIXTURE / name).read_text(), name)
        stack, fixture = (json.loads((path / "stack.json").read_text()) for path in (OTEL_ASSETS, FIXTURE))
        for key in ("receivers", "client_alerts", "block_files"):
            self.assertEqual(stack[key], fixture[key], key)
        self.assertEqual(stack["receivers"], {"postgres": "receivers/postgresql.yaml",
                                              "kafka": "receivers/kafka_metrics.yaml",
                                              "keycloak": "receivers/keycloak.yaml"})
        self.assertEqual(stack["client_alerts"], {"kafka": "alerts/kafka.yaml", "keycloak": "alerts/keycloak.yaml"})
        self.assertEqual(stack["block_files"], ["collector.yaml", "grafana/alerting/infra.yaml"])
        self.assertEqual((OTEL_ASSETS / "receivers/kafka_metrics.yaml").read_text(),
                         'kafka_metrics/{{component}}:\n  brokers: ["host.docker.internal:{{port_kafka_collector}}"]\n'
                         "  scrapers: [brokers, topics, consumers]\n  collection_interval: 15s\n")
        infra = (OTEL_ASSETS / "skeleton/grafana/alerting/infra.yaml").read_text()
        self.assertTrue(infra.startswith("apiVersion: 1\n# "))
        self.assertTrue(infra.endswith("\n# keel:begin otel-infra-alerts\n{{shared_alerts}}\n# keel:end otel-infra-alerts\n"))
        collector = (OTEL_ASSETS / "skeleton/collector.yaml").read_text()
        self.assertIn("\n  # keel:begin otel-receivers\n{{shared_receivers}}\n  # keel:end otel-receivers\n", collector)
        self.assertIn("\n    # keel:begin otel-pipelines\n{{shared_pipeline}}\n    # keel:end otel-pipelines\n",
                      collector)

    def test_record_rerenders_real_collector(self):
        self.add("orders-db", "keel-postgres@keel", PG_ASSETS)
        self.add("obs")
        added, report = kc.record_shared(self.root, "obs", ["orders-db"])
        self.assertEqual(added, ["orders-db"])
        collector = (self.root / "obs/collector.yaml").read_text()
        self.assertIn("  postgresql/orders-db:\n    endpoint: host.docker.internal:5432\n", collector)
        self.assertIn("    username: order_hub_monitor\n", collector)
        self.assertIn("        - postgresql/orders-db\n", collector)

    def test_dashboards_and_alerts(self):
        grafana = OTEL_ASSETS / "skeleton/grafana"
        red = json.loads((grafana / "dashboards/red.json").read_text())
        variables = {v["name"]: v for v in red["templating"]["list"]}
        self.assertIn("service", variables)
        exprs = [t["expr"] for p in red["panels"] for t in p.get("targets", [])]
        self.assertGreaterEqual(len(exprs), 3)
        for expr in exprs:
            self.assertIn(METRIC, expr)
            self.assertIn("$service", expr)
        collector = json.loads((grafana / "dashboards/collector.json").read_text())
        self.assertTrue(any("otelcol_" in t["expr"] for p in collector["panels"] for t in p.get("targets", [])))
        provider = (grafana / "dashboards/dashboards.yaml").read_text()
        self.assertIn("apiVersion: 1", provider)
        rules = (grafana / "alerting/burn-rate.yaml").read_text()
        self.assertIn(METRIC, rules)
        self.assertNotIn("http_server_requests", rules)
        uids = re.findall(r"(?m)^      - uid: ([\w-]+)$", rules)
        self.assertEqual(sorted(uids), ["availability-fast-burn", "availability-slow-burn", "latency-fast-burn",
                                        "latency-slow-burn"])
        self.assertEqual(re.findall(r"(?m)^          runbook_url: (.+)$", rules),
                         [f"{{{{component}}}}/runbooks/{uid}.md" for uid in uids])
        for uid in uids:
            self.assertTrue((OTEL_ASSETS / f"skeleton/runbooks/{uid}.md").is_file(), uid)
        self.assertIn('http_response_status_code=~"5.."', rules)
        self.assertIn('le="0.5"', rules)
        for slo in ("99.5% of requests answer without a 5xx", "99% of requests answer within 0.5 s"):
            self.assertIn(slo, rules)
        for window in ("[5m]", "[1h]", "[30m]", "[6h]"):
            self.assertIn(window, rules)
        readme = (OTEL_ASSETS / "skeleton/README.md").read_text()
        for uid in uids:
            self.assertIn(f"(runbooks/{uid}.md)", readme)

    def test_ci_job_validates(self):
        job = (OTEL_ASSETS / "ci-job.yml").read_text()
        self.assertTrue(job.startswith("  {{component}}:\n"))
        self.assertIn(COLLECTOR_IMAGE, job)
        self.assertIn("validate --config=/etc/otelcol-contrib/collector.yaml", job)

    def test_obs_record_backfilled(self):
        self.add("obs")
        project = self.project()
        old = project["stacks"]["obs"]
        old["receivers"] = {"postgres": "receivers/kept.yaml"}  # a value the project has: never overwritten
        del old["client_alerts"]
        old["block_files"] = ["collector.yaml"]
        old["client_label"] = "kept label"
        (self.root / ".keel/project.json").write_text(json.dumps(project, indent=2, sort_keys=True) + "\n")
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sc.main(["upgrade", "--root", str(self.root), "--assets", str(CORE_ASSETS),
                            "--component", "obs", str(OTEL_ASSETS)])
        self.assertEqual(code, 0, buffer.getvalue())
        obs = self.project()["stacks"]["obs"]
        self.assertEqual(obs["receivers"], {"postgres": "receivers/kept.yaml", "kafka": "receivers/kafka_metrics.yaml",
                                            "keycloak": "receivers/keycloak.yaml"})
        self.assertEqual(obs["client_alerts"], {"kafka": "alerts/kafka.yaml", "keycloak": "alerts/keycloak.yaml"})
        self.assertEqual(obs["block_files"], ["collector.yaml"])
        self.assertEqual(obs["client_label"], "kept label")
        self.assertEqual({k: v for k, v in obs.items() if k not in ("receivers", "client_alerts", "block_files",
                                                                     "client_label")},
                         {k: v for k, v in old.items() if k not in ("receivers", "block_files", "client_label")})

    def test_record_kafka_renders_real_receiver_and_alerts(self):
        self.add("kafka", "keel-kafka@keel", KAFKA_ASSETS)
        self.add("obs")
        self.assertEqual(sc.blocks((self.root / "obs/grafana/alerting/infra.yaml").read_text()),
                         {"otel-infra-alerts": "groups: []\n"})
        added, report = kc.record_shared(self.root, "obs", ["kafka"])
        self.assertEqual(added, ["kafka"])
        self.assertEqual(report, ["updated obs/collector.yaml: otel-receivers, otel-pipelines",
                                  "updated obs/grafana/alerting/infra.yaml: otel-infra-alerts"])
        collector = (self.root / "obs/collector.yaml").read_text()
        self.assertIn('  kafka_metrics/kafka:\n    brokers: ["host.docker.internal:9094"]\n', collector)
        self.assertIn("        - kafka_metrics/kafka\n", collector)
        infra = (self.root / "obs/grafana/alerting/infra.yaml").read_text()
        self.assertEqual(re.findall(r"(?m)^      - uid: (\S+)$", infra), ["kafka-consumer-lag", "kafka-dead-letters"])
        readme = (OTEL_ASSETS / "skeleton/README.md").read_text() + (OTEL / "README.md").read_text()
        self.assertIn("grafana/alerting/infra.yaml", readme)

    @unittest.skipUnless(docker_available(), "needs Docker")
    def test_collector_validates(self):
        self.add("orders-db", "keel-postgres@keel", PG_ASSETS)
        self.add("billing-db", "keel-postgres@keel", PG_ASSETS)
        self.add("kafka", "keel-kafka@keel", KAFKA_ASSETS)
        self.add("iam", "keel-keycloak@keel", KEYCLOAK_ASSETS)
        self.add("obs")
        config = self.root / "obs/collector.yaml"
        self.assertNotIn("postgresql/", config.read_text())
        self.validate(config)
        kc.record_shared(self.root, "obs", ["orders-db", "billing-db"], OTEL_ASSETS)
        text = config.read_text()
        self.assertIn("postgresql/orders-db:", text)
        self.assertIn("postgresql/billing-db:", text)
        self.validate(config)
        kc.record_shared(self.root, "obs", ["kafka"], OTEL_ASSETS)
        text = config.read_text()
        self.assertIn("kafka_metrics/kafka:", text)
        self.assertIn("        - postgresql/billing-db\n        - postgresql/orders-db\n        - kafka_metrics/kafka\n",
                      text)
        self.validate(config)
        kc.record_shared(self.root, "obs", ["iam"], OTEL_ASSETS)
        text = config.read_text()
        self.assertIn("prometheus/iam:", text)
        self.assertIn("        - kafka_metrics/kafka\n        - prometheus/iam\n", text)
        self.validate(config)

    @unittest.skipUnless(docker_available(), "needs Docker")
    def test_grafana_provisions_infra_alerts(self):
        """Grafana loads infra.yaml with no Kafka client (`groups: []`) and with one (its two rules)."""
        self.add("kafka", "keel-kafka@keel", KAFKA_ASSETS)
        self.add("obs")
        alerting = self.root / "alerting"
        alerting.mkdir()
        infra = self.root / "obs/grafana/alerting/infra.yaml"
        (alerting / "infra-empty.yaml").write_text(infra.read_text())
        kc.record_shared(self.root, "obs", ["kafka"], OTEL_ASSETS)
        shutil.copy(infra, alerting / "infra.yaml")
        name = f"keel-test-lgtm-{os.getpid()}"
        started = subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "-p", "127.0.0.1::3000", "-v",
                                  f"{alerting}:/otel-lgtm/grafana/conf/provisioning/alerting:ro", BACKEND_IMAGE],
                                 capture_output=True, text=True, timeout=120)
        self.assertEqual(started.returncode, 0, started.stderr)
        self.addCleanup(subprocess.run, ["docker", "rm", "-f", name], capture_output=True)
        port = subprocess.run(["docker", "port", name, "3000/tcp"], capture_output=True, text=True,
                              timeout=30).stdout.split(":")[-1].strip()
        url = f"http://127.0.0.1:{port}/api/v1/provisioning/alert-rules"
        rules, deadline = None, time.monotonic() + 180
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(url, timeout=5) as response:
                    rules = json.loads(response.read().decode("utf-8"))
                if rules:
                    break
            except (OSError, ValueError):
                pass
            time.sleep(2)
        logs = subprocess.run(["docker", "logs", name], capture_output=True, text=True).stderr[-3000:]
        self.assertIsNotNone(rules, logs)
        self.assertEqual(sorted(rule["uid"] for rule in rules), ["kafka-consumer-lag", "kafka-dead-letters"], logs)
        self.assertEqual({rule["ruleGroup"] for rule in rules}, {"kafka-kafka"})

    def validate(self, config):
        result = subprocess.run(["docker", "run", "--rm", "-v", f"{config}:/etc/otelcol-contrib/collector.yaml:ro",
                                 COLLECTOR_IMAGE, "validate", "--config=/etc/otelcol-contrib/collector.yaml"],
                                capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


OTEL = ROOT / "plugins" / "keel-otel"
SPRING_SKILLS = ROOT / "plugins" / "keel-spring-boot" / "skills"


def split_frontmatter(path):
    """(frontmatter text, body) of a skill or agent file."""
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", path.read_text(), re.DOTALL)
    return match.group(1), match.group(2)


class OtelSkillsTests(unittest.TestCase):
    def skill(self, name):
        return split_frontmatter(OTEL / "skills" / name / "SKILL.md")

    def test_every_export_is_bounded(self):
        # Adoption issue 22: Boot's defaults leave a 10 s connect and a 30 s span-processor wait, and the
        # metrics properties never reach Micrometer's sender; the skeleton and every wired server state the bounds.
        section = self.skill("telemetry")[1].split("## 8.", 1)[1].split("\n## ", 1)[0]
        for needle in ("management.opentelemetry.tracing.export.timeout", "otlp.connect-timeout",
                       "Micrometer's OTLP sender", "1 s", "never block"):
            self.assertIn(needle, section, needle)
        spring = ROOT / "plugins/keel-spring-boot"
        ymls = [spring / "assets/component/skeleton/src/main/resources/application.yml",
                *sorted((ROOT / "tests/fixtures").glob("wire-*/api/src/main/resources/application.yml"))]
        self.assertEqual(len(ymls), 5)
        for yml in ymls:
            text = yml.read_text()
            tracing = text.split("    tracing:\n", 1)[1].split("    logging:\n", 1)[0]
            logging = text.split("    logging:\n", 1)[1].split("\n  tracing:", 1)[0]
            for block, name in ((tracing, "tracing"), (logging, "logging")):
                self.assertRegex(block, r"(?m)^          timeout: 10s$", (yml, name))
                self.assertRegex(block, r"(?m)^          connect-timeout: 2s$", (yml, name))
            self.assertRegex(tracing.split("        otlp:", 1)[0], r"(?m)^        timeout: 10s\b", yml)
            self.assertNotIn("read-timeout", text, yml)
        older = " ".join((spring / "skills/wire-otel/SKILL.md").read_text().split())
        self.assertIn("the export bounds", older)


        for name in ("telemetry", "dashboards-and-alerts", "scaffold", "refresh"):
            meta, text = self.skill(name)
            self.assertRegex(meta, r"(?m)^name: " + name + "$", name)
            self.assertRegex(meta, r"(?m)^description: Use when ", name)
            self.assertLessEqual(len(text.splitlines()), 150, name)
        telemetry = self.skill("telemetry")[1]
        for needle in ("memory_limiter", "traceparent", "semantic convention", "cardinality", "span link",
                       "otlp_http", "OTEL_EXPORTER_OTLP_ENDPOINT", "http.server.request.duration", "trace_id",
                       "fail-open", "parent-based", "tail_sampling", "redaction", "keel-otel:dashboards-and-alerts"):
            self.assertIn(needle, telemetry, needle)
        # Micrometer's OTLP registry records no exemplars: nothing may promise them on a Keel server.
        self.assertIn("Micrometer's OTLP registry (a Keel Spring Boot server) records none", telemetry)
        for path in (OTEL / "skills/dashboards-and-alerts/SKILL.md", *OTEL_ASSETS.glob("skeleton/runbooks/*.md")):
            self.assertNotIn("exemplar", path.read_text(), path.name)
        red_description = [p.get("description", "") for p in json.loads(
            (OTEL_ASSETS / "skeleton/grafana/dashboards/red.json").read_text())["panels"]]
        self.assertFalse(any("exemplars link" in d for d in red_description))
        # Boot reads only OTEL_SERVICE_NAME and OTEL_RESOURCE_ATTRIBUTES itself; the rest are Spring properties.
        self.assertNotIn("OTEL_EXPORTER_OTLP_TIMEOUT", telemetry)
        for needle in ("management.tracing.sampling.probability", "management.opentelemetry.tracing.export.otlp.timeout"):
            self.assertIn(needle, telemetry, needle)
        dashboards = self.skill("dashboards-and-alerts")[1]
        for needle in ("burn rate", "runbook", "RED", "USE", "service_name", METRIC, 'le="0.5"', "14.4", "runbook_url"):
            self.assertIn(needle, dashboards, needle)

        meta, scaffold = self.skill("scaffold")
        self.assertRegex(meta, r"(?m)^disable-model-invocation: true$")
        for needle in ("$ARGUMENTS", "--plugin keel-otel@keel", '"${CLAUDE_PLUGIN_ROOT}/assets/component"',
                       "docker compose config -q", "keel-specs check", "git commit", "keel checkpoint",
                       "keel wiring candidates <folder>", "as in `/keel-core:add-component`"):
            self.assertIn(needle, scaffold, needle)
        refresh = self.skill("refresh")[1]
        self.assertIn("keel-otel@keel", refresh)
        for plugin in ("keel-otel", "keel-postgres", "keel-spring-boot"):
            text = (ROOT / "plugins" / plugin / "skills/refresh/SKILL.md").read_text()
            self.assertIn("`removed by project: <id> in <file>`", text, plugin)
            self.assertNotIn("missing block", text, plugin)
        self.assertIn('keel upgrade --component <folder> "${CLAUDE_PLUGIN_ROOT}/assets/component"', refresh)

        meta, reviewer = split_frontmatter(OTEL / "agents/reviewer.md")
        self.assertRegex(meta, r"(?m)^name: reviewer$")
        self.assertRegex(meta, r"(?m)^description: Use when ")
        self.assertEqual(re.findall(r"(?m)^  - (keel-otel:[\w-]+)$", meta),
                         ["keel-otel:telemetry", "keel-otel:dashboards-and-alerts"])
        rows = re.findall(r"(?m)^\| (\d+) \|", reviewer)
        self.assertEqual(rows, [str(n) for n in range(1, 21)])

        observability = (SPRING_SKILLS / "observability/SKILL.md").read_text()
        self.assertIn("keel-otel:telemetry", observability)
        self.assertIn("http.server.request.duration", observability)
        self.assertIn("traceparent", (SPRING_SKILLS / "events-and-messaging/SKILL.md").read_text())


if __name__ == "__main__":
    unittest.main()
