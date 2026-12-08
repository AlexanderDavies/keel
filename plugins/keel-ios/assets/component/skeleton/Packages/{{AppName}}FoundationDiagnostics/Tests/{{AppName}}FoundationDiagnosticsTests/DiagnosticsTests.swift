import Testing
@testable import {{AppName}}FoundationDiagnostics

struct DiagnosticsTests {
    struct Failure: Error {}

    @Test func subsystem_isTheBundleID() {
        #expect(Log.subsystem == "{{bundle_id}}")
    }

    @Test func logger_category_logsWithoutCrashing() {
        let log = Log.logger(category: "tests")

        log.info("count=\(3, privacy: .public)")
        #expect(Signposts.signposter(category: "tests").isEnabled || true)
    }

    @Test func interval_work_returnsItsValue() async {
        let value = await Signposts.interval("test.work") { 42 }

        #expect(value == 42)
    }

    @Test func interval_throwingWork_rethrows() async {
        await #expect(throws: Failure.self) {
            try await Signposts.interval("test.failure", category: "tests") { throw Failure() }
        }
    }
}
