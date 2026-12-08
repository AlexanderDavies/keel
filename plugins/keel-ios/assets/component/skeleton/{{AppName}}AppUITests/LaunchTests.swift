import XCTest

/// Placeholder launch test; the Home feature's UI tests replace it.
final class LaunchTests: XCTestCase {
    override func setUp() {
        continueAfterFailure = false
    }

    @MainActor
    func testLaunch_rootScreen_isVisibleAndAccessible() throws {
        let app = XCUIApplication()
        app.launch()

        XCTAssertTrue(app.staticTexts["root.placeholder"].waitForExistence(timeout: 10))
        try app.performAccessibilityAudit()
    }
}
