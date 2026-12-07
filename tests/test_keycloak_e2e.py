"""End-to-end check: a Spring Boot server, the shared Keycloak `iam` and the shared `obs`, from the Keel CLI.

`api` is wired to `iam` (sign-in) and `obs` (telemetry), and `iam` reports to `obs`. The test proves: `dev.sh up`
brings Keycloak (with the realm the wire-keycloak skill extends) and the Collector + LGTM up; `api`'s `./gradlew check`
passes with the Keycloak and telemetry wiring tests; `api` under `bootRun` takes a `dev-cli` token on a protected
endpoint and refuses a call without one; failed sign-ins reach Prometheus through the Collector's `prometheus/iam`
receiver; Grafana provisioned the Keycloak alert rules; `dev.sh down` leaves nothing behind.

Skipped unless KEEL_E2E=1, the local JDK is Java 25 and Docker is running (slow: real containers and a Gradle build).
Set KEEL_E2E_TIMINGS=1 to print how long each phase took.
"""
import base64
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
    "keel-keycloak@keel": REPO / "plugins" / "keel-keycloak" / "assets" / "component",
    "keel-otel@keel": REPO / "plugins" / "keel-otel" / "assets" / "component",
}
FIXTURES = Path(__file__).resolve().parent / "fixtures"
KC_FIXTURE = FIXTURES / "wire-keycloak"
OTEL_FIXTURE = FIXTURES / "wire-otel" / "api"
COMPONENTS = (("api", "keel-spring-boot@keel"), ("iam", "keel-keycloak@keel"), ("obs", "keel-otel@keel"))
COMPOSE_PROJECTS = ("orders-iam", "orders-obs")  # name: {{app_name}}-{{component}}
REALM = "orders"  # the realm is the app name
TEST_DIR = "src/integrationTest/java/com/example/orders"
WAIT = 60  # seconds: every poll below is bounded by this
WRONG_PASSWORDS = 5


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


def claims(token):
    """The payload of a JWT (not verified: the server under test does that)."""
    payload = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))


E2E = os.environ.get("KEEL_E2E") == "1"
# Probed only when the e2e tests are asked for, so a plain unittest run starts no java or docker process.
DOCKER_MISSING = docker_missing() if E2E else None
JAVA_25 = java_is_25() if E2E else False


@unittest.skipUnless(E2E, "set KEEL_E2E=1 to run")
@unittest.skipUnless(JAVA_25, "requires Java 25")
@unittest.skipIf(DOCKER_MISSING is not None, DOCKER_MISSING or "")
class KeycloakE2ETest(unittest.TestCase):
    def setUp(self):
        taken = leftovers()
        if taken:
            self.skipTest("compose projects %s already exist: %s" % (", ".join(COMPOSE_PROJECTS), taken))
        self.timings = []
        self.started = time.time()
        self.root = Path(tempfile.mkdtemp(prefix="keel-keycloak-e2e-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        keel("new-project", "--name", REALM, "--root", str(self.root))
        for folder, plugin in COMPONENTS:
            keel("add-component", folder, "--plugin", plugin, "--assets", str(ASSETS[plugin]),
                 "--root", str(self.root))
        # Cleanups run last in, first out: the server stops first (registered when started), then the containers go,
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
        steps += [lambda p=p: self.compose(p, "down", "-v", "--remove-orphans") for p in ("obs", "iam")]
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

    def http(self, url, form=None, token=None, timeout=5.0):
        """(status, body) for a GET, or a form POST when `form` is given; (None, error) when nothing answers."""
        headers = {"Authorization": "Bearer " + token} if token else {}
        data = None
        if form is not None:
            data = urllib.parse.urlencode(form).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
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

    def apply_keycloak(self, ports):
        """wire-keycloak's api files with its literal ports substituted (CLAUDE.md's project note is documentation,
        so it is left out); its realm and users additions merged into iam's realm files as the skill says."""
        api_fixture = KC_FIXTURE / "api"
        for src in sorted(p for p in api_fixture.rglob("*") if p.is_file() and p.name != "CLAUDE.md"):
            text = src.read_text()
            if src.name == "application.yml":
                text = replace_once(self, text, "http://localhost:8180/",
                                    "http://localhost:%d/" % ports["iam"]["keycloak"], count=2)
                text = replace_once(self, text, "http://localhost:4318",
                                    "http://localhost:%d" % ports["obs"]["otlp_http"], count=3)
                text = replace_once(self, text, "${SERVER_PORT:8080}", "${SERVER_PORT:%d}" % ports["api"]["http"])
            dest = self.root / "api" / src.relative_to(api_fixture)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text)

        realm_dir = self.root / "iam" / "realm"
        realm_path = realm_dir / ("%s-realm.json" % REALM)
        users_path = realm_dir / ("%s-users-0.json" % REALM)
        realm = json.loads(realm_path.read_text())
        users = json.loads(users_path.read_text())
        add = json.loads((KC_FIXTURE / "iam" / "realm-additions.json").read_text())
        realm["clients"] = realm.get("clients", []) + add["clients"]
        realm["clientScopes"] = realm["clientScopes"] + add["clientScopes"]
        realm.setdefault("roles", {}).setdefault("client", {}).update(add["roles"]["client"])
        realm.setdefault("clientScopeMappings", {}).update(add["clientScopeMappings"])
        for grant in json.loads((KC_FIXTURE / "iam" / "users-additions.json").read_text())["users"]:
            user = next(u for u in users["users"] if u["username"] == grant["username"])
            user.setdefault("clientRoles", {}).update(grant["clientRoles"])
        realm_path.write_text(json.dumps(realm, indent=2) + "\n")
        users_path.write_text(json.dumps(users, indent=2) + "\n")
        check = self.run_in(self.root / "iam", "python3", "lib/realm-check.py", "realm", REALM)
        self.assertEqual((check.returncode, check.stdout.strip()), (0, "realm ok: 1 clients"),
                         check.stdout + check.stderr)

    def apply_otel(self, ports):
        """wire-otel's delta on top of api's wire-keycloak files: its telemetry test and config are copied whole;
        build.gradle and application.yml get only the lines wire-otel adds (both fixtures share the scaffold)."""
        api = self.root / "api"
        for rel in (TEST_DIR + "/TelemetryWiringIntegrationTest.java",
                    "src/main/java/com/example/orders/common/config/ObservabilityConfig.java"):
            (api / rel).write_text((OTEL_FIXTURE / rel).read_text())

        otel_gradle = (OTEL_FIXTURE / "build.gradle").read_text()
        gradle_path = api / "build.gradle"
        gradle = gradle_path.read_text()
        archunit = "    testImplementation 'com.tngtech.archunit:archunit-junit5:1.4.1'\n"
        grafana = "    testImplementation 'org.testcontainers:testcontainers-grafana'\n"
        self.assertIn(archunit + grafana, otel_gradle)
        gradle = replace_once(self, gradle, archunit, archunit + grafana)
        version_filter = between(self, otel_gradle, "// service.version in application.yml", "\n}\n")
        test_task = "tasks.named('test') {\n"
        gradle = replace_once(self, gradle, test_task, version_filter + "\n" + test_task)
        gradle_path.write_text(gradle)

        otel_yml = (OTEL_FIXTURE / "src/main/resources/application.yml").read_text()
        added = between(self, otel_yml, '      service.version: "@version@"', "deployment.environment.name: local\n")
        namespace = "      service.namespace: orders\n"
        yml_path = api / "src/main/resources/application.yml"
        yml_path.write_text(replace_once(self, yml_path.read_text(), namespace, namespace + added))

    # --- the server ----------------------------------------------------------------------------------------------

    def start_server(self):
        env = {k: v for k, v in os.environ.items()
               if k not in ("OTEL_EXPORTER_OTLP_ENDPOINT", "OTLP_HTTP_URL", "OTEL_SERVICE_NAME", "SERVER_PORT",
                            "KEYCLOAK_ISSUER_URI", "KEYCLOAK_JWK_SET_URI")}
        log = open(self.root / "api-bootRun.log", "w")
        # Its own process group: stopping it kills Gradle, its single-use daemon and the app JVM together.
        process = subprocess.Popen(["./gradlew", "bootRun", "--no-daemon", "--console=plain"],
                                   cwd=self.root / "api", stdout=log, stderr=subprocess.STDOUT, env=env,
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

    def server_log(self):
        return (self.root / "api-bootRun.log").read_text(errors="replace")[-4000:]

    # --- Keycloak and Grafana ------------------------------------------------------------------------------------

    def token_url(self, ports):
        return "http://127.0.0.1:%d/realms/%s/protocol/openid-connect/token" % (ports["iam"]["keycloak"], REALM)

    def password_grant(self, ports, password):
        """README's `dev-cli` curl: a password grant for dev-user."""
        return self.http(self.token_url(ports), form={"grant_type": "password", "client_id": "dev-cli",
                                                      "username": "dev-user", "password": password})

    def grafana(self, ports, path, params, deadline):
        url = "http://127.0.0.1:%d%s?%s" % (ports["obs"]["grafana"], path, urllib.parse.urlencode(params))
        status, body = self.http(url, timeout=min(5.0, deadline - time.time()))
        return json.loads(body) if status == 200 else None

    def prometheus(self, ports, query, deadline):
        found = self.grafana(ports, "/api/datasources/proxy/uid/prometheus/api/v1/query", {"query": query}, deadline)
        return (found or {}).get("data", {}).get("result", [])

    def alert_rule_uids(self, ports, deadline):
        return {rule.get("uid") for rule in self.grafana(ports, "/api/v1/provisioning/alert-rules", {}, deadline)
                or []}

    # --- the test ------------------------------------------------------------------------------------------------

    def test_server_iam_and_obs(self):
        keel("wiring", "record", "api", "--to", "iam", "--root", str(self.root))
        keel("wiring", "record", "api", "--to", "obs", "--root", str(self.root))
        keel("wiring", "record", "iam", "--to", "obs", "--root", str(self.root))
        project = json.loads((self.root / ".keel" / "project.json").read_text())
        self.assertEqual(project["shared"], {"iam": ["api"], "obs": ["api", "iam"]})
        ports = project["ports"]
        collector = (self.root / "obs/collector.yaml").read_text()
        self.assertIn("prometheus/iam:", collector)
        self.assertIn("targets: [host.docker.internal:%d]" % ports["iam"]["keycloak_management"], collector)
        alerting = (self.root / "obs/grafana/alerting/infra.yaml").read_text()
        for uid in ("iam-failed-logins", "iam-lockouts"):
            self.assertIn("uid: %s" % uid, alerting)

        self.apply_keycloak(ports)  # the realm is imported only on start: edited before `up`
        self.apply_otel(ports)
        self.phase("project")

        up = self.run_in(self.root, "./dev.sh", "up", timeout=300)
        self.assertEqual(up.returncode, 0, up.stdout + up.stderr)
        self.phase("dev.sh up")

        check = self.run_in(self.root / "api", "./gradlew", "check", "--no-daemon", "--console=plain", timeout=900)
        self.assertEqual(check.returncode, 0, check.stdout[-6000:] + check.stderr[-4000:])
        reports = self.root / "api/build/test-results/integrationTest"
        for test in ("KeycloakWiringIntegrationTest", "TelemetryWiringIntegrationTest", "PingIntegrationTest"):
            report = reports / ("TEST-com.example.orders.%s.xml" % test)
            self.assertRegex(report.read_text(), r'tests="[1-9]\d*" skipped="0" failures="0" errors="0"', report)
        self.phase("api ./gradlew check")

        process = self.start_server()
        base = "http://127.0.0.1:%d" % ports["api"]["http"]

        def healthy(deadline):
            self.assertIsNone(process.poll(), "api bootRun exited\n" + self.server_log())
            status, body = self.http(base + "/actuator/health", timeout=min(2.0, deadline - time.time()))
            return status == 200 and '"UP"' in body

        self.await_all({"api /actuator/health UP": healthy})
        self.phase("bootRun to healthy")

        status, body = self.password_grant(ports, "dev-local-only")
        self.assertEqual(status, 200, body)
        token = json.loads(body)["access_token"]
        payload = claims(token)
        audience = payload.get("aud")
        self.assertIn("api-api", audience if isinstance(audience, list) else [audience], payload)
        self.assertEqual(payload["iss"], "http://localhost:%d/realms/%s" % (ports["iam"]["keycloak"], REALM))
        self.assertEqual(payload.get("resource_access", {}).get("api-api", {}).get("roles"), ["api-user"], payload)
        # /actuator/info is protected: only /v1/ping and the health checks are open.
        status, body = self.http(base + "/actuator/info", token=token)
        self.assertEqual(status, 200, body)
        status, body = self.http(base + "/actuator/info")
        self.assertEqual(status, 401, body)
        self.assertIn("UNAUTHORIZED", body)
        status, body = self.http(base + "/v1/ping")
        self.assertEqual(status, 200, body)
        self.phase("tokens on api")

        for attempt in range(WRONG_PASSWORDS):
            status, body = self.password_grant(ports, "wrong-password-%d" % attempt)
            # RFC 6749 §5.2: a wrong password on the token endpoint is 400 invalid_grant.
            self.assertEqual(status, 400, body)
            self.assertEqual(json.loads(body).get("error"), "invalid_grant", body)
        failed_logins = 'keycloak_user_events_total{realm="%s", event="login", error!=""}' % REALM

        def failed_logins_in_prometheus(deadline):
            # All five counted: the series is this run's failures, not a stray one.
            samples = self.prometheus(ports, failed_logins, deadline)
            return sum(float(sample["value"][1]) for sample in samples) >= WRONG_PASSWORDS

        def rules_provisioned(deadline):
            return {"iam-failed-logins", "iam-lockouts"} <= self.alert_rule_uids(ports, deadline)

        self.await_all({"Prometheus %s summing to %d" % (failed_logins, WRONG_PASSWORDS): failed_logins_in_prometheus,
                        "Grafana provisioned alert rules iam-failed-logins and iam-lockouts": rules_provisioned})
        self.phase("failed logins in Prometheus, rules in Grafana")

        down = self.run_in(self.root, "./dev.sh", "down", timeout=300)
        self.assertEqual(down.returncode, 0, down.stdout + down.stderr)
        self.assertEqual(leftovers(), [], "dev.sh down left containers, volumes or networks behind")
        self.phase("dev.sh down")


if __name__ == "__main__":
    unittest.main()
