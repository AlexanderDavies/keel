"""dev.sh rendered from the template: bash 3.2 safety and honest compose failures (fake docker on PATH)."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "plugins" / "keel-core"
sys.path.insert(0, str(CORE / "lib"))

import keel_scaffold as sc  # noqa: E402

VALUES = {"app_name": "orders", "AppName": "Orders", "base_pkg": "com.example.orders",
          "keel_repo": "AlexanderDavies/keel", "keel_ref": "stable"}
SHELLS = ["/bin/bash", "bash"]


class DevShTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.root = self.tmp / "app"
        self.root.mkdir()
        sc.new_project(self.root, dict(VALUES), CORE / "assets")
        self.bin = self.tmp / "bin"
        self.bin.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def fake_docker(self, code):
        script = self.bin / "docker"
        script.write_text("#!/bin/sh\nexit %d\n" % code)
        script.chmod(0o755)

    def add_component(self, name, compose):
        dev = self.root / "dev.sh"
        dev.write_text(dev.read_text().replace("# keel:end components", name + "\n# keel:end components"))
        (self.root / name).mkdir()
        if compose:
            (self.root / name / "docker-compose.yml").write_text("services: {}\n")

    def run_dev(self, shell, *args):
        env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ["PATH"])
        return subprocess.run([shell, str(self.root / "dev.sh"), *args], capture_output=True, text=True, env=env)

    def test_up_with_no_components(self):
        self.fake_docker(0)
        for shell in SHELLS:
            for cmd in ("up", "down", "status"):
                r = self.run_dev(shell, cmd)
                self.assertEqual(r.returncode, 0, (shell, cmd, r.stderr))
                self.assertNotIn("unbound variable", r.stderr)

    def test_compose_failure_fails(self):
        self.fake_docker(1)
        self.add_component("db", compose=True)
        for shell in SHELLS:
            self.assertNotEqual(self.run_dev(shell, "up").returncode, 0, shell)

    def test_failed_up_prints_logs_of_failed_containers(self):
        script = self.bin / "docker"
        script.write_text("#!/bin/sh\n"
                          "case \"$4\" in\n"
                          "  up) exit 3 ;;\n"
                          "  ps) printf 'broker 0\\nsetup 1\\n' ;;\n"
                          "  logs) shift 4; echo \"logs of: $*\" ;;\n"
                          "esac\n")
        script.chmod(0o755)
        self.add_component("kafka", compose=True)
        for shell in SHELLS:
            r = self.run_dev(shell, "up")
            self.assertEqual(r.returncode, 3, (shell, r.stderr))
            self.assertIn("logs of: --no-color --tail 50 setup\n", r.stderr, shell)

    def test_every_command_gives_a_fresh_clone_its_env(self):
        # A compose file that reads `${NAME:?}` from `.env` fails without it: the fake docker fails likewise.
        script = self.bin / "docker"
        script.write_text('#!/bin/sh\n[ -f "$(dirname "$3")/.env" ] || { echo "no .env" >&2; exit 1; }\n')
        script.chmod(0o755)
        self.add_component("iam", compose=True)
        (self.root / "iam/.env.example").write_text("A=1\n")
        for shell in SHELLS:
            for cmd in ("down", "status", "up"):
                (self.root / "iam/.env").unlink() if (self.root / "iam/.env").exists() else None
                r = self.run_dev(shell, cmd)
                self.assertEqual(r.returncode, 0, (shell, cmd, r.stderr))
                self.assertEqual((self.root / "iam/.env").read_text(), "A=1\n", (shell, cmd))

    def test_env_example_without_compose_file_is_not_copied(self):
        self.fake_docker(0)
        self.add_component("api", compose=False)
        (self.root / "api/.env.example").write_text("A=1\n")
        for shell in SHELLS:
            for cmd in ("up", "down", "status"):
                self.assertEqual(self.run_dev(shell, cmd).returncode, 0, (shell, cmd))
                self.assertFalse((self.root / "api/.env").exists(), (shell, cmd))

    def test_missing_compose_file_is_skipped(self):
        self.fake_docker(1)
        self.add_component("api", compose=False)
        for shell in SHELLS:
            self.assertEqual(self.run_dev(shell, "up").returncode, 0, shell)


if __name__ == "__main__":
    unittest.main()
