"""End-to-end check: an iOS app scaffolded through the Keel CLI, its gate on the simulator, the layering check and the
server wiring.

Proves: `app`'s `scripts/coverage.sh` exits 0 with coverage at or above the gate; a forbidden package dependency fails
the gate with the `check-layers` line before xcodebuild runs; with `api` added and `app` wired to it, Debug-Local carries
`api`'s recorded port and the gate (which includes DataHome's fixture decode test, reading
`docs/contracts/fixtures/home-ping-response-ok.json` in place) passes. No Gradle build is run for `api`.

Skipped unless KEEL_E2E=1, xcodebuild, xcodegen and swiftlint are on PATH and the simulator runtime pinned in the app's
`.test-simulator` is installed. Set KEEL_E2E_TIMINGS=1 to print how long each phase took.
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
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
KEEL = REPO / "plugins" / "keel-core" / "bin" / "keel"
IOS_ASSETS = REPO / "plugins" / "keel-ios" / "assets" / "component"
IOS_PLUGIN = ("keel-ios@keel", IOS_ASSETS)
API_PLUGIN = ("keel-spring-boot@keel", REPO / "plugins" / "keel-spring-boot" / "assets" / "component")
PINNED = IOS_ASSETS / "skeleton" / ".test-simulator"
APP_NAME = "Orders"
GATE_TIMEOUT = 600  # seconds per coverage.sh run
FOUNDATION_NETWORK_DEP = '        .package(path: "../OrdersFoundationNetwork"),\n'
XCODEBUILD_MARKER = "▶ generate"  # coverage.sh prints this step marker only after check-layers has passed


def kill_group(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def run(args, cwd=None, timeout=120):
    """Runs `args` in its own session with a hard timeout; on timeout or interrupt the whole process group (xcodebuild,
    simulator helpers) is killed and the error propagates."""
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


def pinned_runtime():
    for line in PINNED.read_text().splitlines():
        if line.startswith("runtime="):
            return line.split("=", 1)[1].strip()
    return None


def prerequisite_missing():
    """Names the missing prerequisite, or returns None when the gate can run here."""
    for tool in ("xcodebuild", "xcodegen", "swiftlint"):
        if shutil.which(tool) is None:
            return "requires %s on PATH" % tool
    runtime = pinned_runtime()
    try:
        out = run(["xcrun", "simctl", "list", "runtimes", "-j"], timeout=60).stdout
        runtimes = json.loads(out)["runtimes"]
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as e:
        return "requires a working xcrun simctl (%s)" % e
    if not any(r.get("name") == runtime and r.get("isAvailable") for r in runtimes):
        return "requires the pinned simulator runtime %s (xcodebuild -downloadPlatform iOS)" % runtime
    return None


E2E = os.environ.get("KEEL_E2E") == "1"
# Probed only when the e2e tests are asked for, so a plain unittest run starts no Xcode process.
MISSING = prerequisite_missing() if E2E else None


@unittest.skipUnless(E2E, "set KEEL_E2E=1 to run")
@unittest.skipIf(MISSING is not None, MISSING or "")
class IosE2ETest(unittest.TestCase):
    def setUp(self):
        self.timings = []
        self.started = time.time()
        self.root = Path(tempfile.mkdtemp(prefix="keel-ios-e2e-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.addCleanup(self.delete_simulator)
        keel("new-project", "--name", "orders", "--root", str(self.root))
        self.app = self.root / "app"

    def add(self, folder, plugin, *values):
        args = ["add-component", folder, "--plugin", plugin[0], "--assets", str(plugin[1]), "--root", str(self.root)]
        for value in values:
            args += ["--value", value]
        keel(*args)

    def delete_simulator(self):
        """Removes every `Orders-Tests` device: named after the app, so another project also named orders shares it."""
        try:
            out = run(["xcrun", "simctl", "list", "devices", "-j"], timeout=60).stdout
            for devices in json.loads(out)["devices"].values():
                for device in devices:
                    if device["name"] == APP_NAME + "-Tests":
                        run(["xcrun", "simctl", "shutdown", device["udid"]], timeout=120)  # fails harmlessly if off
                        run(["xcrun", "simctl", "delete", device["udid"]], timeout=120)
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
            pass

    def phase(self, name):
        now = time.time()
        self.timings.append("%s %.0fs" % (name, now - self.started))
        self.started = now
        if os.environ.get("KEEL_E2E_TIMINGS") == "1":
            print("  [timing] " + self.timings[-1], file=sys.stderr)

    def gate(self):
        return run(["./scripts/coverage.sh"], cwd=self.app, timeout=GATE_TIMEOUT)

    def assert_gate_passes(self):
        result = self.gate()
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output[-6000:])
        match = re.search(r"coverage (\d+(?:\.\d+)?)% \(gate 90%\)", result.stdout)
        self.assertIsNotNone(match, output[-3000:])
        self.assertGreaterEqual(float(match.group(1)), 90.0, output[-3000:])
        return result

    def test_gate_passes_on_a_fresh_app(self):
        self.add("app", IOS_PLUGIN, "bundle_id=com.example.orders.app")
        self.phase("project")
        self.assert_gate_passes()
        self.phase("coverage.sh")

    def test_layering_violation_fails_the_gate_before_xcodebuild(self):
        self.add("app", IOS_PLUGIN, "bundle_id=com.example.orders.app")
        package = self.app / "Packages" / "OrdersFeatureHome" / "Package.swift"
        text = package.read_text()
        anchor = '        .package(path: "../OrdersDataHome"),\n'
        self.assertEqual(text.count(anchor), 1)
        package.write_text(text.replace(anchor, anchor + FOUNDATION_NETWORK_DEP))
        result = self.gate()
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, output[-4000:])
        self.assertIn("check-layers: OrdersFeatureHome -> OrdersFoundationNetwork:", output)
        self.assertNotIn(XCODEBUILD_MARKER, output)
        self.assertNotIn("xcodebuild", output)
        self.assertNotIn("** TEST", output)
        self.assertFalse((self.app / "Orders.xcodeproj").exists(), "xcodegen ran")
        self.phase("coverage.sh (layering)")

    def test_wired_to_a_server(self):
        self.add("billing", API_PLUGIN)  # takes the default 8080, so api's recorded port differs from the unwired default
        self.add("api", API_PLUGIN)
        self.add("app", IOS_PLUGIN, "bundle_id=com.example.orders.app")
        keel("wiring", "record", "app", "--to", "api", "--root", str(self.root))
        project = json.loads((self.root / ".keel" / "project.json").read_text())
        self.assertEqual(project["calls"], {"app": "api"})
        port = project["ports"]["api"]["http"]
        # The wire-server skill's step 2: the line comes from the skill's own text (`<port>` filled from project.json).
        skill = (REPO / "plugins/keel-ios/skills/wire-server/SKILL.md").read_text()
        match = re.search(r"^API_BASE_URL = .*<port>$", skill, re.M)
        self.assertIsNotNone(match, "wire-server skill has no API_BASE_URL line")
        wired = match.group(0).replace("<port>", str(port)) + "\n"
        config = self.app / "Config" / "Debug-Local.xcconfig"
        lines = config.read_text().splitlines(keepends=True)
        indexes = [i for i, line in enumerate(lines) if line.startswith("API_BASE_URL")]
        self.assertEqual(len(indexes), 1, lines)
        lines[indexes[0]] = wired
        config.write_text("".join(lines))
        self.assertNotEqual(port, 8080)
        self.assertNotIn("localhost:8080", config.read_text())
        self.assertTrue((self.root / "docs/contracts/fixtures/home-ping-response-ok.json").is_file())
        self.phase("project and wiring")
        # A full gate run (not just DataHome's package tests): it also proves the edited xcconfig builds, and the
        # coverage figure includes the fixture decode test (HomeFixtureTests), which reads the fixture in place.
        self.assert_gate_passes()  # leaves the generated project and build/Test.xcresult in place
        self.phase("coverage.sh")
        settings = run(["xcodebuild", "-project", "Orders.xcodeproj", "-scheme", "Orders", "-configuration",
                        "Debug-Local", "-showBuildSettings"], cwd=self.app, timeout=120)
        self.assertEqual(settings.returncode, 0, settings.stderr[-2000:])
        self.assertRegex(settings.stdout, r"(?m)^\s*API_BASE_URL = http://localhost:%d$" % port)
        # The fixture decode test ran and passed (not merely: the gate passed).
        results = run(["xcrun", "xcresulttool", "get", "test-results", "tests", "--path",
                       str(self.app / "build" / "Test.xcresult")], timeout=120)
        self.assertEqual(results.returncode, 0, results.stderr[-2000:])
        cases = []

        def walk(node):
            if isinstance(node, dict):
                if node.get("nodeType") == "Test Case" and "HomeFixtureTests" in json.dumps(node):
                    cases.append(node)
                for child in node.values():
                    walk(child)
            elif isinstance(node, list):
                for child in node:
                    walk(child)

        walk(json.loads(results.stdout))
        self.assertTrue(cases, "HomeFixtureTests not in the test results")
        self.assertTrue(all(c.get("result") == "Passed" for c in cases), cases)
        self.phase("build settings and test results")


if __name__ == "__main__":
    unittest.main()
