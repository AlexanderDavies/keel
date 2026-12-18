import contextlib
import io
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "keel-core" / "lib"))

import keel_specs as specs  # noqa: E402


class SlugTests(unittest.TestCase):
    def test_slug_kebab_cases_names(self):
        self.assertEqual(specs.slug("Duplicate order is rejected!"), "duplicate-order-is-rejected")
        self.assertEqual(specs.slug("  Retry  once (429) "), "retry-once-429")


class ParseSpecTests(unittest.TestCase):
    SPEC = textwrap.dedent("""\
        # orders Specification

        - **Last changed by:** changes/archive/2026-01-01-x

        ## Purpose
        Orders can be placed.

        ## Requirements
        ### Requirement: Place order
        The system SHALL create an order.

        #### Scenario: Valid order
        - **WHEN** a valid order is submitted
        - **THEN** it is stored

        #### Scenario: Invalid order
        - **WHEN** quantity is zero
        - **THEN** it is rejected
        """)

    def test_parses_purpose_requirements_and_scenarios(self):
        spec = specs.parse_spec(self.SPEC)
        self.assertEqual(spec.purpose.strip(), "Orders can be placed.")
        self.assertEqual([r.name for r in spec.requirements], ["Place order"])
        self.assertEqual([s.name for s in spec.requirements[0].scenarios], ["Valid order", "Invalid order"])
        self.assertIn("SHALL", spec.requirements[0].body)
        self.assertTrue(spec.requirements[0].raw.startswith("### Requirement: Place order"))
        self.assertIn("Last changed by", spec.header)

    def test_headings_inside_code_fences_are_ignored(self):
        text = self.SPEC + "\n```markdown\n### Requirement: Not real\n#### Scenario: Nope\n```\n"
        self.assertEqual([r.name for r in specs.parse_spec(text).requirements], ["Place order"])

    def test_scenario_lines_exclude_fenced_content(self):
        text = self.SPEC + "\n```markdown\n- FROM: a\n- TO: b\n- one\n- two\n```\n"
        last = specs.parse_spec(text).requirements[0].scenarios[-1]
        self.assertEqual(last.lines, ["- **WHEN** quantity is zero", "- **THEN** it is rejected"])


class ParseDeltaTests(unittest.TestCase):
    def test_parses_all_delta_sections(self):
        text = textwrap.dedent("""\
            ## ADDED Requirements
            ### Requirement: Cancel order
            The system SHALL cancel.
            #### Scenario: Cancel pending
            - **WHEN** pending
            - **THEN** cancelled

            ## MODIFIED Requirements
            ### Requirement: Place order
            The system SHALL create an order idempotently.
            #### Scenario: Replay
            - **WHEN** the same key is sent twice
            - **THEN** one order exists

            ## REMOVED Requirements
            ### Requirement: Legacy export
            **Reason:** unused
            **Migration:** none

            ## RENAMED Requirements
            - FROM: `### Requirement: Old name`
            - TO: `### Requirement: New name`
            """)
        d = specs.parse_delta(text)
        self.assertEqual([r.name for r in d.added], ["Cancel order"])
        self.assertEqual([r.name for r in d.modified], ["Place order"])
        self.assertEqual(d.removed, [specs.Removal("Legacy export", "unused", "none")])
        self.assertEqual(d.renamed, [specs.Rename("Old name", "New name")])
        self.assertEqual(d.unknown_sections, [])

    def test_unknown_level_two_sections_are_reported(self):
        d = specs.parse_delta("## CHANGED Requirements\n")
        self.assertEqual(d.unknown_sections, ["CHANGED Requirements"])


VALID_CAPABILITY = textwrap.dedent("""\
    # orders Specification

    - **Last changed by:** changes/archive/2026-01-01-initial

    ## Purpose
    Orders can be placed.

    ## Requirements
    ### Requirement: Place order
    The system SHALL create an order.

    #### Scenario: Valid order
    - **WHEN** a valid order is submitted
    - **THEN** it is stored
    """)

ADD_CANCEL_DELTA = textwrap.dedent("""\
    ## ADDED Requirements
    ### Requirement: Cancel order
    The system SHALL cancel pending orders.

    #### Scenario: Cancel pending
    - **WHEN** a pending order is cancelled
    - **THEN** its status is cancelled
    """)

DESIGN_SECTIONS = ["Why", "What changes", "Goals / Non-goals / Anti-goals", "Locked decisions",
                   "Testing", "Builder's discretion"]


def design(drop=None, extra_lines=0, why_lines=1):
    parts = ["# Cancel orders — Design", "", "- **Status:** Approved", "- **Version:** 1.0", ""]
    for section in DESIGN_SECTIONS:
        if section == drop:
            continue
        parts += ["## " + section]
        parts += ["Line."] * (why_lines if section == "Why" else 1)
        parts += [""]
    parts += ["filler"] * extra_lines
    return "\n".join(parts) + "\n"


VALID_DESIGN = design()
CAP = "docs/specs/capabilities/orders/spec.md"
CHANGE = "docs/specs/changes/2026-01-02-change"


def write_tree(root, files):
    for rel, text in files.items():
        path = Path(root) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return Path(root)


def errors(issues):
    return [i for i in issues if i.level == "error"]


def warnings(issues):
    return [i for i in issues if i.level == "warning"]


def messages(issues):
    return " | ".join(i.message for i in issues)


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def tree(self, extra=None, delta=ADD_CANCEL_DELTA, capability=VALID_CAPABILITY, design_text=VALID_DESIGN):
        files = {
            CAP: capability,
            CHANGE + "/design.md": design_text,
            CHANGE + "/specs/orders/spec.md": delta,
        }
        files.update(extra or {})
        return write_tree(self.tmp, files)


def capability_with(requirements):
    return VALID_CAPABILITY.split("## Requirements")[0] + "## Requirements\n" + textwrap.dedent(requirements)


class CheckTests(TempDirTest):
    def test_valid_tree_has_no_errors(self):
        self.assertEqual(errors(specs.check(self.tree())), [])

    def test_requirement_without_scenario_is_error(self):
        cap = capability_with("### Requirement: Place order\nThe system SHALL create an order.\n")
        self.assertIn("has no scenario", messages(errors(specs.check(self.tree(capability=cap)))))

    def test_scenario_missing_then_is_error(self):
        cap = capability_with("""\
            ### Requirement: Place order
            The system SHALL create an order.
            #### Scenario: Valid order
            - **WHEN** a valid order is submitted
            """)
        self.assertIn("THEN", messages(errors(specs.check(self.tree(capability=cap)))))

    def test_requirement_without_shall_is_error(self):
        cap = capability_with("""\
            ### Requirement: Place order
            The system creates an order.
            #### Scenario: Valid order
            - **WHEN** a valid order is submitted
            - **THEN** it is stored
            """)
        self.assertIn("SHALL", messages(errors(specs.check(self.tree(capability=cap)))))

    def test_duplicate_scenario_slugs_are_errors(self):
        cap = capability_with("""\
            ### Requirement: Place order
            The system SHALL create an order.
            #### Scenario: Retry once
            - **WHEN** a
            - **THEN** b
            #### Scenario: Retry once!
            - **WHEN** a
            - **THEN** b
            """)
        self.assertIn("duplicate scenario", messages(errors(specs.check(self.tree(capability=cap)))))

    def test_modified_requirement_must_exist(self):
        delta = ADD_CANCEL_DELTA.replace("## ADDED Requirements", "## MODIFIED Requirements")
        self.assertIn("does not exist in capabilities/orders",
                      messages(errors(specs.check(self.tree(delta=delta)))))

    def test_added_requirement_must_not_exist(self):
        delta = ADD_CANCEL_DELTA.replace("Cancel order", "Place order")
        self.assertIn("already exists", messages(errors(specs.check(self.tree(delta=delta)))))

    def test_new_capability_delta_needs_purpose_and_only_added(self):
        delta = ADD_CANCEL_DELTA.replace("## ADDED Requirements", "## MODIFIED Requirements")
        root = self.tree(extra={CHANGE + "/specs/billing/spec.md": delta})
        found = messages(errors(specs.check(root)))
        self.assertIn("needs a ## Purpose", found)
        self.assertIn("only ADDED", found)

    def test_removed_requires_reason_and_migration(self):
        delta = "## REMOVED Requirements\n### Requirement: Place order\n"
        found = messages(errors(specs.check(self.tree(delta=delta))))
        self.assertIn("Reason", found)
        self.assertIn("Migration", found)

    def test_design_missing_required_section_is_error(self):
        root = self.tree(design_text=design(drop="Builder's discretion"))
        self.assertIn("Builder's discretion", messages(errors(specs.check(root))))

    def test_long_design_is_warning_not_error(self):
        issues = specs.check(self.tree(design_text=design(extra_lines=260)))
        self.assertEqual(errors(issues), [])
        self.assertIn("250", messages(warnings(issues)))

    def test_contract_without_version_is_warning(self):
        # Adoption issue 25: a contract with no **Version:** line escaped `keel-specs pins` silently, so a plan
        # could not pin it and nothing said so. README.md and fixtures are not contracts.
        root = self.tree(extra={
            "docs/contracts/README.md": "# Contracts\n",
            "docs/contracts/orders-place.md": "# Place order\n\n**Version:** 1.0\n",
            "docs/contracts/orders-cancel.md": "# Cancel order\n",
            "docs/contracts/fixtures/orders-cancel-ok.md": "{}\n",
        })
        issues = specs.check(root)
        self.assertEqual(errors(issues), [])
        unversioned = [i for i in warnings(issues) if "Version" in i.message]
        self.assertEqual([Path(i.path).name for i in unversioned], ["orders-cancel.md"], messages(unversioned))

    def test_long_why_is_warning(self):
        issues = specs.check(self.tree(design_text=design(why_lines=7)))
        self.assertEqual(errors(issues), [])
        self.assertIn("Why", messages(warnings(issues)))

    def test_templates_and_archive_are_skipped(self):
        root = self.tree(extra={
            "docs/specs/_templates/delta-spec.md": "## BOGUS\n",
            "docs/specs/changes/archive/2025-01-01-old/design.md": "nothing",
            "docs/specs/changes/archive/2025-01-01-old/specs/orders/spec.md": "## BOGUS\n",
        })
        self.assertEqual(errors(specs.check(root)), [])


def run_cli(*argv):
    """Run specs.main, returning (exit code, captured stdout)."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = specs.main(list(argv))
    return code, buffer.getvalue()


def snapshot(root):
    return {str(p.relative_to(root)): p.read_text() for p in Path(root).rglob("*") if p.is_file()}


class CliTests(TempDirTest):
    def test_check_exit_codes(self):
        valid = self.tree()
        self.assertEqual(run_cli("--root", str(valid), "check")[0], 0)
        (valid / CAP).write_text(capability_with("### Requirement: X\nNo shall.\n"))
        self.assertEqual(run_cli("--root", str(valid), "check")[0], 1)


ARCHIVE_CAPABILITY = capability_with("""\
    ### Requirement: Place order
    The system SHALL create an order.

    #### Scenario: Valid order
    - **WHEN** a valid order is submitted
    - **THEN** it is stored

    ### Requirement: Legacy export
    The system SHALL export   orders  as CSV.

    #### Scenario: Export
    - **WHEN** an export is requested
    - **THEN** a CSV is returned

    ### Requirement: Old name
    The system SHALL keep   this   spacing.

    #### Scenario: Spacing kept
    - **WHEN** archived
    - **THEN** text is unchanged
    """)

FULL_DELTA = textwrap.dedent("""\
    ## ADDED Requirements
    ### Requirement: Cancel order
    The system SHALL cancel pending orders.

    #### Scenario: Cancel pending
    - **WHEN** a pending order is cancelled
    - **THEN** its status is cancelled

    ## MODIFIED Requirements
    ### Requirement: Place order
    The system SHALL create an order idempotently.

    #### Scenario: Replay
    - **WHEN** the same key is sent twice
    - **THEN** one order exists

    ## REMOVED Requirements
    ### Requirement: Legacy export
    **Reason:** unused
    **Migration:** none

    ## RENAMED Requirements
    - FROM: `### Requirement: Old name`
    - TO: `### Requirement: New name`
    """)

NEW_CAPABILITY_DELTA = "## Purpose\nBilling is recorded.\n\n" + ADD_CANCEL_DELTA.replace("Cancel order", "Record invoice")


class ArchiveTests(TempDirTest):
    def test_archive_applies_all_operations_in_order(self):
        root = self.tree(capability=ARCHIVE_CAPABILITY, delta=FULL_DELTA)
        specs.archive(root, "2026-01-02-change")
        text = (root / CAP).read_text()
        cap = specs.parse_spec(text)
        self.assertEqual([r.name for r in cap.requirements], ["Place order", "New name", "Cancel order"])
        self.assertIn("idempotently", cap.requirements[0].body)
        self.assertIn("**Last changed by:** changes/archive/2026-01-02-change", text)
        self.assertNotIn("2026-01-01-initial", text)
        self.assertTrue((root / "docs/specs/changes/archive/2026-01-02-change/design.md").exists())
        self.assertFalse((root / CHANGE).exists())

    def test_archive_creates_new_capability(self):
        root = self.tree(extra={CHANGE + "/specs/billing/spec.md": NEW_CAPABILITY_DELTA})
        specs.archive(root, "2026-01-02-change")
        billing = root / "docs/specs/capabilities/billing/spec.md"
        spec = specs.parse_spec(billing.read_text())
        self.assertTrue(billing.read_text().startswith("# billing Specification"))
        self.assertEqual(spec.purpose, "Billing is recorded.")
        self.assertEqual([r.name for r in spec.requirements], ["Record invoice"])
        self.assertEqual(specs.check(root), [])

    def test_archive_is_atomic_when_any_delta_conflicts(self):
        rename_onto_existing = ("## RENAMED Requirements\n"
                                "- FROM: `### Requirement: Old billing`\n"
                                "- TO: `### Requirement: Charge card`\n")
        root = self.tree(extra={
            CHANGE + "/specs/billing/spec.md": rename_onto_existing,
            "docs/specs/capabilities/billing/spec.md": capability_with("""\
                ### Requirement: Old billing
                The system SHALL bill.

                #### Scenario: Bill
                - **WHEN** a
                - **THEN** b

                ### Requirement: Charge card
                The system SHALL charge.

                #### Scenario: Charge
                - **WHEN** a
                - **THEN** b
                """),
        })
        self.assertIn("already exists", messages(errors(specs.check(root))))  # check's dry run catches it
        before = snapshot(root)
        with mock.patch.object(specs, "check", return_value=[]):  # force the apply phase to meet the conflict
            code, output = run_cli("--root", str(root), "archive", "2026-01-02-change")
        self.assertEqual(code, 1)
        self.assertIn("already exists", output)
        self.assertEqual(snapshot(root), before)

    def test_archive_refuses_when_check_has_errors(self):
        root = self.tree(design_text=design(drop="Why"))
        before = snapshot(root)
        self.assertEqual(run_cli("--root", str(root), "archive", "2026-01-02-change")[0], 1)
        self.assertEqual(snapshot(root), before)

    def test_archive_unknown_change_is_error(self):
        root = self.tree()
        code, output = run_cli("--root", str(root), "archive", "2099-01-01-nope")
        self.assertEqual(code, 1)
        self.assertIn("no active change", output)

    def test_render_preserves_untouched_requirement_text(self):
        root = self.tree(capability=ARCHIVE_CAPABILITY, delta=ADD_CANCEL_DELTA)
        specs.archive(root, "2026-01-02-change")
        text = (root / CAP).read_text()
        self.assertIn("The system SHALL export   orders  as CSV.", text)
        self.assertIn("The system SHALL keep   this   spacing.", text)
        self.assertTrue(text.endswith("\n") and not text.endswith("\n\n"))



def git(root, *args):
    return subprocess.run(["git", "-C", str(root), "-c", "commit.gpgsign=false", *args],
                          check=True, capture_output=True, text=True).stdout.strip()


def git_repo(root):
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    return git(root, "rev-parse", "HEAD")


PLAN = "docs/plans/2026-01-03-change.md"


def plan_text(sha, paths=(CAP, CHANGE + "/design.md"), change=CHANGE + "/"):
    rows = "\n".join(f"| `{p}` | 1.0 | `{sha}` |" for p in paths)
    return (f"# Change Implementation Plan\n\n**Change:** `{change}`\n\n"
            f"## Pinned inputs\n\n| Input | Version | Commit |\n|-------|---------|--------|\n{rows}\n\n"
            "## Scenario coverage\n")


class PinsTests(TempDirTest):
    def pinned_repo(self):
        root = self.tree()
        sha = git_repo(root)
        write_tree(root, {PLAN: plan_text(sha)})
        return root, sha

    def test_parse_pins_reads_change_and_table(self):
        change, pins = specs.parse_pins(plan_text("abc1234"))
        self.assertEqual(change, CHANGE + "/")
        self.assertEqual(pins, [specs.Pin(CAP, "1.0", "abc1234"), specs.Pin(CHANGE + "/design.md", "1.0", "abc1234")])

    def test_unchanged_pins_pass(self):
        root, _ = self.pinned_repo()
        self.assertEqual(errors(specs.pins(root, Path(PLAN))), [])

    def test_changed_file_is_error(self):
        root, sha = self.pinned_repo()
        (root / CAP).write_text(VALID_CAPABILITY + "\n<!-- edited -->\n")
        git(root, "commit", "-qam", "edit")
        self.assertIn(f"changed since {sha}", messages(errors(specs.pins(root, Path(PLAN)))))

    def test_uncommitted_change_is_error(self):
        root, _ = self.pinned_repo()
        (root / CHANGE / "design.md").write_text(VALID_DESIGN + "more\n")
        self.assertIn("design.md", " ".join(i.path + i.message for i in errors(specs.pins(root, Path(PLAN)))))

    def test_missing_pinned_file_is_error(self):
        root, _ = self.pinned_repo()
        (root / CAP).unlink()
        self.assertIn("missing", messages(errors(specs.pins(root, Path(PLAN)))))

    def test_pins_unknown_sha_is_error(self):
        root, _ = self.pinned_repo()
        write_tree(root, {PLAN: plan_text("deadbeef")})
        self.assertIn("unknown commit", messages(errors(specs.pins(root, Path(PLAN)))))

    def test_pins_outside_git_repo_is_error(self):
        root = self.tree(extra={PLAN: plan_text("abc1234")})
        code, output = run_cli("--root", str(root), "pins", PLAN)
        self.assertEqual(code, 1)
        self.assertIn("not a git repository", output)

    def test_plan_without_pins_table_is_error(self):
        root, _ = self.pinned_repo()
        write_tree(root, {PLAN: "# Plan\n\n**Change:** `x/`\n"})
        self.assertIn("Pinned inputs", messages(errors(specs.pins(root, Path(PLAN)))))

    def test_plan_naming_the_archived_change_skips_pins(self):
        # A plan written or repointed after archiving names changes/archive/<change>/ (found adopting the reference
        # app, whose converted plans point at the archive).
        root, sha = self.pinned_repo()
        specs.archive(root, "2026-01-02-change")
        write_tree(root, {PLAN: plan_text(sha, change="docs/specs/changes/archive/2026-01-02-change/")})
        code, output = run_cli("--root", str(root), "pins", PLAN)
        self.assertEqual(code, 0, output)
        self.assertIn("historical", output)

    def test_archived_change_skips_pins(self):
        root, _ = self.pinned_repo()
        specs.archive(root, "2026-01-02-change")
        code, output = run_cli("--root", str(root), "pins", PLAN)
        self.assertEqual(code, 0)
        self.assertIn("archived", output)



RETRY_DELTA = textwrap.dedent("""\
    ## ADDED Requirements
    ### Requirement: Retry payment
    The system SHALL retry a failed payment.

    #### Scenario: Retry
    - **WHEN** a payment fails
    - **THEN** it is retried
    """)

JAVA_TEST = '@Test @Tag("spec:orders/cancel-pending")\nvoid pendingOrder_isCancelled() {}\n'
SWIFT_TEST = '@Test("spec:orders/cancel-pending pending order is cancelled")\nfunc pendingOrder_isCancelled() {}\n'


class CoverageTests(TempDirTest):
    def test_all_scenarios_tagged_passes_for_java(self):
        root = self.tree(extra={"server/src/test/java/CancelIT.java": JAVA_TEST})
        self.assertEqual(errors(specs.coverage(root, "2026-01-02-change")), [])

    def test_all_scenarios_tagged_passes_for_swift(self):
        root = self.tree(extra={"app/Packages/Orders/Tests/CancelTests.swift": SWIFT_TEST})
        self.assertEqual(errors(specs.coverage(root, "2026-01-02-change")), [])

    def test_coverage_finds_tags_in_a_renamed_folder(self):
        root = self.tree(extra={"api/src/test/java/CancelIT.java": JAVA_TEST,
                                ".keel/project.json": '{"components": {"api": "keel-spring-boot@keel"}}'})
        self.assertEqual(errors(specs.coverage(root, "2026-01-02-change")), [])

    def test_missing_scenario_tag_is_error(self):
        root = self.tree()
        found = messages(errors(specs.coverage(root, "2026-01-02-change")))
        self.assertIn("spec:orders/cancel-pending", found)
        self.assertIn("Cancel order", found)

    def test_tag_must_match_whole_slug(self):
        root = self.tree(delta=RETRY_DELTA, extra={
            "server/src/test/java/RetryTest.java": '@Tag("spec:orders/retry-once")\nvoid retryOnce() {}\n'})
        self.assertIn("spec:orders/retry", messages(errors(specs.coverage(root, "2026-01-02-change"))))

    def test_removed_requirements_need_no_tests(self):
        delta = "## REMOVED Requirements\n### Requirement: Place order\n**Reason:** gone\n**Migration:** none\n"
        self.assertEqual(errors(specs.coverage(self.tree(delta=delta), "2026-01-02-change")), [])

    def test_build_directories_are_ignored(self):
        root = self.tree(extra={"app/build/Tests/Generated.swift": SWIFT_TEST})
        self.assertEqual(len(errors(specs.coverage(root, "2026-01-02-change"))), 1)

    def test_custom_source_dirs(self):
        root = self.tree(extra={"web/src/test/java/CancelTest.java": JAVA_TEST})
        self.assertEqual(run_cli("--root", str(root), "coverage", "2026-01-02-change", "--src", "web")[0], 0)

    def test_unknown_change_is_error(self):
        self.assertIn("no active change", messages(errors(specs.coverage(self.tree(), "2099-01-01-nope"))))



class RealTestCoverageTests(TempDirTest):
    CHANGE = "2026-01-02-change"

    def covered(self, files, **kw):
        root = self.tree(extra=files)
        return errors(specs.coverage(root, self.CHANGE, **kw))

    def test_real_tag_in_test_source_covers(self):
        self.assertEqual(self.covered({"server/src/test/java/CancelTest.java": JAVA_TEST}), [])

    def test_comment_in_main_does_not_cover(self):
        self.assertEqual(len(self.covered({"server/src/main/java/Cancel.java": '// @Tag("spec:orders/cancel-pending")\n'})), 1)

    def test_tag_in_main_source_does_not_cover(self):
        self.assertEqual(len(self.covered({"server/src/main/java/Cancel.java": JAVA_TEST})), 1)

    def test_integration_test_source_set_covers(self):
        # The Spring Boot scaffold keeps every @SpringBootTest in src/integrationTest.
        self.assertEqual(self.covered({"server/src/integrationTest/java/CancelIT.java": JAVA_TEST}), [])

    def test_other_gradle_test_source_sets_cover(self):
        self.assertEqual(self.covered({"server/src/functionalTest/kotlin/A.kt": JAVA_TEST}), [])

    def test_source_set_merely_containing_test_does_not_cover(self):
        self.assertEqual(len(self.covered({"server/src/testFixtures/java/Cancel.java": JAVA_TEST})), 1)
        self.assertEqual(len(self.covered({"server/src/main/java/integrationTest/Cancel.java": JAVA_TEST})), 1)

    def test_commented_tag_does_not_cover(self):
        body = ('// @Tag("spec:orders/cancel-pending")\n/* @Tag("spec:orders/cancel-pending") */\n'
                '/*\n * @Tag("spec:orders/cancel-pending")\n */\nvoid t() {}\n')
        self.assertEqual(len(self.covered({"server/src/test/java/CancelTest.java": body})), 1)

    def test_disabled_test_does_not_cover(self):
        body = '@Test @Disabled @Tag("spec:orders/cancel-pending")\nvoid t() {}\n'
        found = self.covered({"server/src/test/java/CancelTest.java": body})
        self.assertIn("disabled", messages(found))
        swift = '@Test(.disabled("flaky"), .tags(.spec("orders/cancel-pending")))\nfunc t() {}\n'
        self.assertEqual(len(self.covered({"app/Tests/CancelTests.swift": swift})), 1)

    def test_disabled_class_does_not_cover(self):
        java = '@Disabled\nclass CancelTest {\n' + JAVA_TEST + '}\n'
        found = self.covered({"server/src/test/java/CancelTest.java": java})
        self.assertIn("disabled", messages(found))
        swift = ('@Suite(.disabled("flaky"))\nstruct CancelTests {\n'
                 '@Test(.tags(.spec("orders/cancel-pending")))\nfunc t() {}\n}\n')
        self.assertIn("disabled", messages(self.covered({"app/Tests/CancelTests.swift": swift})))

    def test_disabled_outer_class_with_nested_does_not_cover(self):
        java = ('@Disabled\nclass Outer {\n  @Nested class Inner {\n'
                '    @Test @Tag("spec:orders/cancel-pending") void inner() {}\n  }\n'
                '  @Test @Tag("spec:orders/cancel-pending") void m() {}\n}\n')
        found = self.covered({"server/src/test/java/Outer.java": java})
        self.assertIn("disabled", messages(found))
        enabled = java.replace("@Disabled\n", "")
        self.assertEqual(self.covered({"server/src/test/java/Outer.java": enabled}), [])

    def test_brace_in_string_inside_disabled_class_does_not_cover(self):
        tag = '@Test @Tag("spec:orders/cancel-pending") void m() {}\n'
        for literal in ('String s = "}";', "char c = '}';", 'String s = "a // b }";',
                        'String s = """\n    }\n    """;'):
            java = '@Disabled\nclass Outer {\n  %s\n  %s}\n' % (literal, tag)
            found = self.covered({"server/src/test/java/Outer.java": java})
            self.assertIn("disabled", messages(found), literal)

    def test_tag_after_url_string_on_same_line_still_covers(self):
        java = 'class T {\n  String u = "http://x"; @Test @Tag("spec:orders/cancel-pending") void m() {}\n}\n'
        self.assertEqual(self.covered({"server/src/test/java/T.java": java}), [])

    def test_one_line_class_does_not_capture_following_classes(self):
        java = 'package pkg;\nclass Empty {}\nclass Real {\n' + JAVA_TEST + '}\n'
        root = self.tree(extra={"server/src/test/java/Real.java": java})
        refs = specs.tag_locations(root, ["server"])["orders/cancel-pending"]
        self.assertEqual([r.cls for r in refs], ["pkg.Real"])

    def test_kotlin_backtick_apostrophe_in_disabled_class_does_not_cover(self):
        kotlin = ('@Disabled\nclass A {\n  @Test fun `doesn\'t fail`() {\n  }\n'
                  '  @Test @Tag("spec:orders/cancel-pending") fun m() {}\n}\n')
        found = self.covered({"server/src/test/kotlin/A.kt": kotlin})
        self.assertIn("disabled", messages(found))
        one_line = ('@Disabled class A { @Test fun `doesn\'t fail`() { } '
                    '@Test @Tag("spec:orders/cancel-pending") fun m() {} }\n')
        self.assertEqual(len(self.covered({"server/src/test/kotlin/A.kt": one_line})), 1)

    def test_kotlin_backtick_method_name_tag_covers(self):
        kotlin = ('package pkg\nclass A {\n  @Test @Tag("spec:orders/cancel-pending") fun `doesn\'t fail`() {}\n'
                  "  val c = '\\''\n}\n")
        root = self.tree(extra={"server/src/test/kotlin/A.kt": kotlin})
        refs = specs.tag_locations(root, ["server"])["orders/cancel-pending"]
        self.assertEqual([(r.cls, r.method, r.disabled) for r in refs], [("pkg.A", "doesn't fail", False)])
        one_line = 'class A { @Test @Tag("spec:orders/cancel-pending") fun `doesn\'t fail`() {} }\n'
        self.assertEqual(self.covered({"server/src/test/kotlin/A.kt": one_line}), [])

    def test_swift_apostrophe_in_code_does_not_break_scanning(self):
        tagged = '  @Test(.tags(.spec("orders/cancel-pending")))\n  func t() {}\n'
        for literal in ('let s = "\\(name + "\'s")"', 'let s = #"it\'s \\ "}" here"#',
                        'let s = "\\(items.map { "\'" + $0 })"', 'let s = ##"a "# } \'"##',
                        'let s = #"""\n  it\'s }\n  """#'):
            disabled = '@Suite(.disabled("x"))\nstruct CancelTests {\n  %s\n%s}\n' % (literal, tagged)
            self.assertIn("disabled", messages(self.covered({"app/Tests/CancelTests.swift": disabled})), literal)
            enabled = 'struct CancelTests {\n  %s\n%s}\n' % (literal, tagged)
            self.assertEqual(self.covered({"app/Tests/CancelTests.swift": enabled}), [], literal)

    def test_unbalanced_file_fails_closed(self):
        tag = '  @Test @Tag("spec:orders/cancel-pending") void m() {}\n'
        for java in ('class A {\n' + tag + '}\n}\n', 'class A {\n' + tag,
                     'class A {\n' + tag + '}\n/* never closed\n', 'class A {\n' + tag + '}\nString s = "open\n'):
            found = self.covered({"server/src/test/java/A.java": java})
            self.assertIn("could not be parsed", messages(found), java)

    def test_nested_class_junit_name_matches(self):
        java = ('package pkg;\nclass Outer {\n  @Nested class Inner {\n'
                '    @Test @Tag("spec:orders/cancel-pending") void m() {}\n  }\n}\n')
        files = {"server/src/test/java/Outer.java": java}
        refs = specs.tag_locations(self.tree(extra=files), ["server"])["orders/cancel-pending"]
        self.assertEqual([r.cls for r in refs], ["pkg.Outer$Inner"])
        write_tree(self.tmp, {"junit/TEST-a.xml":
                              '<testsuite><testcase classname="pkg.Outer$Inner" name="m()"/></testsuite>'})
        self.assertEqual(self.covered(files, junit=self.tmp / "junit"), [])

    def test_non_utf8_spec_at_since_reports_error(self):
        root = self.tree()
        (root / CAP).write_bytes(b"# orders\n\xff\xfe\n")
        git_repo(root)
        (root / CAP).write_text(VALID_CAPABILITY)
        code, output = run_cli("--root", str(root), "coverage", "--since", "HEAD")
        self.assertEqual(code, 1)
        self.assertIn("not valid UTF-8", output)
        self.assertNotIn("Traceback", output)

    def test_swift_tags_trait_covers(self):
        swift = '@Test(.tags(.spec("orders/cancel-pending")))\nfunc t() {}\n'
        self.assertEqual(self.covered({"app/Tests/CancelTests.swift": swift}), [])

    def test_notes_file_does_not_cover(self):
        self.assertEqual(len(self.covered({"server/src/test/notes.md": '@Tag("spec:orders/cancel-pending")\n'})), 1)

    def test_tag_locations_records_class_and_method(self):
        root = self.tree(extra={"server/src/test/java/CancelTest.java":
                                "package com.acme;\nclass CancelTest {\n" + JAVA_TEST + "}\n"})
        refs = specs.tag_locations(root, ["server"])["orders/cancel-pending"]
        self.assertEqual([(r.cls, r.method, r.disabled) for r in refs],
                         [("com.acme.CancelTest", "pendingOrder_isCancelled", False)])

    def junit_dir(self, body):
        write_tree(self.tmp, {"junit/TEST-a.xml": '<testsuite>%s</testsuite>' % body})
        return self.tmp / "junit"

    def test_junit_requires_passing_run(self):
        files = {"server/src/test/java/CancelTest.java":
                 "package com.acme;\nclass CancelTest {\n" + JAVA_TEST + "}\n"}
        case = '<testcase classname="com.acme.CancelTest" name="pendingOrder_isCancelled()">%s</testcase>'
        self.assertEqual(self.covered(files, junit=self.junit_dir(case % "")), [])
        for child in ("<skipped/>", "<failure message='x'/>", "<error message='x'/>"):
            self.assertEqual(len(self.covered(files, junit=self.junit_dir(case % child))), 1, child)
        self.assertEqual(len(self.covered(files, junit=self.junit_dir(""))), 1)
        self.assertIn("not found", messages(self.covered(files, junit=self.tmp / "nope")))

    def test_cli_junit_flag(self):
        files = {"server/src/test/java/CancelTest.java": "class CancelTest {\n" + JAVA_TEST + "}\n"}
        root = self.tree(extra=files)
        junit = self.junit_dir('<testcase classname="CancelTest" name="pendingOrder_isCancelled"/>')
        self.assertEqual(run_cli("--root", str(root), "coverage", self.CHANGE, "--junit", str(junit))[0], 0)
        self.assertEqual(run_cli("--root", str(root), "coverage", self.CHANGE, "--junit", str(self.tmp / "x"))[0], 1)

    def test_requirement_text_change_counts_for_since(self):
        root = self.tree()
        git_repo(root)
        self.assertEqual(errors(specs.coverage(root, None, since="HEAD")), [])
        (root / CAP).write_text(VALID_CAPABILITY.replace("SHALL create", "SHALL NOT create"))
        self.assertIn("spec:orders/valid-order", messages(errors(specs.coverage(root, None, since="HEAD"))))

    def test_check_rejects_uncoverable_names(self):
        root = self.tree(extra={"docs/specs/capabilities/Order_Mgmt/spec.md": VALID_CAPABILITY})
        self.assertIn("Order_Mgmt", messages(errors(specs.check(root))))
        cap = capability_with("""\
            ### Requirement: Odd
            The system SHALL cope.

            #### Scenario: \u00bf\u00a1
            - **WHEN** x
            - **THEN** y
            """)
        self.assertIn("empty slug", messages(errors(specs.check(self.tree(capability=cap)))))

    def test_non_utf8_spec_reports_error(self):
        root = self.tree()
        (root / CAP).write_bytes(b"# orders\n\xff\xfe\n")
        self.assertIn("not valid UTF-8", messages(errors(specs.check(root))))
        code, output = run_cli("--root", str(root), "check")
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", output)


class PinStrictnessTests(TempDirTest):
    def test_pin_absent_at_sha_fails(self):
        root = self.tree()
        sha = git_repo(root)
        later = "docs/specs/capabilities/billing/spec.md"
        write_tree(root, {later: VALID_CAPABILITY})
        git(root, "add", "-A")
        git(root, "commit", "-qm", "later")
        write_tree(root, {PLAN: plan_text(sha, paths=(later,))})
        self.assertIn("absent at", messages(errors(specs.pins(root, Path(PLAN)))))

    def test_symbolic_pin_rejected(self):
        root = self.tree()
        git_repo(root)
        for ref in ("HEAD", "main"):
            write_tree(root, {PLAN: plan_text(ref)})
            self.assertIn("pin a commit SHA", messages(errors(specs.pins(root, Path(PLAN)))), ref)

    def test_pin_version_mismatch_fails(self):
        root = self.tree(capability="**Version:** 2.0\n\n" + VALID_CAPABILITY)
        sha = git_repo(root)
        write_tree(root, {PLAN: plan_text(sha, paths=(CAP,))})
        self.assertIn("Version", messages(errors(specs.pins(root, Path(PLAN)))))
        write_tree(root, {PLAN: plan_text(sha, paths=(CAP,)).replace("| 1.0 |", "| 2.0 |")})
        self.assertEqual(errors(specs.pins(root, Path(PLAN))), [])


TEMPLATES = Path(__file__).resolve().parents[1] / "plugins" / "keel-core" / "assets" / "templates"


class ReviewFixTests(TempDirTest):
    # I1 — coverage must still run once the change is archived in the same PR
    def test_coverage_works_for_archived_change(self):
        root = self.tree(extra={"server/src/test/java/CancelTest.java": JAVA_TEST})
        specs.archive(root, "2026-01-02-change")
        self.assertEqual(errors(specs.coverage(root, "2026-01-02-change")), [])
        (root / "server/src/test/java/CancelTest.java").unlink()
        self.assertIn("spec:orders/cancel-pending", messages(errors(specs.coverage(root, "2026-01-02-change"))))

    # I2 — archive must not silently drop content
    def test_unknown_section_in_capability_is_error(self):
        cap = VALID_CAPABILITY + "\n## Notes\nImportant context.\n"
        self.assertIn("## Notes", messages(errors(specs.check(self.tree(capability=cap)))))

    def test_prose_before_first_requirement_is_error(self):
        cap = VALID_CAPABILITY.replace("## Requirements\n", "## Requirements\nSome intro prose.\n")
        self.assertIn("before the first requirement", messages(errors(specs.check(self.tree(capability=cap)))))

    def test_archive_applies_purpose_to_existing_capability(self):
        delta = "## Purpose\nOrders can be placed and cancelled.\n\n" + ADD_CANCEL_DELTA
        root = self.tree(delta=delta)
        specs.archive(root, "2026-01-02-change")
        self.assertEqual(specs.parse_spec((root / CAP).read_text()).purpose, "Orders can be placed and cancelled.")

    # I3 — HTML comments are not spec content
    def test_commented_out_requirement_is_ignored(self):
        cap = VALID_CAPABILITY + "\n<!--\n### Requirement: Draft idea\nThe system SHALL maybe.\n-->\n"
        self.assertEqual([r.name for r in specs.parse_spec(cap).requirements], ["Place order"])

    @unittest.skipUnless(TEMPLATES.exists(), "templates arrive in Task 4")
    def test_archiving_shipped_templates_leaves_no_comments(self):
        templates = TEMPLATES
        root = self.tree(
            capability=(templates / "capability-spec.md").read_text(),
            delta=(templates / "delta-spec.md").read_text(),
            design_text=(templates / "design.md").read_text())
        self.assertEqual(errors(specs.check(root)), [])
        specs.archive(root, "2026-01-02-change")
        archived = (root / CAP).read_text()
        self.assertNotIn("<!--", archived)
        self.assertNotIn("```", archived)
        self.assertEqual(specs.check(root), [])

    # I4 — renames must apply or fail loudly, and compose with MODIFIED
    def test_plain_rename_form_is_applied(self):
        delta = "## RENAMED Requirements\n- FROM: Place order\n- TO: Submit order\n"
        root = self.tree(delta=delta)
        specs.archive(root, "2026-01-02-change")
        self.assertEqual([r.name for r in specs.parse_spec((root / CAP).read_text()).requirements], ["Submit order"])

    def test_unparsable_rename_line_is_error(self):
        delta = "## RENAMED Requirements\n- FROM: Place order\n- INTO: Submit order\n"
        found = messages(errors(specs.check(self.tree(delta=delta))))
        self.assertIn("INTO", found)
        self.assertIn("no matching TO", found)

    def test_rename_then_modify_new_name_passes_and_archives(self):
        delta = ("## MODIFIED Requirements\n### Requirement: Submit order\nThe system SHALL submit an order.\n\n"
                 "#### Scenario: Valid order\n- **WHEN** a valid order is submitted\n- **THEN** it is stored\n\n"
                 "## RENAMED Requirements\n- FROM: Place order\n- TO: Submit order\n")
        root = self.tree(delta=delta)
        self.assertEqual(errors(specs.check(root)), [])
        specs.archive(root, "2026-01-02-change")
        reqs = specs.parse_spec((root / CAP).read_text()).requirements
        self.assertEqual([r.name for r in reqs], ["Submit order"])
        self.assertIn("submit an order", reqs[0].body)

    # I5 — slugs must be unique across the capability after the delta applies
    def test_scenario_slug_clash_with_existing_capability_is_error(self):
        delta = ADD_CANCEL_DELTA.replace("Scenario: Cancel pending", "Scenario: Valid order!")
        self.assertIn("duplicate scenario slug", messages(errors(specs.check(self.tree(delta=delta)))))

    # I6 — deltas that do nothing must fail
    def test_empty_delta_is_error(self):
        self.assertIn("no operations", messages(errors(specs.check(self.tree(delta="\n")))))

    def test_misspelled_requirement_heading_is_error(self):
        delta = ADD_CANCEL_DELTA.replace("### Requirement: Cancel order", "### Requirements: Cancel order")
        self.assertIn("### Requirements: Cancel order", messages(errors(specs.check(self.tree(delta=delta)))))

    # I7 — a new capability can be pinned
    def test_new_capability_pin_passes_while_absent_and_fails_once_it_exists(self):
        root = self.tree()
        git_repo(root)
        new_cap = "docs/specs/capabilities/billing/spec.md"
        write_tree(root, {PLAN: plan_text("new", paths=(new_cap,))})
        self.assertEqual(errors(specs.pins(root, Path(PLAN))), [])
        write_tree(root, {new_cap: VALID_CAPABILITY})
        self.assertIn("already exists", messages(errors(specs.pins(root, Path(PLAN)))))



NEW_SCENARIO_REQUIREMENT = textwrap.dedent("""\

    ### Requirement: Cancel order
    The system SHALL cancel pending orders.

    #### Scenario: Cancel pending
    - **WHEN** a pending order is cancelled
    - **THEN** its status is cancelled
    """)


class CoverageSinceTests(TempDirTest):
    def base(self):
        root = self.tree()
        git_repo(root)
        return root

    def test_since_requires_tests_for_added_scenarios(self):
        root = self.base()
        (root / CAP).write_text(VALID_CAPABILITY + NEW_SCENARIO_REQUIREMENT)
        found = messages(errors(specs.coverage(root, None, since="HEAD")))
        self.assertIn("spec:orders/cancel-pending", found)
        self.assertNotIn("spec:orders/valid-order", found)

    def test_since_counts_modified_scenario_text(self):
        root = self.base()
        (root / CAP).write_text(VALID_CAPABILITY.replace("a valid order is submitted", "a valid order is posted"))
        self.assertIn("spec:orders/valid-order", messages(errors(specs.coverage(root, None, since="HEAD"))))

    def test_since_new_capability_counts_all_scenarios(self):
        root = self.base()
        write_tree(root, {"docs/specs/capabilities/billing/spec.md": VALID_CAPABILITY.replace("orders", "billing")})
        self.assertIn("spec:billing/valid-order", messages(errors(specs.coverage(root, None, since="HEAD"))))

    def test_since_passes_when_tagged(self):
        root = self.base()
        (root / CAP).write_text(VALID_CAPABILITY + NEW_SCENARIO_REQUIREMENT)
        write_tree(root, {"server/src/test/java/CancelTest.java": JAVA_TEST})
        self.assertEqual(errors(specs.coverage(root, None, since="HEAD")), [])

    def test_since_unknown_ref_is_error(self):
        root = self.base()
        self.assertIn("unknown ref", messages(errors(specs.coverage(root, None, since="no-such-ref"))))

    def test_cli_coverage_since(self):
        root = self.base()
        (root / CAP).write_text(VALID_CAPABILITY + NEW_SCENARIO_REQUIREMENT)
        self.assertEqual(run_cli("--root", str(root), "coverage", "--since", "HEAD")[0], 1)
        write_tree(root, {"server/src/test/java/CancelTest.java": JAVA_TEST})
        self.assertEqual(run_cli("--root", str(root), "coverage", "--since", "HEAD")[0], 0)

    def test_cli_requires_change_or_since(self):
        root = self.base()
        self.assertEqual(run_cli("--root", str(root), "coverage")[0], 2)


if __name__ == "__main__":
    unittest.main()
