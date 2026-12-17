"""keel-keycloak's realm-check.py: the rules, the users file, --normalise, and export-realm.sh's contract."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "keel-core" / "lib"))

import keel_scaffold as sc  # noqa: E402

SKELETON = ROOT / "plugins" / "keel-keycloak" / "assets" / "component" / "skeleton"
CHECK = SKELETON / "lib" / "realm-check.py"
EXPORT = SKELETON / "lib" / "export-realm.sh"
FIXTURES = ROOT / "tests" / "fixtures" / "realm-check"
APP = "orders"

# fixture -> (client or realm the line must name, rule text it must carry)
RULES = {
    "wildcard-redirect": ("orders-web", "redirect URI contains *"),
    "wildcard-origin": ("orders-web", "web origin contains *"),
    "implicit-flow": ("orders-web", "implicitFlowEnabled"),
    "direct-grants": ("orders-web", "directAccessGrantsEnabled"),
    "no-pkce": ("orders-web", "public client without PKCE S256"),
    "literal-secret": ("orders-api", "secret is not a ${...} placeholder"),
    "lifespan": ("orders", "accessTokenLifespan above 900"),
    "refresh-reuse": ("orders", "revokeRefreshToken is not true"),
    "no-brute-force": ("orders", "bruteForceProtected is not true"),
    "ssl-none": ("orders", "sslRequired is none"),
    "users-in-realm": ("orders", "users in the realm file"),
    "service-account-credentials": ("orders", "users in the realm file"),
    "service-account-email": ("orders", "users in the realm file"),
    "service-account-and-person": ("orders", "users in the realm file"),
    "full-scope": ("orders-web", "fullScopeAllowed is not false"),
    "no-roles-scope": ("orders", "clientScopes lacks roles"),
    "master-realm": ("master", "realm is master"),
    "other-realm": ("shop", "realm name is not orders"),
    "builtin-client": ("account", "built-in client: remove it, Keycloak creates it"),
    "dev-cli": ("dev-cli", "dev-cli: remove it, setup creates it"),
    "events-off": ("orders", "eventsEnabled is not true"),
    "events-forever": ("orders", "eventsExpiration not set or above 604800"),
    "events-long": ("orders", "eventsExpiration not set or above 604800"),
    "admin-events-off": ("orders", "adminEventsEnabled is not true"),
    "admin-events-details": ("orders", "adminEventsDetailsEnabled is true"),
    "admin-events-forever": ("orders", "attributes.adminEventsExpiration not set or above 604800"),
    "admin-events-long": ("orders", "attributes.adminEventsExpiration not set or above 604800"),
}


def render_dir(dest: Path) -> None:
    for src in (SKELETON / "realm").iterdir():
        (dest / src.name.replace("{{app_name}}", APP)).write_text(sc.render(src.read_text(), {"app_name": APP}))


class RealmCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def check(self, realm_dir: Path):
        return subprocess.run([sys.executable, str(CHECK), str(realm_dir), APP], capture_output=True, text=True,
                              cwd=str(SKELETON))

    def realm_dir(self, fixture: str, users: str = None) -> Path:
        d = self.tmp / fixture
        d.mkdir()
        shutil.copy(FIXTURES / (fixture + ".json"), d / f"{APP}-realm.json")
        if users:
            shutil.copy(FIXTURES / (users + ".json"), d / f"{APP}-users-0.json")
        return d

    def test_skeleton_realm_passes(self):
        d = self.tmp / "skel"
        d.mkdir()
        render_dir(d)
        r = self.check(d)
        self.assertEqual((r.returncode, r.stdout), (0, "realm ok: 0 clients\n"), r.stdout + r.stderr)

    def test_fixture_baseline_passes(self):
        r = self.check(self.realm_dir("good"))
        self.assertEqual((r.returncode, r.stdout), (0, "realm ok: 2 clients\n"), r.stdout + r.stderr)

    def test_each_rule_fails(self):
        for fixture, (who, rule) in RULES.items():
            with self.subTest(fixture):
                r = self.check(self.realm_dir(fixture))
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn(f"{APP}-realm.json: {who}: {rule}\n", r.stdout)

    def test_users_file_allowed(self):
        r = self.check(self.realm_dir("good", users="users-ok"))
        self.assertEqual(r.returncode, 0, r.stdout)
        d = self.tmp / "skel2"
        d.mkdir()
        render_dir(d)
        r = self.check(d)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_users_file_password_must_be_local(self):
        r = self.check(self.realm_dir("good", users="users-bad"))
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"{APP}-users-0.json: u: password is not marked local-only\n", r.stdout)

    def test_service_account_users_allowed_in_realm(self):
        # A service account's role grant is client configuration: production imports only the realm file.
        r = self.check(self.realm_dir("service-account-ok"))
        self.assertEqual((r.returncode, r.stdout), (0, "realm ok: 2 clients\n"), r.stdout + r.stderr)

    def test_normalise_keeps_service_account_grants(self):
        src = FIXTURES / "export-service-account.json"
        r = subprocess.run([sys.executable, str(CHECK), "--normalise", str(src)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["users"], [{"username": "service-account-orders-api", "enabled": True,
                                         "serviceAccountClientId": "orders-api",
                                         "realmRoles": ["default-roles-orders"],
                                         "clientRoles": {"realm-management": ["view-users"],
                                                         "orders-api": ["orders-user"]}}])
        self.assertEqual(out["clientScopeMappings"],
                         {"realm-management": [{"client": "orders-api", "roles": ["view-users"]}]})
        self.assertNotIn("realm-management", out["roles"]["client"])
        d = self.tmp / "sa-after"
        d.mkdir()
        (d / f"{APP}-realm.json").write_text(r.stdout)
        c = self.check(d)
        self.assertEqual((c.returncode, c.stdout), (0, "realm ok: 2 clients\n"), c.stdout)
        f = self.tmp / "sa-once.json"
        f.write_text(r.stdout)
        twice = subprocess.run([sys.executable, str(CHECK), "--normalise", str(f)], capture_output=True, text=True)
        self.assertEqual(r.stdout, twice.stdout)

    def test_normalise_round_trip(self):
        src = FIXTURES / "export.json"
        self.assertEqual(self.check(self.realm_dir("good")).returncode, 0)
        before = self.tmp / "before"
        before.mkdir()
        shutil.copy(src, before / f"{APP}-realm.json")
        self.assertEqual(self.check(before).returncode, 1)  # an export fails until normalised
        r = subprocess.run([sys.executable, str(CHECK), "--normalise", str(src)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        names = [c["clientId"] for c in out["clients"]]
        self.assertEqual(names, ["orders-api", "orders-web"])
        self.assertNotIn("users", out)
        self.assertNotIn("federatedUsers", out)
        self.assertNotIn("abc", r.stdout)
        self.assertEqual(out["clients"][0]["secret"], "${ORDERS_API_SECRET}")
        self.assertNotIn("realm-management", out["roles"]["client"])
        self.assertIn("orders-api", out["roles"]["client"])
        self.assertNotIn("account", out["clientScopeMappings"])
        d = self.tmp / "after"
        d.mkdir()
        (d / f"{APP}-realm.json").write_text(r.stdout)
        c = self.check(d)
        self.assertEqual((c.returncode, c.stdout), (0, "realm ok: 2 clients\n"), c.stdout)

    def test_normalise_is_idempotent(self):
        once = subprocess.run([sys.executable, str(CHECK), "--normalise", str(FIXTURES / "export.json")],
                              capture_output=True, text=True).stdout
        f = self.tmp / "once.json"
        f.write_text(once)
        twice = subprocess.run([sys.executable, str(CHECK), "--normalise", str(f)], capture_output=True,
                               text=True).stdout
        self.assertEqual(once, twice)

    def test_missing_realm_file_fails(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        (empty / f"{APP}-users-0.json").write_text('{"users": []}')
        for d in (self.tmp / "nope", empty):
            with self.subTest(str(d.name)):
                r = self.check(d)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertEqual(r.stdout, f"{d}: no *-realm.json found\n")

    def test_usage(self):
        r = subprocess.run([sys.executable, str(CHECK)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("usage:", r.stderr)

    def test_keel_block(self):
        text = CHECK.read_text()
        lines = text.splitlines()
        self.assertTrue(lines[0].startswith("#!"))
        self.assertEqual(lines[1], "# keel:begin keycloak-realm-check")
        self.assertEqual(lines[-1], "# keel:end keycloak-realm-check")
        self.assertEqual(list(sc.blocks(text)), ["keycloak-realm-check"])
        self.assertNotIn("{{", text)
        self.assertEqual(sc.render(text, {}), text)


class ExportScriptTest(unittest.TestCase):
    def test_script_shape(self):
        text = EXPORT.read_text()
        lines = text.splitlines()
        self.assertEqual(lines[0], "#!/usr/bin/env bash")
        self.assertEqual(lines[1], "# keel:begin keycloak-export-realm")
        self.assertEqual(lines[-1], "# keel:end keycloak-export-realm")
        self.assertIn("--normalise", text)
        self.assertNotIn("users-0", text)  # the users file is never a target

    def test_syntax_and_usage(self):
        self.assertEqual(subprocess.run(["/bin/bash", "-n", str(EXPORT)]).returncode, 0)
        r = subprocess.run(["/bin/bash", str(EXPORT)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("usage:", r.stderr)

    def test_export_with_stub_docker(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        comp = tmp / "iam"
        (comp / "lib").mkdir(parents=True)
        (comp / "realm").mkdir()
        shutil.copy(CHECK, comp / "lib")
        shutil.copy(EXPORT, comp / "lib")
        (comp / "realm" / f"{APP}-realm.json").write_text("{}")
        users = comp / "realm" / f"{APP}-users-0.json"
        users.write_text('{"keep": "me"}')
        bin_ = tmp / "bin"
        bin_.mkdir()
        stub = bin_ / "docker"
        stub.write_text('#!/bin/sh\n'
                        'echo "$@" >> "$STUB_LOG"\n'
                        'case "$*" in *"cat /tmp/"*) cat "$STUB_EXPORT";; esac\n'
                        'exit 0\n')
        stub.chmod(0o755)
        import os
        env = dict(os.environ, PATH=f"{bin_}:{os.environ['PATH']}", STUB_LOG=str(tmp / "log"),
                   STUB_EXPORT=str(FIXTURES / "export.json"))
        r = subprocess.run(["/bin/bash", str(comp / "lib" / "export-realm.sh"), "kc-box"], capture_output=True,
                           text=True, env=env, cwd=str(tmp))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("realm ok: 2 clients", r.stdout)
        out = json.loads((comp / "realm" / f"{APP}-realm.json").read_text())
        self.assertEqual([c["clientId"] for c in out["clients"]], ["orders-api", "orders-web"])
        self.assertEqual(users.read_text(), '{"keep": "me"}')
        log = (tmp / "log").read_text()
        self.assertIn("exec kc-box", log)
        self.assertIn("partial-export", log)
        self.assertIn("-q exportClients=true", log)


if __name__ == "__main__":
    unittest.main()
