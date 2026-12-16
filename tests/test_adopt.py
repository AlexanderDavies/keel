import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "keel-core" / "lib"))

import keel_scaffold as sc  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "assets"
PLUGINS = Path(__file__).resolve().parents[1] / "plugins"
CORE_ASSETS = PLUGINS / "keel-core" / "assets"
SPRING_ASSETS = PLUGINS / "keel-spring-boot" / "assets" / "component"
VALUES = {"app_name": "orders", "AppName": "Orders", "base_pkg": "com.example.orders",
          "keel_repo": "AlexanderDavies/keel", "keel_ref": "stable"}


def run_cli(*argv):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = sc.main(list(argv))
    return code, buffer.getvalue()


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in Path(root).rglob("*") if p.is_file()}


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, rel, text):
        path = self.tmp / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path


class AdoptProjectTests(TempDirTest):
    def test_empty_folder_matches_new_project(self):
        with tempfile.TemporaryDirectory() as other:
            sc.new_project(Path(other), dict(VALUES), FIXTURES)
            expected = snapshot(other)
        report = sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        got = snapshot(self.tmp)
        project = json.loads(got.pop(".keel/project.json"))
        expected.pop(".keel/project.json")
        self.assertEqual(got, expected)
        self.assertTrue(project["adopted"])
        self.assertIn("WROTE CLAUDE.md", report)

    def test_untouched_files_stay_byte_identical(self):
        self.write("server/Main.java", "class Main {}\n")
        self.write("README.md", "mine\n")
        sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        self.assertEqual((self.tmp / "server/Main.java").read_text(), "class Main {}\n")
        self.assertEqual((self.tmp / "README.md").read_text(), "mine\n")

    def test_markdown_without_blocks_gets_them_appended(self):
        self.write("CLAUDE.md", "# Mine\n\nOur rules.\n")
        report = sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        text = (self.tmp / "CLAUDE.md").read_text()
        self.assertTrue(text.startswith("# Mine\n\nOur rules.\n"))
        self.assertIn("<!-- keel:begin principles -->", text)
        self.assertIn("<!-- keel:begin workflow -->", text)
        self.assertIn("MERGED CLAUDE.md (+principles, workflow)", report)
        delivered = json.loads((self.tmp / ".keel/blocks.json").read_text())["delivered"]
        self.assertEqual(delivered["CLAUDE.md"], ["principles", "workflow"])

    def test_markdown_with_some_blocks_gets_only_the_missing_ones(self):
        self.write("CLAUDE.md", "# Mine\n<!-- keel:begin principles -->\nold\n<!-- keel:end principles -->\n")
        report = sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        text = (self.tmp / "CLAUDE.md").read_text()
        self.assertEqual(text.count("keel:begin principles"), 1)
        self.assertIn("MERGED CLAUDE.md (+workflow)", report)

    def test_identical_file_is_left_alone_and_not_reported(self):
        sc.new_project(self.tmp, dict(VALUES), FIXTURES)
        (self.tmp / ".keel/project.json").unlink()
        report = sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        self.assertFalse([line for line in report if "CLAUDE.md" in line])

    def test_script_without_blocks_is_a_conflict_and_nothing_is_written(self):
        self.write("dev.sh", "#!/bin/sh\necho mine\n")
        before = snapshot(self.tmp)
        with self.assertRaises(sc.ScaffoldError) as ctx:
            sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        self.assertIn("CONFLICT dev.sh", str(ctx.exception))
        self.assertIn("--replace dev.sh", str(ctx.exception))
        self.assertEqual(snapshot(self.tmp), before)

    def test_replace_takes_keels_version_of_a_named_file(self):
        self.write("dev.sh", "#!/bin/sh\necho mine\n")
        self.write("CLAUDE.md", "# Mine\n")
        report = sc.adopt_project(self.tmp, dict(VALUES), FIXTURES, replace=["dev.sh"])
        self.assertIn("REPLACED dev.sh", report)
        self.assertIn("keel:begin components", (self.tmp / "dev.sh").read_text())
        self.assertTrue((self.tmp / "CLAUDE.md").read_text().startswith("# Mine\n"))

    def test_replace_of_a_path_keel_does_not_write_is_refused(self):
        with self.assertRaises(sc.ScaffoldError) as ctx:
            sc.adopt_project(self.tmp, dict(VALUES), FIXTURES, replace=["server/Main.java"])
        self.assertIn("server/Main.java", str(ctx.exception))
        self.assertFalse((self.tmp / ".keel").exists())

    def test_overwrite_replaces_every_differing_file(self):
        self.write("dev.sh", "#!/bin/sh\necho mine\n")
        self.write("CLAUDE.md", "# Mine\n")
        self.write("server/Main.java", "class Main {}\n")
        report = sc.adopt_project(self.tmp, dict(VALUES), FIXTURES, overwrite=True)
        self.assertIn("REPLACED dev.sh", report)
        self.assertIn("REPLACED CLAUDE.md", report)
        self.assertNotIn("# Mine", (self.tmp / "CLAUDE.md").read_text())
        self.assertEqual((self.tmp / "server/Main.java").read_text(), "class Main {}\n")

    def test_settings_are_merged_in_both_modes(self):
        for overwrite in (False, True):
            with self.subTest(overwrite=overwrite):
                for path in list(self.tmp.iterdir()):
                    shutil.rmtree(path) if path.is_dir() else path.unlink()
                self.write(".claude/settings.json", json.dumps({"permissions": {"allow": ["Bash(ls)"]}}))
                report = sc.adopt_project(self.tmp, dict(VALUES), FIXTURES, overwrite=overwrite)
                settings = json.loads((self.tmp / ".claude/settings.json").read_text())
                self.assertEqual(settings["permissions"], {"allow": ["Bash(ls)"]})
                self.assertIn("enabledPlugins", settings)
                self.assertIn("MERGED .claude/settings.json (settings)", report)

    def test_gitignore_is_a_union_in_both_modes(self):
        for overwrite in (False, True):
            with self.subTest(overwrite=overwrite):
                for path in list(self.tmp.iterdir()):
                    shutil.rmtree(path) if path.is_dir() else path.unlink()
                self.write(".gitignore", "# ours\napp/Pods/\n.DS_Store\n")
                report = sc.adopt_project(self.tmp, dict(VALUES), CORE_ASSETS, overwrite=overwrite,
                                          replace=[] if overwrite else ["dev.sh"])
                text = (self.tmp / ".gitignore").read_text()
                self.assertTrue(text.startswith("# ours\napp/Pods/\n.DS_Store\n"))
                self.assertEqual(text.count(".DS_Store\n"), 1)
                self.assertIn(".worktrees/\n", text)
                self.assertTrue([line for line in report if line.startswith("MERGED .gitignore (+")], report)

    def test_new_project_ignores_python_bytecode(self):
        # iam's realm-check.py and a project's own scripts leave __pycache__ behind (issue 18).
        sc.new_project(self.tmp, dict(VALUES), CORE_ASSETS)
        lines = (self.tmp / ".gitignore").read_text().splitlines()
        self.assertIn("__pycache__/", lines)
        self.assertIn("*.pyc", lines)

    def test_asset_without_blocks_keeps_the_projects_file(self):
        self.write("docs/specs/README.md", "our specs\n")
        report = sc.adopt_project(self.tmp, dict(VALUES), CORE_ASSETS)
        self.assertIn("KEPT docs/specs/README.md", report)
        self.assertEqual((self.tmp / "docs/specs/README.md").read_text(), "our specs\n")

    def test_refuses_an_existing_keel_project(self):
        sc.new_project(self.tmp, dict(VALUES), FIXTURES)
        with self.assertRaises(sc.ScaffoldError) as ctx:
            sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        self.assertIn("keel upgrade", str(ctx.exception))

    def test_real_assets_on_an_existing_repository(self):
        self.write("CLAUDE.md", "# Mine\n")
        self.write("README.md", "# Mine\n")
        self.write("dev.sh", "#!/bin/sh\n")
        report = sc.adopt_project(self.tmp, dict(VALUES), CORE_ASSETS, replace=["dev.sh"])
        self.assertIn("KEPT README.md", report)
        text = (self.tmp / "CLAUDE.md").read_text()
        for block in ("workflow", "definition-of-done", "principles", "memory"):
            self.assertIn(f"keel:begin {block}", text)
        self.assertNotIn("{{", text)

    def test_cli(self):
        self.write("dev.sh", "#!/bin/sh\n")
        code, out = run_cli("adopt", "--name", "orders", "--root", str(self.tmp), "--assets", str(FIXTURES))
        self.assertEqual(code, 1)
        self.assertIn("CONFLICT dev.sh", out)
        code, out = run_cli("adopt", "--name", "orders", "--root", str(self.tmp), "--assets", str(FIXTURES),
                            "--replace", "dev.sh")
        self.assertEqual(code, 0, out)
        self.assertIn("REPLACED dev.sh", out)
        self.assertIn("ADOPTED orders", out)
        project = json.loads((self.tmp / ".keel/project.json").read_text())
        self.assertEqual(project["base_pkg"], "com.example.orders")

    def _repo_on_feature_branch(self, default="main", with_origin=False):
        import subprocess
        def git(*a):
            subprocess.run(["git", *a], cwd=self.tmp, check=True, capture_output=True)
        git("init", "-q", "-b", default)
        git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")
        if with_origin:
            git("update-ref", f"refs/remotes/origin/{default}", "HEAD")
            git("symbolic-ref", "refs/remotes/origin/HEAD", f"refs/remotes/origin/{default}")
        git("checkout", "-q", "-b", "feature/2026-12-15-adopt-keel")

    def _recorded_default(self):
        return json.loads((self.tmp / ".keel/project.json").read_text())["default_branch"]

    def test_default_branch_is_not_the_adoption_branch(self):
        # The adopt skill switches to its feature branch before keel adopt runs (found adopting the reference app).
        self._repo_on_feature_branch("main")
        sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        self.assertEqual(self._recorded_default(), "main")

    def test_default_branch_comes_from_origin_head(self):
        self._repo_on_feature_branch("trunk", with_origin=True)
        sc.adopt_project(self.tmp, dict(VALUES), FIXTURES)
        self.assertEqual(self._recorded_default(), "trunk")

    def test_cli_default_branch_flag(self):
        self._repo_on_feature_branch("develop")
        code, out = run_cli("adopt", "--name", "orders", "--root", str(self.tmp), "--assets", str(FIXTURES),
                            "--default-branch", "develop")
        self.assertEqual(code, 0, out)
        self.assertEqual(self._recorded_default(), "develop")

    def test_cli_overwrite(self):
        self.write("dev.sh", "#!/bin/sh\n")
        code, out = run_cli("adopt", "--name", "orders", "--root", str(self.tmp), "--assets", str(FIXTURES),
                            "--overwrite")
        self.assertEqual(code, 0, out)
        self.assertIn("REPLACED dev.sh", out)


class AdoptComponentTests(TempDirTest):
    def setUp(self):
        super().setUp()
        sc.new_project(self.tmp, dict(VALUES), FIXTURES)
        self.write("server/build.gradle", "plugins { id 'java' }\n")

    def adopt(self, folder="server", assets=FIXTURES / "component", **kwargs):
        report = []
        sc.add_component(self.tmp, folder, "keel-spring-boot@keel", assets, dict(VALUES), report=report,
                         adopt=True, **kwargs)
        return report

    def test_no_skeleton_written_and_absent_files_listed(self):
        report = self.adopt()
        self.assertEqual((self.tmp / "server/build.gradle").read_text(), "plugins { id 'java' }\n")
        self.assertFalse((self.tmp / "server/src").exists())
        self.assertIn("ABSENT server/src/main/java/com/example/orders/App.java", report)
        self.assertNotIn("ABSENT server/build.gradle", report)

    def test_keel_files_and_blocks_written(self):
        self.adopt()
        self.assertIn("Server rules v1.", (self.tmp / "server/CLAUDE.md").read_text())
        self.assertTrue((self.tmp / ".claude/rules/server/server.md").exists())
        self.assertIn("  server", (self.tmp / "dev.sh").read_text())
        self.assertIn("  server:", (self.tmp / ".github/workflows/keel.yml").read_text())
        project = json.loads((self.tmp / ".keel/project.json").read_text())
        self.assertEqual(project["components"], {"server": "keel-spring-boot@keel"})
        self.assertTrue(project["stacks"]["server"]["adopted"])

    def test_facts_removed_from_an_adopted_record_stay_removed(self):
        # The FACTS step removes facts the folder lacks; adding the next component brought them back (found adopting
        # the reference app: obs regained its Collector image).
        self.write("db/docker-compose.yml", "services: {}\n")
        sc.add_component(self.tmp, "db", "keel-postgres@keel", PLUGINS / "keel-postgres" / "assets" / "component",
                         dict(VALUES), report=[], adopt=True)
        path = self.tmp / ".keel/project.json"
        project = json.loads(path.read_text())
        del project["stacks"]["db"]["flyway_image"]
        del project["stacks"]["db"]["roles"]["monitor"]
        path.write_text(json.dumps(project))
        kept = project["stacks"]["db"]
        self.adopt()
        self.assertEqual(json.loads(path.read_text())["stacks"]["db"], kept)

    def test_facts_are_reported_for_checking(self):
        report = self.adopt(assets=PLUGINS / "keel-postgres" / "assets" / "component")
        facts = [line for line in report if line.startswith("FACTS server:")]
        self.assertEqual(len(facts), 1, report)
        self.assertIn("image=postgres:", facts[0])
        self.assertIn("roles.monitor=orders_monitor", facts[0])
        self.assertIn("stacks.server", facts[0])

    def test_project_files_are_reported_not_written(self):
        self.write("app/project.yml", "x\n")
        report = []
        sc.add_component(self.tmp, "app", "keel-ios@keel", PLUGINS / "keel-ios" / "assets" / "component",
                         dict(VALUES, bundle_id="com.example.orders.app"), report=report, adopt=True)
        self.assertFalse((self.tmp / "docs/contracts/ping.md").exists())
        self.assertIn("ABSENT docs/contracts/ping.md (project file; write it if the code has it)", report)

    def test_folder_must_exist(self):
        before = snapshot(self.tmp)
        with self.assertRaises(sc.ScaffoldError) as ctx:
            self.adopt("api")
        self.assertIn("api does not exist", str(ctx.exception))
        self.assertEqual(snapshot(self.tmp), before)

    def test_folder_already_a_component_is_refused(self):
        self.adopt()
        with self.assertRaises(sc.ScaffoldError) as ctx:
            self.adopt()
        self.assertIn("already a component", str(ctx.exception))

    def test_reserved_name_still_refused(self):
        self.write("docs/x.md", "x\n")
        with self.assertRaises(sc.ScaffoldError):
            self.adopt("docs")

    def test_existing_claude_md_is_merged(self):
        self.write("server/CLAUDE.md", "# Our server\n")
        report = self.adopt()
        text = (self.tmp / "server/CLAUDE.md").read_text()
        self.assertTrue(text.startswith("# Our server\n"))
        self.assertIn("Server rules v1.", text)
        self.assertIn("MERGED server/CLAUDE.md (+server)", report)

    def test_overwrite_replaces_claude_md(self):
        self.write("server/CLAUDE.md", "# Our server\n")
        report = self.adopt(overwrite=True)
        self.assertNotIn("# Our server", (self.tmp / "server/CLAUDE.md").read_text())
        self.assertIn("REPLACED server/CLAUDE.md", report)

    def test_take_writes_a_named_skeleton_file(self):
        report = self.adopt(take=["src/main/java/com/example/orders/App.java"])
        self.assertTrue((self.tmp / "server/src/main/java/com/example/orders/App.java").exists())
        self.assertIn("TOOK server/src/main/java/com/example/orders/App.java", report)
        self.assertFalse([line for line in report if line.startswith("ABSENT")])

    def test_take_after_adoption_writes_only_the_named_files(self):
        self.adopt()
        before = (self.tmp / ".keel/project.json").read_text()
        report = self.adopt(take=["src/main/java/com/example/orders/App.java"])
        self.assertEqual(report, ["TOOK server/src/main/java/com/example/orders/App.java"])
        self.assertTrue((self.tmp / "server/src/main/java/com/example/orders/App.java").exists())
        self.assertEqual((self.tmp / ".keel/project.json").read_text(), before)

    def test_take_unknown_path_refused(self):
        before = snapshot(self.tmp)
        with self.assertRaises(sc.ScaffoldError) as ctx:
            self.adopt(take=["nope.txt"])
        self.assertIn("nope.txt", str(ctx.exception))
        self.assertEqual(snapshot(self.tmp), before)

    def test_take_existing_file_needs_overwrite(self):
        with self.assertRaises(sc.ScaffoldError) as ctx:
            self.adopt(take=["build.gradle"])
        self.assertIn("--overwrite", str(ctx.exception))
        report = self.adopt(take=["build.gradle"], overwrite=True)
        self.assertEqual((self.tmp / "server/build.gradle").read_text(), "group = 'com.example.orders'\n")
        self.assertIn("TOOK server/build.gradle (replaced)", report)

    def test_ports_given_override_allocation(self):
        self.adopt(assets=SPRING_ASSETS, ports_given={"http": 9090})
        project = json.loads((self.tmp / ".keel/project.json").read_text())
        self.assertEqual(project["ports"]["server"], {"http": 9090})

    def test_unknown_port_name_refused(self):
        with self.assertRaises(sc.ScaffoldError) as ctx:
            self.adopt(assets=SPRING_ASSETS, ports_given={"grpc": 9090})
        self.assertIn("grpc", str(ctx.exception))

    def test_port_taken_by_another_component_refused(self):
        self.adopt(assets=SPRING_ASSETS)
        self.write("api/build.gradle", "x\n")
        with self.assertRaises(sc.ScaffoldError) as ctx:
            self.adopt("api", assets=SPRING_ASSETS, ports_given={"http": 8080})
        self.assertIn("8080", str(ctx.exception))

    def test_take_port_and_overwrite_need_adopt(self):
        with self.assertRaises(sc.ScaffoldError):
            sc.add_component(self.tmp, "api", "keel-spring-boot@keel", FIXTURES / "component", dict(VALUES),
                             take=["build.gradle"])

    def test_upgrade_after_adoption_refreshes_only_blocks(self):
        self.write("server/CLAUDE.md", "# Our server\n")
        self.adopt()
        before = (self.tmp / "server/CLAUDE.md").read_text()
        report = sc.upgrade(self.tmp, sc.component_sources(self.tmp, "server", FIXTURES / "component"))
        self.assertEqual((self.tmp / "server/CLAUDE.md").read_text(), before)
        self.assertEqual(report, [])

    def test_cli(self):
        code, out = run_cli("add-component", "server", "--plugin", "keel-spring-boot@keel", "--assets",
                            str(SPRING_ASSETS), "--root", str(self.tmp), "--adopt", "--port", "http=8090",
                            "--take", "config/checkstyle/google_checks.xml")
        self.assertEqual(code, 0, out)
        self.assertIn("ADOPTED server", out)
        self.assertIn("TOOK server/config/checkstyle/google_checks.xml", out)
        self.assertIn("ABSENT server/gradlew", out)
        project = json.loads((self.tmp / ".keel/project.json").read_text())
        self.assertEqual(project["ports"]["server"], {"http": 8090})

    def test_cli_flags_need_adopt(self):
        code, out = run_cli("add-component", "api", "--plugin", "keel-spring-boot@keel", "--assets",
                            str(SPRING_ASSETS), "--root", str(self.tmp), "--port", "http=8090")
        self.assertEqual(code, 1)
        self.assertIn("--adopt", out)

    def test_cli_bad_port_value(self):
        code, out = run_cli("add-component", "server", "--plugin", "keel-spring-boot@keel", "--assets",
                            str(SPRING_ASSETS), "--root", str(self.tmp), "--adopt", "--port", "http=x")
        self.assertEqual(code, 1)
        self.assertIn("http=x", out)


class AdoptSuggestionTests(TempDirTest):
    STACKS = {name: PLUGINS / name / "assets" / "component" for name in
              ("keel-spring-boot", "keel-postgres", "keel-otel", "keel-kafka", "keel-keycloak", "keel-ios")}

    def test_each_stack_is_recognised(self):
        self.write("server/build.gradle", "plugins { id 'org.springframework.boot' version '4.0.0' }\n")
        self.write("db/docker-compose.yml", "services:\n  db:\n    image: postgres:16-alpine\n"
                                            "  m:\n    image: flyway/flyway:10\n")
        self.write("obs/docker-compose.yml", "services:\n  o:\n    image: grafana/otel-lgtm:0.28.0\n")
        self.write("queue/docker-compose.yml", "services:\n  k:\n    image: apache/kafka:3.8.0\n")
        self.write("iam/docker-compose.yml", "services:\n  k:\n    image: quay.io/keycloak/keycloak:26.8.2\n")
        self.write("app/Podfile", "platform :ios, '17.0'\n")
        self.write("notes/x.md", "postgres\n")
        self.write(".hidden/build.gradle", "org.springframework.boot\n")
        self.assertEqual(sc.adopt_suggestions(self.tmp, self.STACKS), [
            ("app", "keel-ios@keel"), ("db", "keel-postgres@keel"), ("iam", "keel-keycloak@keel"),
            ("obs", "keel-otel@keel"), ("queue", "keel-kafka@keel"), ("server", "keel-spring-boot@keel")])

    def test_xcodeproj_folder_counts(self):
        (self.tmp / "app/App.xcodeproj").mkdir(parents=True)
        self.assertEqual(sc.adopt_suggestions(self.tmp, self.STACKS), [("app", "keel-ios@keel")])

    def test_existing_components_are_skipped(self):
        sc.new_project(self.tmp, dict(VALUES), FIXTURES)
        self.write("server/build.gradle", "org.springframework.boot\n")
        sc.add_component(self.tmp, "server", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES), adopt=True)
        self.assertEqual(sc.adopt_suggestions(self.tmp, self.STACKS), [])

    def test_installed_stacks_in_repo_layout(self):
        found = sc.installed_stacks(PLUGINS / "keel-core")
        self.assertEqual(set(found), set(self.STACKS))

    def test_hints_are_not_recorded(self):
        sc.new_project(self.tmp, dict(VALUES), FIXTURES)
        self.write("server/build.gradle", "x\n")
        sc.add_component(self.tmp, "server", "keel-spring-boot@keel", SPRING_ASSETS, dict(VALUES), adopt=True)
        project = json.loads((self.tmp / ".keel/project.json").read_text())
        self.assertNotIn("adopt_hints", project["stacks"]["server"])

    def test_cli(self):
        self.write("server/build.gradle", "org.springframework.boot\n")
        code, out = run_cli("suggest-component", "--adopt", "--root", str(self.tmp))
        self.assertEqual(code, 0, out)
        self.assertEqual(out, "server keel-spring-boot@keel\n")


if __name__ == "__main__":
    unittest.main()
