"""End-to-end check that a scaffolded Spring Boot skeleton builds and enforces its boundaries.

Skipped unless KEEL_E2E=1 and the local JDK is Java 25 (slow: runs a real Gradle build).
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
KEEL = REPO / "plugins" / "keel-core" / "bin" / "keel"
ASSETS = REPO / "plugins" / "keel-spring-boot" / "assets" / "component"


def java_is_25():
    try:
        out = subprocess.run(["java", "-version"], capture_output=True, text=True).stderr
    except OSError:
        return False
    return re.search(r'version "25[."]', out) is not None


@unittest.skipUnless(os.environ.get("KEEL_E2E") == "1", "set KEEL_E2E=1 to run")
@unittest.skipUnless(java_is_25(), "requires Java 25")
class SkeletonE2ETest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="keel-e2e-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        run = lambda *a: subprocess.run(
            ["python3", str(KEEL), *a], check=True, capture_output=True, text=True)
        run("new-project", "--name", "orders", "--root", str(self.root))
        run("add-component", "server", "--plugin", "keel-spring-boot@keel",
            "--assets", str(ASSETS), "--root", str(self.root))
        self.server = self.root / "server"

    def gradle_check(self):
        return subprocess.run(
            ["./gradlew", "check", "--console=plain"], cwd=self.server,
            capture_output=True, text=True)

    def test_clean_skeleton_passes(self):
        result = self.gradle_check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_domain_violation_fails_check(self):
        bad = self.server / "src/main/java/com/example/orders/domain/Bad.java"
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_text(
            "package com.example.orders.domain;\n\n"
            "/** Planted violation: a domain class that depends on Spring. */\n"
            "@org.springframework.stereotype.Component\n"
            "public class Bad {}\n")
        result = self.gradle_check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("domainIsIsolated", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
