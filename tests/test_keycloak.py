"""The keel-keycloak component assets: ports, rendering, the pinned image, loopback ports, tmpfs data, the setup gate,
the CI job, and (KEEL_E2E=1 with Docker) the local Keycloak itself."""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "keel-core" / "lib"))
sys.path.insert(0, str(ROOT / "tests"))

import keel_scaffold as sc  # noqa: E402
from test_kafka import compose_service, docker_missing, split_frontmatter, volume_names  # noqa: E402

KEEL = ROOT / "plugins" / "keel-core" / "bin" / "keel"
CORE_ASSETS = ROOT / "plugins" / "keel-core" / "assets"
IAM_ASSETS = ROOT / "plugins" / "keel-keycloak" / "assets" / "component"
IAM_ID = "keel-keycloak@keel"
IMAGE = "quay.io/keycloak/keycloak:26.8.2"
HEALTH = ("exec 3<>/dev/tcp/127.0.0.1/9000 && printf 'GET /health/ready HTTP/1.0\\r\\n\\r\\n' >&3 && "
          "head -1 <&3 | grep -q ' 200'")
VALUES = {"app_name": "order-hub", "AppName": "OrderHub", "base_pkg": "com.example.orderhub",
          "keel_repo": "AlexanderDavies/keel", "keel_ref": "stable"}


class KeycloakComponentTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        sc.new_project(self.root, dict(VALUES), CORE_ASSETS)

    def tearDown(self):
        self._tmp.cleanup()

    def add(self, folder="iam"):
        return sc.add_component(self.root, folder, IAM_ID, IAM_ASSETS, dict(VALUES))

    def project(self):
        return json.loads((self.root / ".keel/project.json").read_text())

    def test_stack_json(self):
        self.assertEqual(json.loads((IAM_ASSETS / "stack.json").read_text()),
                         {"component": "iam", "kind": "keycloak", "role": "shared", "source_dir": "iam",
                          "ports": {"keycloak": 8180, "keycloak_management": 9180}, "image": IMAGE, "realm": "realm",
                          "block_files": ["lib/realm-check.py", "lib/export-realm.sh"],
                          "client_label": "sign-in via",
                          "adopt_hints": [{"file": "docker-compose.y*ml",
                                           "pattern": r"^\s*image:\s*\S*keycloak/keycloak"}]})

    def test_add_iam_ports_and_render(self):
        written = self.add()
        project = self.project()
        self.assertEqual(project["ports"]["iam"], {"keycloak": 8180, "keycloak_management": 9180})
        self.assertEqual(project["stacks"]["iam"]["role"], "shared")
        self.assertEqual(project["stacks"]["iam"]["kind"], "keycloak")
        self.assertEqual(project["stacks"]["iam"]["client_label"], "sign-in via")
        self.assertEqual(project["components"]["iam"], IAM_ID)
        compose = (self.root / "iam/docker-compose.yml").read_text()
        self.assertIn("name: order-hub-iam\n", compose)
        for mapping in ('"127.0.0.1:8180:8080"', '"127.0.0.1:9180:9000"'):
            self.assertIn(mapping, compose)
        self.assertIn("KC_HOSTNAME: http://localhost:8180\n", compose)
        for name in ("realm/order-hub-realm.json", "realm/order-hub-users-0.json", "lib/realm-check.py",
                     "lib/export-realm.sh", ".env.example", ".gitignore", "README.md", "CLAUDE.md",
                     "runbooks/failed-logins.md", "runbooks/lockouts.md"):
            self.assertTrue((self.root / "iam" / name).is_file(), name)
        self.assertTrue(os.access(self.root / "iam/lib/export-realm.sh", os.X_OK))
        self.assertTrue((self.root / ".claude/rules/iam/keycloak.md").read_text().startswith(
            '---\npaths: ["iam/**"]\n'))
        self.assertIn("  iam\n", (self.root / "dev.sh").read_text())
        self.assertIn("  iam:\n", (self.root / ".github/workflows/keel.yml").read_text())
        self.assertIn("| iam | Keycloak (identity) | keel-keycloak |", (self.root / "docs/specs/product.md").read_text())
        readme = (self.root / "iam/README.md").read_text()
        self.assertIn("http://localhost:8180/realms/order-hub/protocol/openid-connect/token", readme)
        for path in written:
            if path.is_file() and (self.root / "iam" in path.parents or self.root / ".claude/rules" in path.parents):
                self.assertNotIn("{{", path.read_text(), path)
        for path in (self.root / ".github/workflows/keel.yml", self.root / "dev.sh", self.root / "docs/specs/product.md"):
            self.assertIsNone(sc.PLACEHOLDER.search(path.read_text()), path)
        check = subprocess.run([sys.executable, "lib/realm-check.py", "realm", "order-hub"], cwd=self.root / "iam",
                               capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

        # The Keel-owned helpers are refreshed by `keel upgrade`; the project's realm file is never touched.
        lib, realm = self.root / "iam/lib/realm-check.py", self.root / "iam/realm/order-hub-realm.json"
        self.assertIn("keycloak-realm-check", sc.blocks(lib.read_text()))
        self.assertIn("keycloak-export-realm", sc.blocks((self.root / "iam/lib/export-realm.sh").read_text()))
        edited = json.loads(realm.read_text())
        edited["clients"] = [{"clientId": "api-api", "bearerOnly": True}]
        realm.write_text(json.dumps(edited, indent=2) + "\n")
        hand_edited = realm.read_text()
        lib.write_text(lib.read_text().replace("MAX_ACCESS_TOKEN_SECONDS = 900", "MAX_ACCESS_TOKEN_SECONDS = 1"))
        report = sc.upgrade(self.root, sc.component_sources(self.root, "iam", IAM_ASSETS))
        self.assertIn("updated iam/lib/realm-check.py: keycloak-realm-check", report)
        self.assertEqual(lib.read_text(), (IAM_ASSETS / "skeleton/lib/realm-check.py").read_text())
        self.assertEqual(realm.read_text(), hand_edited)

    def test_skeleton_realm_default_role_and_event_retention(self):
        realm = json.loads((IAM_ASSETS / "skeleton/realm/{{app_name}}-realm.json").read_text())
        # Admin events expire (seconds, as a realm attribute: what Keycloak 26.8's event store reads).
        self.assertEqual(realm["eventsExpiration"], 604800)
        self.assertEqual(realm["attributes"]["adminEventsExpiration"], "604800")
        self.assertIs(realm.get("adminEventsDetailsEnabled", False), False)
        # The default role is declared with Keycloak's own composites, so wire-keycloak can add each server's role
        # to it; without `defaultRole` the import makes a second `default-roles-<app>-1` the default.
        self.assertEqual(realm["defaultRole"]["name"], "default-roles-{{app_name}}")
        roles = {r["name"]: r for r in realm["roles"]["realm"]}
        self.assertEqual(set(roles), {"offline_access", "uma_authorization", "default-roles-{{app_name}}"})
        self.assertEqual(roles["default-roles-{{app_name}}"]["composites"],
                         {"realm": ["offline_access", "uma_authorization"],
                          "client": {"account": ["view-profile", "manage-account"]}})

    def test_ports_skip_ones_already_recorded(self):
        project = self.project()
        project["ports"] = {"api": {"http": 8180, "management": 9180}}
        (self.root / ".keel/project.json").write_text(json.dumps(project))
        self.add()
        self.assertEqual(self.project()["ports"]["iam"], {"keycloak": 8181, "keycloak_management": 9181})
        compose = (self.root / "iam/docker-compose.yml").read_text()
        self.assertIn('"127.0.0.1:8181:8080"', compose)
        self.assertIn('"127.0.0.1:9181:9000"', compose)
        self.assertIn("KC_HOSTNAME: http://localhost:8181\n", compose)

    def test_image_pinned_and_loopback(self):
        self.assertEqual(json.loads((IAM_ASSETS / "stack.json").read_text())["image"], IMAGE)
        found = 0
        for path in IAM_ASSETS.rglob("*"):
            if path.is_file():
                text = path.read_text()
                self.assertNotIn(":latest", text, path)
                for image in re.findall(r"quay\.io/keycloak/keycloak(?::[\w.-]+)?", text):
                    found += 1
                    self.assertEqual(image, IMAGE, path)
        compose = (IAM_ASSETS / "skeleton/docker-compose.yml").read_text()
        self.assertEqual(re.findall(r"(?m)^    image: (\S+)$", compose), [IMAGE] * 3)
        self.assertGreaterEqual(found, 4)
        # CI starts the same compose file, so it runs the same image.
        self.assertIn("docker compose up -d --wait keycloak", (IAM_ASSETS / "ci-job.yml").read_text())
        published = re.findall(r'(?m)^      - "([^" ]*:\d+)"$', compose)
        self.assertEqual(published, ["127.0.0.1:{{port_keycloak}}:8080", "127.0.0.1:{{port_keycloak_management}}:9000"])
        self.assertNotRegex(compose, r"(?m)^volumes:")
        keycloak = compose_service(compose, "keycloak")
        self.assertIn("      - ./realm:/opt/keycloak/data/import:ro\n", keycloak)
        self.assertIn("    tmpfs:\n      - /opt/keycloak/data:uid=1000,gid=0,mode=0770\n", keycloak)
        self.assertIn('command: ["start-dev", "--import-realm"]', keycloak)
        self.assertIn(HEALTH, keycloak)
        self.assertIn("interval: 2s", keycloak)
        for setting in ("KC_HOSTNAME: http://localhost:{{port_keycloak}}", 'KC_HEALTH_ENABLED: "true"',
                        'KC_METRICS_ENABLED: "true"', 'KC_EVENT_METRICS_USER_ENABLED: "true"'):
            self.assertIn(setting, keycloak)
        for name in ("KC_BOOTSTRAP_ADMIN_USERNAME", "KC_BOOTSTRAP_ADMIN_PASSWORD"):
            self.assertRegex(keycloak, rf"(?m)^      {name}: \$\{{{name}:\?[^}}]+\}}$")
            self.assertRegex((IAM_ASSETS / "skeleton/.env.example").read_text(), rf"(?m)^{name}=\S+$")
        self.assertIn(".env", (IAM_ASSETS / "skeleton/.gitignore").read_text().split())

    def test_setup_gates_ready(self):
        compose = (IAM_ASSETS / "skeleton/docker-compose.yml").read_text()
        ready, setup = compose_service(compose, "ready"), compose_service(compose, "setup")
        self.assertRegex(ready, r"depends_on:\n      setup:\n        condition: service_completed_successfully")
        self.assertRegex(setup, r"depends_on:\n      keycloak:\n        condition: service_healthy")
        self.assertIn('restart: "no"', setup)
        self.assertIn('entrypoint: ["/bin/bash", "-c"]', setup)
        for needle in ("--config /tmp/kcadm.config", "--server http://keycloak:8080", "clientId=dev-cli",
                       "publicClient=true", "directAccessGrantsEnabled=true", "standardFlowEnabled=false",
                       "default-client-scopes", "kc-admin-api", "-r {{app_name}}"):
            self.assertIn(needle, setup, needle)
        for name in ("KC_BOOTSTRAP_ADMIN_USERNAME", "KC_BOOTSTRAP_ADMIN_PASSWORD"):
            self.assertIn(f"{name}: ${{{name}:?", setup)

    def test_ci_job(self):
        job = (IAM_ASSETS / "ci-job.yml").read_text()
        self.assertTrue(job.startswith("  {{component}}:\n"))
        check = job.index("python3 lib/realm-check.py realm {{app_name}}")
        env = job.index("cp -n .env.example .env")
        up = job.index("docker compose up -d --wait keycloak")
        self.assertLess(env, check)  # so logs and `down -v` work when the check fails
        self.assertLess(check, up)
        self.assertRegex(job, r"if: failure\(\)\n\s+working-directory: \{\{component\}\}\n\s+run: docker compose "
                              r"logs --tail 50")
        self.assertRegex(job, r"if: always\(\)\n\s+working-directory: \{\{component\}\}\n\s+run: docker compose "
                              r"down -v")

    def test_rules_digest_and_docs(self):
        rules = (IAM_ASSETS / "rules/keycloak.md").read_text()
        self.assertTrue(rules.startswith('---\npaths: ["{{component}}/**"]\n---\n'))
        self.assertIn("keycloak-rules", sc.blocks(rules))
        for needle in ("keel-keycloak:realm", "keel-keycloak:tokens-and-clients", "Load before editing", "master",
                       "users-0.json", "${", "PKCE", "S256", "lib/export-realm.sh", "brute-force",
                       "python3 lib/realm-check.py realm {{app_name}}"):
            self.assertIn(needle, rules, needle)
        self.assertIn("keycloak", sc.blocks((IAM_ASSETS / "CLAUDE.md").read_text()))
        self.assertEqual((IAM_ASSETS / "product-row.md").read_text(),
                         "| {{component}} | Keycloak (identity) | keel-keycloak |\n")
        self.assertEqual((IAM_ASSETS / "dev-entry.sh").read_text(), "  {{component}}\n")
        readme = (IAM_ASSETS / "skeleton/README.md").read_text()
        for needle in ("../dev.sh up", "{{port_keycloak}}", "{{port_keycloak_management}}", "client_id=dev-cli",
                       "username=dev-user", "lib/export-realm.sh", "docker compose restart", "HTTPS", "hostname",
                       "database", "admin console"):
            self.assertIn(needle, readme, needle)
        for name, uid in (("failed-logins", "{{component}}-failed-logins"), ("lockouts", "{{component}}-lockouts")):
            runbook = (IAM_ASSETS / "skeleton/runbooks" / f"{name}.md").read_text()
            self.assertIn(f"Alert `{uid}`", runbook, name)
            self.assertIn("keycloak_user_events_total", runbook, name)


IAM_PLUGIN = ROOT / "plugins" / "keel-keycloak"
SPRING_SKILLS = ROOT / "plugins" / "keel-spring-boot" / "skills"


class KeycloakSkillsTests(unittest.TestCase):
    def skill(self, name):
        return split_frontmatter(IAM_PLUGIN / "skills" / name / "SKILL.md")

    def test_keycloak_skills_and_reviewer(self):
        for name in ("realm", "tokens-and-clients", "scaffold", "refresh"):
            meta, text = self.skill(name)
            self.assertRegex(meta, r"(?m)^name: " + name + "$", name)
            self.assertRegex(meta, r"(?m)^description: Use when ", name)
            self.assertLessEqual(len(text.splitlines()), 150, name)
        realm = self.skill("realm")[1]
        for needle in ("export-realm.sh", "users-0.json", "${", "${NAME:?", "PKCE", "S256", "master",
                       '"fullScopeAllowed": false', "basic", "roles", "kc-admin-api", "bruteForceProtected",
                       "revokeRefreshToken", "eventsExpiration", "python3 lib/realm-check.py realm",
                       "keel-keycloak:tokens-and-clients", "HTTPS", "default-roles-<app>", "defaultRole",
                       '"adminEventsExpiration": "604800"'):
            self.assertIn(needle, realm, needle)
        tokens = self.skill("tokens-and-clients")[1]
        for needle in ("aud", "sub", "503", "Retry-After", "401", "kid", "client credentials", "<server>-api",
                       "<server>-user", "view-users", "issuer", "clock skew", "introspection", "never logged",
                       "keel-keycloak:realm", "keel-spring-boot:wire-keycloak", "kc-admin-api",
                       '"realm-management": [{"client": "<client>", "roles": ["view-users"]}]',
                       "serviceAccountClientId", "in the client's", "fullScopeAllowed: false"):
            self.assertIn(needle, tokens, needle)

        meta, scaffold = self.skill("scaffold")
        self.assertRegex(meta, r"(?m)^disable-model-invocation: true$")
        for needle in ("$ARGUMENTS", "--plugin keel-keycloak@keel", '"${CLAUDE_PLUGIN_ROOT}/assets/component"',
                       "docker compose config -q", "python3 lib/realm-check.py realm", "keel-specs check",
                       "git commit", "keel checkpoint", "keel wiring candidates <folder>"):
            self.assertIn(needle, scaffold, needle)
        meta, refresh = self.skill("refresh")
        # /keel-core:upgrade invokes each refresh skill itself, so (as keel-kafka's) it stays model-invocable.
        self.assertNotIn("disable-model-invocation", meta)
        for needle in ("keel-keycloak@keel",
                       'keel upgrade --component <folder> "${CLAUDE_PLUGIN_ROOT}/assets/component"',
                       "`removed by project: <id> in <file>`", "lib/realm-check.py", "lib/export-realm.sh"):
            self.assertIn(needle, refresh, needle)

        meta, reviewer = split_frontmatter(IAM_PLUGIN / "agents/reviewer.md")
        self.assertRegex(meta, r"(?m)^name: reviewer$")
        self.assertRegex(meta, r"(?m)^description: Use when ")
        self.assertEqual(re.findall(r"(?m)^  - (keel-keycloak:[\w-]+)$", meta),
                         ["keel-keycloak:realm", "keel-keycloak:tokens-and-clients"])
        self.assertNotIn("Agent", re.search(r"(?m)^tools: (.*)$", meta).group(1))
        rows = re.findall(r"(?m)^\| (\d+) \|", reviewer)
        self.assertEqual(rows, [str(n) for n in range(1, 23)])

    def test_spring_skills_and_contract(self):
        security = (SPRING_SKILLS / "security-and-config/SKILL.md").read_text()
        section = security.split("### 16.1", 1)[1].split("### 16.4", 1)[0]
        for needle in ("<server>-api", "issuer-uri", "jwk-set-uri", "keel-keycloak:tokens-and-clients",
                       "keel-keycloak:realm", "keel-spring-boot:wire-keycloak", "jwt.getSubject()", "view-users",
                       "client credentials", "JwtValidators.createDefaultWithIssuer(issuer)", "JwtClaimValidator",
                       "withJwkSource", "AuthenticationServiceException"):
            self.assertIn(needle, section, needle)
        errors = (SPRING_SKILLS / "api-and-errors/SKILL.md").read_text()
        producers = errors.split("### 14.3", 1)[1]
        for needle in ("oauth2ResourceServer(o -> o.authenticationEntryPoint(", "exceptionHandling",
                       "error_description"):
            self.assertIn(needle, producers, needle)
        testing = (SPRING_SKILLS / "testing/SKILL.md").read_text()
        self.assertIn("quay.io/keycloak/keycloak:26.8.2", testing)
        self.assertIn("token helper", testing)
        examples = (SPRING_SKILLS / "testing/references/examples.md").read_text()
        self.assertIn("quay.io/keycloak/keycloak:26.8.2", examples)
        self.assertIn("jwk-set-uri", examples)
        resilience = (SPRING_SKILLS / "resilience/SKILL.md").read_text()
        row = next(line for line in resilience.splitlines() if line.startswith("| OIDC / JWKS"))
        for needle in ("503", "Retry-After", "401", "kid", "readiness"):
            self.assertIn(needle, row, needle)
        contract = (ROOT / "plugins/keel-core/assets/templates/contract.md").read_text()
        self.assertIn("audience `<server>-api`", contract)

    def test_no_stale_audience_or_image(self):
        tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True,
                                 check=True).stdout.splitlines()
        stale_audience = "audience `<app>-api`"
        stale_image = "keycloak:" + "26.0"
        for name in tracked:
            path = ROOT / name
            # The plan quotes the stale tag in this test's own description.
            if name.startswith("docs/plans/") or not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            self.assertNotIn(stale_image, text, name)
            if name.startswith("plugins/"):
                self.assertNotIn(stale_audience, text, name)

class DevShEnvTest(unittest.TestCase):
    """`dev.sh up` gives a component its `.env` from `.env.example` when it has none, and never overwrites one."""

    def test_up_copies_env_example_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, fake = Path(tmp) / "app", Path(tmp) / "bin"
            root.mkdir()
            fake.mkdir()
            sc.new_project(root, dict(VALUES), CORE_ASSETS)
            dev = root / "dev.sh"
            dev.write_text(dev.read_text().replace("# keel:end components", "iam\n# keel:end components"))
            (root / "iam").mkdir()
            (root / "iam/docker-compose.yml").write_text("services: {}\n")
            (root / "iam/.env.example").write_text("A=1\n")
            (fake / "docker").write_text("#!/bin/sh\nexit 0\n")
            (fake / "docker").chmod(0o755)
            env = dict(os.environ, PATH=str(fake) + os.pathsep + os.environ["PATH"])
            for shell in ("/bin/bash", "bash"):
                (root / "iam/.env").unlink() if (root / "iam/.env").exists() else None
                up = subprocess.run([shell, str(dev), "up"], capture_output=True, text=True, env=env)
                self.assertEqual(up.returncode, 0, (shell, up.stderr))
                self.assertEqual((root / "iam/.env").read_text(), "A=1\n", shell)
                (root / "iam/.env").write_text("A=2\n")
                up = subprocess.run([shell, str(dev), "up"], capture_output=True, text=True, env=env)
                self.assertEqual(up.returncode, 0, (shell, up.stderr))
                self.assertEqual((root / "iam/.env").read_text(), "A=2\n", shell)


E2E = os.environ.get("KEEL_E2E") == "1"
DOCKER_MISSING = docker_missing() if E2E else None


def jwt_claims(token):
    payload = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))


@unittest.skipUnless(E2E, "set KEEL_E2E=1 to run")
@unittest.skipIf(DOCKER_MISSING is not None, DOCKER_MISSING or "")
class KeycloakStackE2ETest(unittest.TestCase):
    def test_stack_up(self):
        root = Path(tempfile.mkdtemp(prefix="keel-keycloak-e2e-"))
        self.addCleanup(shutil.rmtree, root, True)
        subprocess.run(["python3", str(KEEL), "new-project", "--name", "stackup", "--root", str(root)], check=True,
                       capture_output=True)
        subprocess.run(["python3", str(KEEL), "add-component", "iam", "--plugin", IAM_ID, "--assets",
                        str(IAM_ASSETS), "--root", str(root)], check=True, capture_output=True)
        iam = root / "iam"
        compose = ["docker", "compose", "-f", str(iam / "docker-compose.yml")]
        # Last in, first out: dev.sh down, then compose down as a backstop, then the folder.
        self.addCleanup(subprocess.run, compose + ["down", "-v", "--remove-orphans"], capture_output=True)
        self.addCleanup(subprocess.run, ["./dev.sh", "down"], cwd=root, capture_output=True)

        # What a server joining iam adds: a client that only receives tokens, and a client scope of the same name
        # whose audience mapper puts it in `aud`.
        realm_file = iam / "realm/stackup-realm.json"
        realm = json.loads(realm_file.read_text())
        realm["clients"] = [{"clientId": "api-api", "enabled": True, "bearerOnly": False, "publicClient": False,
                             "standardFlowEnabled": False, "implicitFlowEnabled": False,
                             "directAccessGrantsEnabled": False, "serviceAccountsEnabled": False,
                             "fullScopeAllowed": False, "protocol": "openid-connect"}]
        realm["clientScopes"].append({
            "name": "api-api", "protocol": "openid-connect",
            "attributes": {"include.in.token.scope": "false", "display.on.consent.screen": "false"},
            "protocolMappers": [{"name": "api-api audience", "protocol": "openid-connect",
                                 "protocolMapper": "oidc-audience-mapper", "consentRequired": False,
                                 "config": {"included.client.audience": "api-api", "access.token.claim": "true",
                                            "id.token.claim": "false", "introspection.token.claim": "true"}}]})
        realm_file.write_text(json.dumps(realm, indent=2) + "\n")
        check = subprocess.run(["python3", "lib/realm-check.py", "realm", "stackup"], cwd=iam, capture_output=True,
                               text=True)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

        volumes_before = set(volume_names())
        up = subprocess.run(["./dev.sh", "up"], cwd=root, capture_output=True, text=True, timeout=300)
        self.assertEqual(up.returncode, 0, up.stdout + up.stderr)
        self.assertTrue((iam / ".env").is_file())
        ports = json.loads((root / ".keel/project.json").read_text())["ports"]["iam"]
        base = f"http://localhost:{ports['keycloak']}"
        issuer = f"{base}/realms/stackup"
        with urllib.request.urlopen(f"{issuer}/.well-known/openid-configuration", timeout=10) as answer:
            self.assertEqual(json.loads(answer.read())["issuer"], issuer)

        def token():
            form = urllib.parse.urlencode({"grant_type": "password", "client_id": "dev-cli", "username": "dev-user",
                                           "password": "dev-local-only"}).encode()
            try:
                with urllib.request.urlopen(f"{issuer}/protocol/openid-connect/token", data=form, timeout=10) as answer:
                    return jwt_claims(json.loads(answer.read())["access_token"])
            except urllib.error.HTTPError as error:
                logs = subprocess.run(compose + ["logs", "--tail", "40", "setup", "keycloak"], capture_output=True,
                                      text=True).stdout
                self.fail(f"token: {error.code} {error.read().decode()}\n{logs}")

        def assert_token(claims):
            aud = claims["aud"] if isinstance(claims["aud"], list) else [claims["aud"]]
            self.assertIn("api-api", aud)
            self.assertFalse([a for a in aud if "/admin/realms" in a], aud)
            self.assertEqual(claims["iss"], issuer)
            self.assertIn("sub", claims)
            self.assertIn("resource_access", claims)

        assert_token(token())
        # `setup` is idempotent: a second `up` finds dev-cli and attaches the scopes again.
        up = subprocess.run(["./dev.sh", "up"], cwd=root, capture_output=True, text=True, timeout=300)
        self.assertEqual(up.returncode, 0, up.stdout + up.stderr)
        assert_token(token())

        # Export what is running: no users, built-in clients or dev-cli, and it passes the check.
        container = subprocess.run(compose + ["ps", "-q", "keycloak"], capture_output=True, text=True,
                                   check=True).stdout.strip()
        exported = subprocess.run(["bash", "lib/export-realm.sh", container], cwd=iam, capture_output=True,
                                  text=True, timeout=120)
        self.assertEqual(exported.returncode, 0, exported.stdout + exported.stderr)
        self.assertIn("realm ok:", exported.stdout)
        realm = json.loads(realm_file.read_text())
        self.assertNotIn("users", realm)
        self.assertEqual([c["clientId"] for c in realm["clients"]], ["api-api"])
        self.assertIn("api-api", [s["name"] for s in realm["clientScopes"]])

        # A wildcard redirect fails the check.
        realm["clients"].append({"clientId": "web", "publicClient": True, "standardFlowEnabled": True,
                                 "fullScopeAllowed": False, "redirectUris": ["*"],
                                 "attributes": {"pkce.code.challenge.method": "S256"}})
        realm_file.write_text(json.dumps(realm, indent=2) + "\n")
        check = subprocess.run(["python3", "lib/realm-check.py", "realm", "stackup"], cwd=iam, capture_output=True,
                               text=True)
        self.assertEqual(check.returncode, 1, check.stdout + check.stderr)
        self.assertIn("redirect URI contains *", check.stdout + check.stderr)

        # `dev.sh down` leaves no container and no volume.
        down = subprocess.run(["./dev.sh", "down"], cwd=root, capture_output=True, text=True, timeout=120)
        self.assertEqual(down.returncode, 0, down.stdout + down.stderr)
        left = subprocess.run(["docker", "ps", "-aq", "--filter", "label=com.docker.compose.project=stackup-iam"],
                              capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual(left, [])
        self.assertEqual(set(volume_names()) - volumes_before, set())


if __name__ == "__main__":
    unittest.main()
