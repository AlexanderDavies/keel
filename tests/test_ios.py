"""The keel-ios component assets: stack facts, rendering, the package shapes, configuration, the gate script, the CI job,
the rules digest and its hook, and `keel upgrade` refreshing the Keel-owned helper."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "keel-core" / "lib"))

import keel_scaffold as sc  # noqa: E402

KEEL = ROOT / "plugins" / "keel-core" / "bin" / "keel"
CORE_ASSETS = ROOT / "plugins" / "keel-core" / "assets"
IOS = ROOT / "plugins" / "keel-ios"
IOS_ASSETS = IOS / "assets" / "component"
SKELETON = IOS_ASSETS / "skeleton"
SPIKE = ROOT / "docs" / "history" / "2026-12-08-slice-2-ios-spike.md"
IOS_ID = "keel-ios@keel"
# Modules the app imports (Apple's, Swift's and its two libraries), and Foundation's `Data` (final review, Slice 2).
RESERVED_APP_NAMES = ["AppAuth", "AuthenticationServices", "Combine", "CoreData", "CoreGraphics", "Darwin", "Data",
                      "Dispatch", "Foundation", "GRDB", "Network", "OSLog", "Observation", "PackageDescription",
                      "Security", "SnapshotTesting", "Swift", "SwiftData", "SwiftUI", "Testing", "UIKit", "XCTest",
                      "os"]
BUNDLE = "com.example.orders.app"
VALUES = {"app_name": "orders", "AppName": "Orders", "base_pkg": "com.example.orders",
          "keel_repo": "AlexanderDavies/keel", "keel_ref": "stable"}
FOUNDATION = ("Utilities", "Diagnostics", "Storage", "Network", "Auth")
PACKAGES = tuple(f"Foundation{n}" for n in FOUNDATION) + ("UI", "DataHome", "FeatureHome")
SKILLS = ("architecture", "concurrency", "screens-and-design-system", "accessibility-and-localization",
          "data-and-sync", "api-and-errors", "auth-and-security", "sdks-and-lifecycle", "observability", "testing",
          "tooling-and-release")


def spike_pins():
    """(xcodegen version, sha256), (swiftlint version, sha256), runner and simulator from the spike's Pins table."""
    text = SPIKE.read_text()
    rows = dict(re.findall(r"^\| ([^|]+?) \| (.+?) \|$", text, re.M))
    xcodegen = re.match(r"([\d.]+) .*SHA-256 `([0-9a-f]{64})`", rows["XcodeGen"]).groups()
    swiftlint = re.match(r"([\d.]+) .*SHA-256 `([0-9a-f]{64})`", rows["SwiftLint"]).groups()
    runner = re.match(r"`([^`]+)`", rows["CI runner"]).group(1)
    simulator = re.findall(r"`(\w+=[^`]+)`", rows["Test simulator"])
    return xcodegen, swiftlint, runner, simulator


class IosRenderTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        sc.new_project(self.root, dict(VALUES), CORE_ASSETS)
        self.written = sc.add_component(self.root, "app", IOS_ID, IOS_ASSETS, dict(VALUES, bundle_id=BUNDLE))
        self.app = self.root / "app"

    def tearDown(self):
        self._tmp.cleanup()

    def project(self):
        return json.loads((self.root / ".keel/project.json").read_text())

    def test_render_no_placeholders_left(self):
        files = [p for p in self.app.rglob("*") if p.is_file()]
        self.assertGreaterEqual(len(files), 40)
        for path in files:
            self.assertNotIn("{{", path.relative_to(self.app).as_posix())
            text = path.read_text(errors="ignore")
            self.assertIsNone(re.search(r"\{\{[A-Za-z_]+\}\}", text), path)
        for rel in ("Orders/OrdersApp.swift", "Orders/AppConfig.swift", "Orders/RootView.swift", "Orders/Info.plist",
                    "Orders/PrivacyInfo.xcprivacy", "Orders/Localizable.xcstrings",
                    "Orders/Assets.xcassets/Contents.json", "Orders/Assets.xcassets/AccentColor.colorset/Contents.json",
                    "OrdersTests/AppConfigTests.swift", "OrdersTests/AppEnvironmentTests.swift",
                    "OrdersTests/DeepLinkHandlerTests.swift", "OrdersAppUITests/HomeUITests.swift",
                    "Orders/AppEnvironment.swift", "Orders/ViewModelFactory.swift", "Orders/LifecycleCoordinator.swift",
                    "Orders/DeepLinkHandler.swift", "project.yml",
                    ".swiftlint.yml", ".gitignore", ".test-simulator", "README.md", "CLAUDE.md", "dev-hint.txt",
                    "scripts/coverage.sh", "scripts/check-layers", "Config/Debug-Local.xcconfig",
                    "Config/Staging.xcconfig", "Config/Release.xcconfig"):
            self.assertTrue((self.app / rel).is_file(), rel)
        for name in PACKAGES:
            self.assertTrue((self.app / f"Packages/Orders{name}/Package.swift").is_file(), name)
        self.assertFalse((self.app / "OrdersAppUITests/LaunchTests.swift").exists())
        self.assertTrue(os.access(self.app / "scripts/coverage.sh", os.X_OK))
        self.assertTrue(os.access(self.app / "scripts/check-layers", os.X_OK))
        self.assertIn(f"PRODUCT_BUNDLE_IDENTIFIER: {BUNDLE}", (self.app / "project.yml").read_text())
        self.assertIn(f'"{BUNDLE}"', (self.app / "Packages/OrdersFoundationDiagnostics/Sources/"
                                       "OrdersFoundationDiagnostics/Log.swift").read_text())

    def test_project_records_and_inserts(self):
        project = self.project()
        self.assertEqual(project["components"]["app"], IOS_ID)
        self.assertEqual(project["ports"]["app"], {})
        app = project["stacks"]["app"]
        self.assertEqual((app["kind"], app["role"], app["bundle_id"]), ("ios", "app", BUNDLE))
        self.assertEqual(app["block_files"], ["scripts/check-layers"])
        self.assertIn("  app\n", (self.root / "dev.sh").read_text())
        self.assertIn("  app:\n", (self.root / ".github/workflows/keel.yml").read_text())
        self.assertIn("| app | iOS app | keel-ios |", (self.root / "docs/specs/product.md").read_text())
        rules = (self.root / ".claude/rules/app/ios.md").read_text()
        self.assertTrue(rules.startswith('---\npaths: ["app/**"]\n---\n'), rules[:60])

    def test_every_package_shape(self):
        packages = sorted((self.app / "Packages").iterdir())
        self.assertEqual([p.name for p in packages], sorted(f"Orders{n}" for n in PACKAGES))
        for package in packages:
            text = (package / "Package.swift").read_text()
            with self.subTest(package=package.name):
                self.assertTrue(text.startswith("// swift-tools-version: 6.0\n"))
                self.assertIn(f'name: "{package.name}"', text)
                self.assertIn(".iOS(.v17)", text)
                self.assertIn('defaultLocalization: "en"', text)
                self.assertEqual(text.count(".library("), 1)
                self.assertEqual(text.count(".target("), 1)
                self.assertEqual(text.count(".testTarget("), 1)
                self.assertIn(f'.testTarget(\n            name: "{package.name}Tests"', text)
                for url in re.findall(r"\.package\(url: [^)]*\)", text):
                    self.assertRegex(url, r'exact: "\d+\.\d+\.\d+"')
                self.assertTrue(list((package / "Sources" / package.name).glob("*.swift")))
                self.assertTrue(list((package / "Tests" / f"{package.name}Tests").glob("*Tests.swift")))
        storage = (self.app / "Packages/OrdersFoundationStorage/Package.swift").read_text()
        self.assertIn('.package(url: "https://github.com/groue/GRDB.swift", exact: "7.12.1")', storage)
        ui = (self.app / "Packages/OrdersUI/Package.swift").read_text()
        self.assertIn('.package(url: "https://github.com/pointfreeco/swift-snapshot-testing", exact: "1.19.7")', ui)
        self.assertIn('exclude: ["__Snapshots__"]', ui)
        feature = (self.app / "Packages/OrdersFeatureHome/Package.swift").read_text()
        self.assertNotIn("Foundation", feature.replace("// Feature", ""))
        self.assertNotIn(".package(url:", feature)

    def test_ui_snapshots_committed(self):
        """Every <App>UI component is recorded in light, dark and an accessibility size (pinned simulator)."""
        shots = self.app / "Packages/OrdersUI/Tests/OrdersUITests/__Snapshots__"
        names = sorted(p.name for p in shots.rglob("*.png"))
        for component in ("offlineBanner", "emptyState", "errorState", "errorStateWithoutRetry"):
            for variant in ("light", "dark", "accessibility"):
                self.assertIn(f"{component}.{variant}.png", names)
        for path in shots.rglob("*.png"):
            self.assertEqual(path.read_bytes()[:8], b"\x89PNG\r\n\x1a\n", path)
        tests = (self.app / "Packages/OrdersUI/Tests/OrdersUITests/ComponentSnapshotTests.swift").read_text()
        self.assertIn("perceptualPrecision: 0.98", tests)

    def test_home_fixture_read_in_place(self):
        test = (self.app / "Packages/OrdersDataHome/Tests/OrdersDataHomeTests/HomeFixtureTests.swift").read_text()
        self.assertIn("#filePath", test)
        self.assertIn('"docs/contracts/fixtures/home-ping-response-ok.json"', test)
        self.assertIn('".keel"', test)

    def test_url_scheme_is_the_bundle_id(self):
        info = (self.app / "Orders/Info.plist").read_text()
        self.assertIn("<key>CFBundleURLTypes</key>", info)
        self.assertIn("<string>$(PRODUCT_BUNDLE_IDENTIFIER)</string>\n\t\t\t</array>", info)
        handler = (self.app / "Orders/DeepLinkHandler.swift").read_text()
        self.assertIn("oauth2redirect", handler)

    def test_project_files_contract(self):
        ping = self.root / "docs/contracts/ping.md"
        fixture = self.root / "docs/contracts/fixtures/home-ping-response-ok.json"
        self.assertIn(ping, self.written)
        self.assertIn(fixture, self.written)
        envelope = json.loads(fixture.read_text())
        self.assertEqual(envelope["data"], {"status": "ok"})
        self.assertIsNone(envelope["errors"])
        self.assertRegex(envelope["traceId"], r"^[0-9a-f]{32}$")
        text = ping.read_text()
        self.assertIn("`GET /v1/ping`", text)
        self.assertIn("auth: none", text)
        self.assertIn("fixtures/home-ping-response-ok.json", text)
        self.assertNotIn("{{", text)
        self.assertNotRegex(text, r"<(Contract name|capability|feature|server)>")
        # A project with its own ping contract keeps it.
        with tempfile.TemporaryDirectory() as other:
            root = Path(other)
            sc.new_project(root, dict(VALUES), CORE_ASSETS)
            mine = root / "docs/contracts/ping.md"
            mine.parent.mkdir(parents=True, exist_ok=True)
            mine.write_text("# my ping\n")
            written = sc.add_component(root, "app", IOS_ID, IOS_ASSETS, dict(VALUES, bundle_id=BUNDLE))
            self.assertEqual(mine.read_text(), "# my ping\n")
            self.assertNotIn(mine, written)
            self.assertTrue((root / "docs/contracts/fixtures/home-ping-response-ok.json").is_file())
        # A project whose own contract (any name) specifies `GET /v1/ping` gets no second one (A4).
        with tempfile.TemporaryDirectory() as other:
            root = Path(other)
            sc.new_project(root, dict(VALUES), CORE_ASSETS)
            theirs = root / "docs/contracts/slice0-ping.md"
            theirs.parent.mkdir(parents=True, exist_ok=True)
            theirs.write_text("# Ping\n\n`GET /v1/ping` · auth: none\n")
            report = []
            sc.add_component(root, "app", IOS_ID, IOS_ASSETS, dict(VALUES, bundle_id=BUNDLE), report=report)
            self.assertFalse((root / "docs/contracts/ping.md").exists())
            self.assertIn("KEPT docs/contracts/slice0-ping.md: it specifies `GET /v1/ping`, so "
                          "docs/contracts/ping.md was not written", report)

    def test_app_name_that_shadows_an_apple_module_is_refused(self):
        """A project whose AppName is a module the app imports (or Data) would build an app that does not compile."""
        for name, app_name in (("foundation", "Foundation"), ("swift-ui", "SwiftUI"), ("testing", "Testing"),
                               ("data", "Data"), ("grdb", "Grdb")):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as other:
                root = Path(other)
                values = dict(VALUES, app_name=name, AppName=app_name, base_pkg="com.example.x")
                sc.new_project(root, values, CORE_ASSETS)
                before = sorted(p.relative_to(root) for p in root.rglob("*"))
                with self.assertRaises(sc.ScaffoldError) as caught:
                    sc.add_component(root, "app", IOS_ID, IOS_ASSETS, dict(values, bundle_id=BUNDLE))
                self.assertIn(f"`{app_name}`", str(caught.exception))
                self.assertIn("shadow", str(caught.exception))
                self.assertEqual(sorted(p.relative_to(root) for p in root.rglob("*")), before)

    def test_xcconfig_urls(self):
        configs = {name: (self.app / "Config" / f"{name}.xcconfig").read_text()
                   for name in ("Debug-Local", "Staging", "Release")}
        for name, text in configs.items():
            with self.subTest(config=name):
                self.assertNotIn("://", text)
                for key in ("API_BASE_URL", "OIDC_ISSUER", "OIDC_CLIENT_ID"):
                    self.assertRegex(text, rf"(?m)^{key} =")
                settings = "\n".join(l for l in text.splitlines() if not l.startswith("//"))
                self.assertNotRegex(settings.lower(), r"secret|password")
        self.assertRegex(configs["Debug-Local"], r"(?m)^API_BASE_URL = http:/\$\(\)/localhost:8080$")
        for name in ("Staging", "Release"):
            with self.subTest(unset=name):
                # A placeholder host would receive signed-in requests from a build nobody configured.
                self.assertRegex(configs[name], r"(?m)^API_BASE_URL =$")
                self.assertNotIn("example", configs[name].lower())
        define = "INFOPLIST_PREPROCESSOR_DEFINITIONS = KEEL_ATS_LOCALHOST=1"
        self.assertIn(define, configs["Debug-Local"])
        self.assertNotIn("KEEL_ATS_LOCALHOST", configs["Staging"] + configs["Release"])
        info = (self.app / "Orders/Info.plist").read_text()
        ats = re.search(r"#ifdef KEEL_ATS_LOCALHOST\n(.*?)#endif\n", info, re.S)
        self.assertIsNotNone(ats, "the ATS exception is guarded by the Debug-Local define")
        self.assertIn("<key>localhost</key>", ats.group(1))
        self.assertEqual(info.count("NSAppTransportSecurity"), 1)
        self.assertNotIn("://", info.replace("http://www.apple.com/DTDs/PropertyList-1.0.dtd", ""))
        for key in ("API_BASE_URL", "OIDC_ISSUER", "OIDC_CLIENT_ID"):
            self.assertIn(f"<key>{key}</key>\n\t<string>$({key})</string>", info)
        project = (self.app / "project.yml").read_text()
        self.assertIn("INFOPLIST_PREPROCESS: YES", project)
        for name in configs:
            self.assertIn(f"{name}: Config/{name}.xcconfig", project)

    def test_project_yml(self):
        text = (self.app / "project.yml").read_text()
        self.assertTrue(text.startswith("name: Orders\n"))
        for needle in ('SWIFT_VERSION: "6.0"', "SWIFT_STRICT_CONCURRENCY: complete", 'IPHONEOS_DEPLOYMENT_TARGET: "17.0"',
                       "ENABLE_USER_SCRIPT_SANDBOXING: NO", "gatherCoverageData: true", "  OrdersTests:\n",
                       "  OrdersAppUITests:\n", "swiftlint --strict", "GENERATE_INFOPLIST_FILE: NO"):
            self.assertIn(needle, text)
        self.assertNotIn("  OrdersUITests:", text)          # the app's UI tests are OrdersAppUITests (R5)
        self.assertNotIn("- OrdersUITests\n", text)
        self.assertNotIn("DEFAULT_ACTOR_ISOLATION", text)
        for name in PACKAGES:
            package = f"Orders{name}"
            self.assertIn(f"  {package}:\n    path: Packages/{package}\n", text)
            self.assertIn(f"- package: {package}/{package}Tests\n", text)

    def test_swiftlint_rules(self):
        text = (self.app / ".swiftlint.yml").read_text()
        for needle in ("force_unwrapping", "mandatory_comma: true", "Packages/*/.build", "build", "DerivedData",
                       "*.xcodeproj", r"\bprint\(", r"\.shared\b", "ObservableObject", r"String\(decoding:"):
            self.assertIn(needle, text)
        for suffix in ("View", "ViewModel", "Route", "Router", "Repository", "Client", "Transport", "Sync", "Store",
                       "Mapper", "DisplayModel"):
            self.assertRegex(text, rf"(?m)^  suffix_{suffix.lower()}:\n", suffix)
            self.assertIn(rf"\w+{suffix}\b", text)
            self.assertIn(f"{suffix}(Tests)?\\.swift$", text)

    def test_test_simulator_matches_spike(self):
        _, _, _, simulator = spike_pins()
        self.assertEqual((self.app / ".test-simulator").read_text().splitlines(), simulator)
        self.assertEqual(simulator, ["device=iPhone 17", "runtime=iOS 26.5"])

    def test_coverage_script(self):
        script = (self.app / "scripts/coverage.sh").read_text()
        self.assertEqual(subprocess.run(["/bin/bash", "-n", str(self.app / "scripts/coverage.sh")]).returncode, 0)
        script = script[script.index("set -euo pipefail"):]  # the steps, not the header that lists them
        order = ["swiftlint --strict", "scripts/check-layers", "xcodegen generate", "pod install", "simctl create",
                 "bootstatus", "xcodebuild test", "xccov view --report --json"]
        positions = [script.find(step) for step in order]
        self.assertNotIn(-1, positions, dict(zip(order, positions)))
        self.assertEqual(positions, sorted(positions))
        for needle in ("-test-timeouts-enabled YES", "-enableCodeCoverage YES", ".test-simulator", 'APP="Orders"',
                       "THRESHOLD=90", "coverage %.1f%% (gate %d%%)", "KEEL_IOS_SIGNIN_TESTS",
                       '-skip-testing:"$APP"AppUITests/SignInTests', "-downloadPlatform iOS"):
            self.assertIn(needle, script)
        for pattern in ("*View.swift", "URLSession*Client.swift", "URLSessionHTTPTransport.swift", "AppAuth*.swift",
                        "Keychain*.swift"):
            self.assertIn(f'"{pattern}"', script)
        self.assertNotIn("Spike", script)

    def test_check_layers_on_skeleton(self):
        result = subprocess.run([sys.executable, str(self.app / "scripts/check-layers")], capture_output=True,
                                text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), "layers ok: 8 packages")

    def test_upgrade_refreshes_check_layers(self):
        path = self.app / "scripts/check-layers"
        original = path.read_text()
        path.write_text(original.replace("Python standard library only.", "edited by hand."))
        code = subprocess.run([sys.executable, str(KEEL), "upgrade", "--root", str(self.root),
                               "--component", "app", str(IOS_ASSETS)], capture_output=True, text=True)
        self.assertEqual(code.returncode, 0, code.stdout + code.stderr)
        self.assertIn("updated app/scripts/check-layers: keel-ios-check-layers", code.stdout)
        self.assertEqual(path.read_text(), original)

    def test_dev_sh_up_prints_how_to_run_the_app(self):
        bin_dir = self.root / "fake-bin"
        bin_dir.mkdir()
        (bin_dir / "docker").write_text("#!/bin/sh\nexit 0\n")
        (bin_dir / "docker").chmod(0o755)
        env = dict(os.environ, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        for shell in ("/bin/bash", "bash"):
            result = subprocess.run([shell, str(self.root / "dev.sh"), "up"], capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("cd app && xcodegen generate && open Orders.xcodeproj", result.stdout)
            self.assertIn("Debug-Local", result.stdout)
            down = subprocess.run([shell, str(self.root / "dev.sh"), "down"], capture_output=True, text=True, env=env)
            self.assertNotIn("xcodegen", down.stdout)

    def test_ui_tests_target_is_app_ui_tests(self):
        self.assertFalse((self.app / "OrdersUITests").exists())
        test = (self.app / "OrdersAppUITests/HomeUITests.swift").read_text()
        self.assertIn("XCUIApplication()", test)
        self.assertIn("performAccessibilityAudit()", test)


class IosEvalFixtureTests(unittest.TestCase):
    def test_app_fixture_deltas_carry_a_purpose(self):  # found at release 0.3.1
        # The app fixture has no capability specs, so each delta creates the capability and keel-specs check needs its
        # ## Purpose; without one a run that checks the specs stops to ask instead of building the task.
        text = (ROOT / "plugins/keel-ios/evals/_fixtures/app-project.sh").read_text(encoding="utf-8")
        deltas = re.findall(r"^  delta='(.*?)'$", text, re.MULTILINE | re.DOTALL)
        self.assertTrue(deltas)
        self.assertNotIn("docs/specs/capabilities", text)
        for delta in deltas:
            self.assertTrue(delta.startswith("## Purpose\n"), delta[:60])


class IosAssetTests(unittest.TestCase):
    def test_stack_json(self):
        self.assertEqual(json.loads((IOS_ASSETS / "stack.json").read_text()),
                         {"component": "app", "kind": "ios", "role": "app", "source_dir": "app", "ports": {},
                          "wires": {"keycloak": "keel-ios:wire-keycloak"},
                          "calls": {"spring-boot": "keel-ios:wire-server"},
                          "block_files": ["scripts/check-layers"], "bundle_id": "{{bundle_id}}",
                          "project_files": {
                              "docs/contracts/ping.md": "project/docs/contracts/ping.md",
                              "docs/contracts/fixtures/home-ping-response-ok.json":
                                  "project/docs/contracts/fixtures/home-ping-response-ok.json"},
                          "project_file_endpoints": {"docs/contracts/ping.md": "GET /v1/ping"},
                          "reserved_values": {"AppName": RESERVED_APP_NAMES},
                          "adopt_hints": [{"file": "*.xcodeproj"},
                                          {"file": "project.yml", "pattern": r"^\s*platform:\s*iOS"},
                                          {"file": "Podfile", "pattern": r"platform\s*:ios"}]})

    def test_plugin_manifest(self):
        manifest = json.loads((IOS / ".claude-plugin/plugin.json").read_text())
        self.assertEqual(manifest["name"], "keel-ios")
        self.assertEqual(manifest["dependencies"], ["keel-core"])
        self.assertEqual(manifest["license"], "MIT")
        self.assertNotIn("version", manifest)

    def test_ci_job_reads_pins(self):
        (xcodegen, xcodegen_sha), (swiftlint, swiftlint_sha), runner, _ = spike_pins()
        job = (IOS_ASSETS / "ci-job.yml").read_text()
        self.assertTrue(job.startswith("  {{component}}:\n"))
        self.assertIn(f"    runs-on: {runner}\n", job)
        self.assertEqual(runner, "macos-26")
        self.assertIn(f"https://github.com/yonaskolb/XcodeGen/releases/download/{xcodegen}/xcodegen.zip", job)
        self.assertIn(f'echo "{xcodegen_sha}  /tmp/xcodegen.zip" | shasum -a 256 -c', job)
        self.assertIn(f"https://github.com/realm/SwiftLint/releases/download/{swiftlint}/portable_swiftlint.zip", job)
        self.assertIn(f'echo "{swiftlint_sha}  /tmp/swiftlint.zip" | shasum -a 256 -c', job)
        self.assertIn("run: ./scripts/coverage.sh", job)
        self.assertIn("working-directory: {{component}}", job)
        self.assertNotIn("brew install", job)

    def test_readme_lists_pins(self):
        (xcodegen, _), (swiftlint, _), runner, _ = spike_pins()
        readme = (IOS / "README.md").read_text()
        for needle in (xcodegen, swiftlint, runner, "GRDB", "7.12.1", "AppAuth", "3.1.0", "swift-snapshot-testing",
                       "1.19.7", "iPhone 17", "iOS 26.5"):
            self.assertIn(needle, readme)

    def test_dev_entry_and_product_row(self):
        self.assertEqual((IOS_ASSETS / "dev-entry.sh").read_text(), "  {{component}}\n")
        self.assertEqual((IOS_ASSETS / "product-row.md").read_text(), "| {{component}} | iOS app | keel-ios |\n")

    def test_rules_digest(self):
        text = (IOS_ASSETS / "rules/ios.md").read_text()
        self.assertTrue(text.startswith('---\npaths: ["{{component}}/**"]\n---\n'))
        self.assertEqual(list(sc.blocks(text)), ["ios-rules"])
        for skill in SKILLS:
            self.assertIn(f"`keel-ios:{skill}`", text)
        for needle in ("App → Feature → Data → Foundation", "@MainActor", "ObservableObject", "X-App-Version",
                       "{data, errors, traceId}", "String Catalog", "performAccessibilityAudit", "os.Logger",
                       "print()", "./scripts/coverage.sh", "spec:<capability>/<scenario-slug>", "Constructor injection"):
            self.assertIn(needle, text)

    def test_component_claude_md(self):
        text = (IOS_ASSETS / "CLAUDE.md").read_text()
        self.assertEqual(list(sc.blocks(text)), ["ios"])
        for skill in SKILLS:
            self.assertIn(f"`keel-ios:{skill}`", text)
        for needle in ("./scripts/coverage.sh", "xcodegen generate", "swiftlint --strict", "scripts/check-layers",
                       ".test-simulator", "{{AppName}}AppUITests", "keel-specs"):
            self.assertIn(needle, text)
        self.assertNotIn("specs.py", text)
        self.assertNotIn("ARCHITECTURE_GUIDE", text)


class WireServerSkillTest(unittest.TestCase):
    SKILL = IOS / "skills" / "wire-server" / "SKILL.md"
    FIXTURE = ROOT / "tests" / "fixtures" / "wire-server"

    def test_wire_server_matches_fixture(self):
        text = self.SKILL.read_text()
        self.assertLessEqual(len(text.splitlines()), 150)
        self.assertRegex(text, r"(?m)^description: Use when")
        self.assertNotIn("paths:", text)
        self.assertNotIn("disable-model-invocation", text)
        project = json.loads((self.FIXTURE / ".keel" / "project.json").read_text())
        self.assertEqual(project["calls"], {"app": "api"})
        port = project["ports"]["api"]["http"]
        self.assertEqual(port, 8081)
        xcconfig = (self.FIXTURE / "app" / "Config" / "Debug-Local.xcconfig").read_text()
        self.assertIn(f"API_BASE_URL = http:/$()/localhost:{port}", xcconfig.splitlines())
        self.assertNotIn("localhost:8080", xcconfig)
        for line in re.findall(r"(?m)^\s*(API_BASE_URL = .*)$", text):
            if "<port>" in line:
                line = line.replace("<port>", str(port))
            self.assertIn(line, xcconfig.splitlines())
        for needle in ("calls.<app>", "ports.<server>.http", "../docs/contracts/", "coverage.sh", "Project notes"):
            self.assertIn(needle, text)
        note = (self.FIXTURE / "app" / "CLAUDE.md").read_text().split("## Project notes", 1)[1]
        self.assertIn("../api", note)
        self.assertIn("../docs/contracts/", note)
        self.assertNotIn("keel:", note)

    def test_readme_names_the_skill_with_prefix(self):
        self.assertIn("`keel-ios:wire-server`", (IOS / "README.md").read_text())


def merge_server_realm_additions(realm, add):
    """`keel-spring-boot:wire-keycloak` step 3: the server's client, scope, role and default-role composite."""
    realm["clients"] = realm.get("clients", []) + add["clients"]
    realm["clientScopes"] = realm["clientScopes"] + add["clientScopes"]
    realm["roles"].setdefault("client", {}).update(add["roles"]["client"])
    for extra in add["roles"]["realm"]:
        role = next(r for r in realm["roles"]["realm"] if r["name"] == extra["name"])
        role["composites"].setdefault("client", {}).update(extra["composites"]["client"])
    realm.setdefault("clientScopeMappings", {}).update(add["clientScopeMappings"])


class WireKeycloakSkillTest(unittest.TestCase):
    """`keel-ios:wire-keycloak`: the app's public client in the realm and AppAuth sign-in, against its fixture."""
    SKILL = IOS / "skills" / "wire-keycloak" / "SKILL.md"
    FIXTURE = ROOT / "tests" / "fixtures" / "wire-keycloak-ios"
    SERVER_FIXTURE = ROOT / "tests" / "fixtures" / "wire-keycloak"
    IAM_ASSETS = ROOT / "plugins" / "keel-keycloak" / "assets" / "component"
    AUTH = "Packages/OrdersFoundationAuth"

    def project(self):
        return json.loads((self.FIXTURE / ".keel" / "project.json").read_text())

    def facts(self):
        """(client id, redirect, server scope, issuer line) from the fixture's recorded facts, as the skill derives them."""
        project = self.project()
        server = project["calls"]["app"]
        self.assertIn(server, project["shared"]["iam"])
        self.assertIn("app", project["shared"]["iam"])
        return ("app-ios", project["stacks"]["app"]["bundle_id"] + ":/oauth2redirect", server + "-api",
                "OIDC_ISSUER = http:/$()/localhost:%d/realms/%s" % (project["ports"]["iam"]["keycloak"],
                                                                     project["app_name"]))

    def test_ios_realm_client_passes_check(self):
        client_id, redirect, scope, _ = self.facts()
        self.assertEqual((redirect, scope), ("com.example.orders.app:/oauth2redirect", "api-api"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sc.new_project(root, dict(VALUES), CORE_ASSETS)
            sc.add_component(root, "iam", "keel-keycloak@keel", self.IAM_ASSETS, dict(VALUES))
            realm_path = root / "iam" / "realm" / "orders-realm.json"
            realm = json.loads(realm_path.read_text())
            merge_server_realm_additions(realm, json.loads(
                (self.SERVER_FIXTURE / "iam" / "realm-additions.json").read_text()))
            add = json.loads((self.FIXTURE / "iam" / "realm-additions.json").read_text())
            self.assertEqual(list(add), ["clients"])
            realm["clients"] += add["clients"]
            realm_path.write_text(json.dumps(realm, indent=2) + "\n")
            check = subprocess.run([sys.executable, "lib/realm-check.py", "realm", "orders"], cwd=root / "iam",
                                   capture_output=True, text=True)
            self.assertEqual((check.returncode, check.stdout.strip()), (0, "realm ok: 2 clients"),
                             check.stdout + check.stderr)
            scopes = {s["name"] for s in realm["clientScopes"]}
        [client] = add["clients"]
        self.assertEqual(client["clientId"], client_id)
        self.assertEqual(client["redirectUris"], [redirect])
        self.assertEqual(client["attributes"]["post.logout.redirect.uris"], redirect)
        self.assertEqual(client["attributes"]["pkce.code.challenge.method"], "S256")
        self.assertEqual(client["webOrigins"], [])
        self.assertIs(client["publicClient"], True)
        self.assertIs(client["standardFlowEnabled"], True)
        for flow in ("implicitFlowEnabled", "directAccessGrantsEnabled", "serviceAccountsEnabled", "fullScopeAllowed"):
            self.assertIs(client[flow], False, flow)
        self.assertNotIn("secret", client)
        self.assertIn(scope, client["defaultClientScopes"])
        self.assertLessEqual(set(client["defaultClientScopes"] + client["optionalClientScopes"]), scopes)

    def test_session_length_is_asked_and_offline_access_passes_the_check(self):
        """A7: the realm's 30-minute idle limit is short for a phone; the skill asks, and the offline option is sound."""
        text = self.SKILL.read_text()
        self.assertIn("references/session-length.md", text)
        ref = (self.SKILL.parent / "references" / "session-length.md").read_text()
        for needle in ("AskUserQuestion", "**Sign in again after 30 minutes idle**", "**Stay signed in**",
                       '"optionalClientScopes": ["offline_access"]', 'scopes: [OIDScopeOpenID, "offline_access"]',
                       "`ssoSessionIdleTimeout`", "30 days", "headless", "## Project notes"):
            self.assertIn(needle, ref)
        scope, mapping = [json.loads(b) for b in re.findall(r"```json\n(.*?)```", ref, re.S)]
        self.assertEqual(scope["name"], "offline_access")
        self.assertEqual(mapping, {"clientScope": "offline_access", "roles": ["offline_access"]})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sc.new_project(root, dict(VALUES), CORE_ASSETS)
            sc.add_component(root, "iam", "keel-keycloak@keel", self.IAM_ASSETS, dict(VALUES))
            realm_path = root / "iam" / "realm" / "orders-realm.json"
            realm = json.loads(realm_path.read_text())
            merge_server_realm_additions(realm, json.loads(
                (self.SERVER_FIXTURE / "iam" / "realm-additions.json").read_text()))
            [client] = json.loads((self.FIXTURE / "iam" / "realm-additions.json").read_text())["clients"]
            client["optionalClientScopes"] = ["offline_access"]
            realm["clients"].append(client)
            realm["clientScopes"].append(scope)
            realm.setdefault("scopeMappings", []).append(mapping)
            self.assertIn("offline_access", {r["name"] for r in realm["roles"]["realm"]})
            realm_path.write_text(json.dumps(realm, indent=2) + "\n")
            check = subprocess.run([sys.executable, "lib/realm-check.py", "realm", "orders"], cwd=root / "iam",
                                   capture_output=True, text=True)
            self.assertEqual((check.returncode, check.stdout.strip()), (0, "realm ok: 2 clients"),
                             check.stdout + check.stderr)

    def test_wire_keycloak_ios_matches_fixture(self):
        text = self.SKILL.read_text()
        self.assertLessEqual(len(text.splitlines()), 150)
        self.assertRegex(text, r"(?m)^description: Use when")
        self.assertNotIn("paths:", text)
        client_id, redirect, _, issuer = self.facts()
        xcconfig = (self.FIXTURE / "app" / "Config" / "Debug-Local.xcconfig").read_text().splitlines()
        self.assertIn(issuer, xcconfig)
        self.assertIn("OIDC_CLIENT_ID = " + client_id, xcconfig)
        self.assertIn("API_BASE_URL = http:/$()/localhost:8081", xcconfig)  # wire-server's line, kept
        self.assertIn("OIDC_ISSUER = http:/$()/localhost:<keycloak port>/realms/<app_name>", text)
        self.assertIn("OIDC_CLIENT_ID = <app>-ios", text)
        for needle in ("calls.<app>", "shared.<iam>", "stacks.<app>.bundle_id", "ports.<iam>.keycloak", "app_name",
                       "<bundle_id>:/oauth2redirect", "<server>-api", "realm-check.py", "KEEL_IOS_SIGNIN_TESTS=1",
                       "coverage.sh", "Project notes", "tests/fixtures/wire-keycloak-ios/", "dev-user",
                       '"fullScopeAllowed": false', "S256", "wipeUserData", "prefersEphemeralSession"):
            self.assertIn(needle, text, needle)
        self.assertIn("is not a client of", text)  # the stop when the app's server is not in shared.<iam>

        package = (self.FIXTURE / "app" / self.AUTH / "Package.swift").read_text()
        self.assertIn('.package(url: "https://github.com/openid/AppAuth-iOS", exact: "3.1.0")', package)
        self.assertIn('.product(name: "AppAuth", package: "AppAuth-iOS")', package)
        sources = self.FIXTURE / "app" / self.AUTH / "Sources" / "OrdersFoundationAuth"
        for name in ("AppAuthService.swift", "SessionAuthService.swift", "KeychainTokenStore.swift",
                     "AuthorizedTransport.swift"):
            self.assertTrue((sources / name).is_file(), name)
        appauth = (sources / "AppAuthService.swift").read_text()
        self.assertIn("prefersEphemeralSession: true", appauth)
        self.assertIn('tokenEndpoint: endpoint("token"), issuer: issuer)', appauth)  # AppAuth checks the ID token `iss`
        for name in ("SignInView.swift", "SignInViewModel.swift", "AppEnvironment.swift", "RootView.swift"):
            self.assertTrue((self.FIXTURE / "app" / "Orders" / name).is_file(), name)
        sign_in_test = (self.FIXTURE / "app" / "OrdersAppUITests" / "SignInTests.swift").read_text()
        for needle in ('"dev-user"', '"dev-local-only"', "final class SignInTests"):
            self.assertIn(needle, sign_in_test)
        users = json.loads((self.IAM_ASSETS / "skeleton" / "realm" / "{{app_name}}-users-0.json").read_text())
        self.assertIn(("dev-user", "dev-local-only"),
                      [(u["username"], c["value"]) for u in users["users"] for c in u.get("credentials", [])])
        for path in (self.FIXTURE / "app").rglob("*"):
            if path.is_file():
                body = path.read_text()
                self.assertNotIn("{{", body, path)
                # No password grant (ROPC) and no secret anywhere in the app.
                for banned in ("OIDGrantTypePassword", "grant_type=password", "client_secret"):
                    self.assertNotIn(banned, body, path)
                self.assertNotRegex(body, r"clientSecret:(?!\s*nil\b)", path)
        note = (self.FIXTURE / "app" / "CLAUDE.md").read_text().split("## Project notes", 1)[1]
        for needle in ("../iam", "app-ios", "sub", "KEEL_IOS_SIGNIN_TESTS=1"):
            self.assertIn(needle, note)
        self.assertNotIn("keel:", note)

    def test_public_calls_go_out_without_a_token(self):
        """A1: a call that needs no sign-in (Home's ping) goes out on the plain transport, so an identity-server outage
        cannot hide it; the skill teaches the rule for every later Data client."""
        app = self.FIXTURE / "app"
        root = (app / "Orders" / "AppEnvironment.swift").read_text()
        self.assertIn("makeTransport: (AppConfig) -> any HTTPTransport = { URLSessionHTTPTransport(appVersion: "
                      "$0.appVersion) }", root)
        self.assertIn("URLSessionHomeClient(baseURL: config.apiBaseURL, transport: transport, clock: SystemClock())",
                      root)
        self.assertNotRegex(root, r"URLSessionHomeClient\([^)]*AuthorizedTransport")
        self.assertNotRegex(root, r"let transport = AuthorizedTransport")
        tests = (app / "OrdersTests" / "AppEnvironmentTests.swift").read_text()
        for name in ("func signedIn_ping_goesOutWithoutAToken(", "func expiredSession_ping_answersWithoutAToken("):
            self.assertIn(name, tests)
        self.assertNotIn('v1/ping")', (app / self.AUTH / "Tests" / "OrdersFoundationAuthTests" /
                                     "AuthorizedTransportTests.swift").read_text())
        text = self.SKILL.read_text()
        for needle in ("plain transport", "never takes `AuthorizedTransport`", "plainTransport", "authorizedTransport"):
            self.assertIn(needle, text, needle)
        self.assertNotIn("every `*Client` gets `AuthorizedTransport", text)
        examples = (self.SKILL.parent / "references" / "examples.md").read_text()
        self.assertIn("## A later Data client with calls that need sign-in", examples)
        self.assertIn("over: authorizedTransport", examples)
        for sample_only in ("/v1/me", "MeResponse", "username()"):  # the later-client example is generic
            self.assertNotIn(sample_only, examples, sample_only)
        note = (app / "CLAUDE.md").read_text().split("## Project notes", 1)[1]
        self.assertIn("plain transport", note)
        for path in (IOS / "skills" / "auth-and-security" / "SKILL.md", IOS / "skills" / "api-and-errors" / "SKILL.md",
                     IOS / "agents" / "reviewer.md"):
            self.assertIn("needs no sign-in", path.read_text(), path)

    def test_sign_in_checks_the_identity_server_first(self):
        """A2: with the identity server down, sign-in fails with the app's error (not a cancel) without opening the
        hosted page, and can be retried."""
        sources = self.FIXTURE / "app" / self.AUTH / "Sources" / "OrdersFoundationAuth"
        checked = (sources / "CheckedIdentityProvider.swift").read_text()
        for needle in ("public struct CheckedIdentityProvider: IdentityProvider",
                       'issuer.appending(path: ".well-known/openid-configuration")', "timeoutInterval: 5",
                       "cachePolicy: .reloadIgnoringLocalCacheData", "throw URLError(.badServerResponse)"):
            self.assertIn(needle, checked)
        appauth = (sources / "AppAuthService.swift").read_text()
        self.assertIn("transport: any HTTPTransport,", appauth)
        self.assertIn("let provider = CheckedIdentityProvider(", appauth)
        self.assertIn("public var authorizeCount: Int", (sources / "FakeIdentityProvider.swift").read_text())
        tests = self.FIXTURE / "app" / self.AUTH / "Tests" / "OrdersFoundationAuthTests"
        checked_tests = (tests / "CheckedIdentityProviderTests.swift").read_text()
        for name in ("noAnswer_authorize_failsWithoutOpeningThePage", "notA2xx_authorize_failsWithoutOpeningThePage",
                     "checkCancelled_authorize_isACancel", "refreshAndRevoke_makeNoCheck"):
            self.assertIn(name, checked_tests)
        app_tests = self.FIXTURE / "app" / "OrdersTests"
        self.assertIn("func identityServerDown_signIn_asksTheIssuerAndFails(",
                      (app_tests / "AppEnvironmentTests.swift").read_text())
        self.assertIn("func identityServerDown_signIn_showsTheErrorWithoutThePageAndCanRetry(",
                      (app_tests / "SignInViewModelTests.swift").read_text())
        text = self.SKILL.read_text()
        for needle in ("CheckedIdentityProvider", ".well-known/openid-configuration", "5 s", "AuthError.cancelled"):
            self.assertIn(needle, text, needle)

    def test_reinstall_signs_out_and_a_signed_out_link_waits(self):
        """A reinstall's first launch forgets the Keychain session; a deep link opened while signed out opens after
        sign-in (Slice 2 final-review follow-ups)."""
        app = self.FIXTURE / "app"
        store = (app / self.AUTH / "Sources" / "OrdersFoundationAuth" / "KeychainTokenStore.swift").read_text()
        for needle in ('public static let installedMarker = "auth.installed"',
                       "public func forgetPreviousInstall(defaults: UserDefaults) throws"):
            self.assertIn(needle, store)
        environment = (app / "Orders" / "AppEnvironment.swift").read_text()
        self.assertIn("forgetPreviousInstall(defaults: defaults)", environment)
        self.assertLess(environment.index("forgetPreviousInstall"), environment.index("let auth = AppAuthService("))
        root = (app / "Orders" / "RootView.swift").read_text()
        self.assertIn("pendingLink.hold(route)", root)
        self.assertIn("if let route = pendingLink.take()", root)
        self.assertEqual(root.count(".onOpenURL"), 1)
        tests = (app / "OrdersTests" / "AppEnvironmentTests.swift").read_text()
        self.assertIn("func freshInstall_start_isSignedOut(", tests)
        self.assertTrue((app / "OrdersTests" / "PendingDeepLinkTests.swift").is_file())
        text = " ".join(self.SKILL.read_text().split())
        for needle in ("forgetPreviousInstall(defaults:)", "`auth.installed`", "PendingDeepLink",
                       "a reinstall's first launch forgets it"):
            self.assertIn(needle, text)

    def test_examples_carry_the_fixture(self):
        examples = (self.SKILL.parent / "references" / "examples.md").read_text()
        files = [self.FIXTURE / "iam" / "realm-additions.json"] + [p for p in (self.FIXTURE / "app").rglob("*")
                                                                   if p.is_file()]
        self.assertGreater(len(files), 20)
        for path in files:
            rel = path.relative_to(self.FIXTURE).as_posix()
            self.assertIn("## `%s`" % rel, examples)
            self.assertIn(path.read_text().rstrip("\n"), examples, rel)

    def test_check_layers_auth(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sc.new_project(root, dict(VALUES), CORE_ASSETS)
            sc.add_component(root, "app", IOS_ID, IOS_ASSETS, dict(VALUES, bundle_id=BUNDLE))
            app = root / "app"
            fixture = self.FIXTURE / "app"
            for src in fixture.rglob("*"):
                if src.is_file():
                    dest = app / src.relative_to(fixture)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_text(src.read_text())
            result = subprocess.run([sys.executable, str(app / "scripts/check-layers")], capture_output=True, text=True)
            self.assertEqual((result.returncode, result.stdout.strip()), (0, "layers ok: 8 packages"),
                             result.stdout + result.stderr)
            importers, pinners = [], []
            for path in app.rglob("*.swift"):
                rel = path.relative_to(app).as_posix()
                if re.search(r"(?m)^\s*(@testable\s+)?import\s+AppAuth\b", path.read_text()):
                    importers.append(rel)
                if "AppAuth-iOS" in path.read_text():
                    pinners.append(rel)
            self.assertTrue(importers)
            for rel in importers:
                self.assertTrue(rel.startswith(self.AUTH + "/Sources/OrdersFoundationAuth/AppAuth"), rel)
            self.assertEqual(pinners, [self.AUTH + "/Package.swift"])
            self.assertNotIn("AppAuth", (app / "project.yml").read_text())

    def test_keycloak_plugin_knows_the_ios_client(self):
        realm = (ROOT / "plugins/keel-keycloak/skills/realm/SKILL.md").read_text()
        self.assertLessEqual(len(realm.splitlines()), 150)
        for needle in ("keel-ios:wire-keycloak", "<app-folder>-ios", "<bundle_id>:/oauth2redirect"):
            self.assertIn(needle, realm)
        reviewer = (ROOT / "plugins/keel-keycloak/agents/reviewer.md").read_text()
        self.assertIn("stacks.<app>.bundle_id", reviewer)
        self.assertIn("custom-scheme redirect", reviewer)

    def test_docs_name_the_skill(self):
        self.assertIn("`keel-ios:wire-keycloak`", (IOS / "README.md").read_text())
        testing = (IOS / "skills" / "testing" / "SKILL.md").read_text()
        self.assertIn("the sign-in UI test (added by `keel-ios:wire-keycloak`) runs only with", testing)
        stub = (SKELETON / "{{AppName}}" / "Info.plist").read_text()
        self.assertIn("<string>$(PRODUCT_BUNDLE_IDENTIFIER)</string>\n\t\t\t</array>", stub)  # the redirect's scheme


class IosDigestTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.root = self.tmp / "proj"
        (self.root / ".keel").mkdir(parents=True)
        self.data = self.tmp / "data"
        self.components({"app": IOS_ID, "server": "keel-spring-boot@keel"})

    def tearDown(self):
        self._tmp.cleanup()

    def components(self, mapping):
        (self.root / ".keel/project.json").write_text(json.dumps({"components": mapping}))

    def digest(self, path, session="s1", agent=None):
        env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(IOS), CLAUDE_PLUGIN_DATA=str(self.data))
        payload = {"cwd": str(self.root), "session_id": session, "tool_name": "Edit",
                   "tool_input": {"file_path": str(path)}}
        if agent:
            payload["agent_id"] = agent
        result = subprocess.run([sys.executable, str(IOS / "hooks/digest.py")], input=json.dumps(payload),
                                capture_output=True, text=True, env=env)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_hooks_json(self):
        config = json.loads((IOS / "hooks/hooks.json").read_text())
        self.assertTrue(config["description"].startswith("keel-ios:"))
        pre = config["hooks"]["PreToolUse"]
        self.assertEqual([m["matcher"] for m in pre], ["Edit|Write|MultiEdit"])
        self.assertEqual(pre[0]["hooks"], [{"type": "command", "command": "python3",
                                            "args": ["${CLAUDE_PLUGIN_ROOT}/hooks/digest.py"]}])

    def test_digest_once_per_session_and_agent(self):
        first = self.digest(self.root / "app/Orders/RootView.swift")
        text = first["hookSpecificOutput"]["additionalContext"]
        self.assertIn("keel-ios", text)
        self.assertIn("ios.md", text)
        self.assertLessEqual(len(text.splitlines()), 14)
        self.assertIsNone(self.digest(self.root / "app/Orders/AppConfig.swift"))
        self.assertIsNotNone(self.digest(self.root / "app/Orders/AppConfig.swift", agent="agent-7"))
        self.assertIsNotNone(self.digest(self.root / "app/Orders/AppConfig.swift", session="s2"))

    def test_digest_renamed_folder_and_other_plugins(self):
        self.components({"ios": IOS_ID, "server": "keel-spring-boot@keel"})
        self.assertIsNone(self.digest(self.root / "server/A.java"))
        self.assertIsNone(self.digest(self.root / "docs/specs/product.md"))
        self.assertIsNone(self.digest(self.root / "app/x.swift"))
        self.assertIsNotNone(self.digest(self.root / "ios/Packages/X/Sources/X/A.swift"))

    def test_digest_detects_an_unrecorded_xcodegen_app(self):
        self.components({"server": "keel-spring-boot@keel"})
        mobile = self.root / "mobile"
        (mobile / "Packages").mkdir(parents=True)
        (mobile / "project.yml").write_text("name: Orders\n")
        self.assertIsNotNone(self.digest(mobile / "Orders/A.swift"))
        (self.root / "server/Packages").mkdir(parents=True)
        (self.root / "server/project.yml").write_text("name: X\n")
        self.assertIsNone(self.digest(self.root / "server/A.swift", session="s2"))

    def test_digest_silent_outside_keel(self):
        plain = self.tmp / "plain"
        (plain / "app/Packages").mkdir(parents=True)
        (plain / "app/project.yml").write_text("name: X\n")
        self.assertIsNone(self.digest(plain / "app/A.swift"))
        for text in ("{", "[]", '{"components": []}'):
            (self.root / ".keel/project.json").write_text(text)
            self.assertIsNone(self.digest(self.root / "app/A.swift", session=text), text)


if __name__ == "__main__":
    unittest.main()


class IosSpecTagDocsTests(unittest.TestCase):
    """Every spec-tag form keel-ios teaches is one keel-specs coverage finds (found adopting the reference app)."""

    DOCS = (IOS / "skills" / "testing" / "SKILL.md", IOS_ASSETS / "CLAUDE.md", IOS_ASSETS / "rules" / "ios.md")

    def _found(self, swift: str):
        import keel_specs
        with tempfile.TemporaryDirectory() as tmp:
            test_dir = Path(tmp) / "app" / "AppTests"
            test_dir.mkdir(parents=True)
            (test_dir / "ExampleTests.swift").write_text(swift, encoding="utf-8")
            return sorted(keel_specs.tag_locations(Path(tmp), ["app"]))

    def test_no_doc_teaches_a_comment_tag(self):
        for doc in self.DOCS:
            text = doc.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"//\s*spec:", f"{doc.relative_to(ROOT)} teaches a comment tag coverage ignores")

    def test_the_testing_skill_examples_are_found(self):
        text = (IOS / "skills" / "testing" / "SKILL.md").read_text(encoding="utf-8")
        blocks = re.findall(r"```swift\n(.*?)```", text, re.S)
        tagged = [b for b in blocks if "spec" in b and "@Test" in b]
        self.assertTrue(tagged, "the testing skill shows how to tag a test")
        for block in tagged:
            expected = sorted(set(re.findall(r'(?:spec:|\.spec\(")([a-z0-9-]+/[a-z0-9-]+)', block)))
            self.assertTrue(expected, block)
            self.assertEqual(self._found("import Testing\nstruct ExampleTests {\n" + block + "\n}\n"), expected)
