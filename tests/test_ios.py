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
                                  "project/docs/contracts/fixtures/home-ping-response-ok.json"}})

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
