import XCTest

/// Home, end to end in the built app: launch shows the server status, or (no server running) the offline state.
final class HomeUITests: XCTestCase {
    override func setUp() {
        continueAfterFailure = false
    }

    @MainActor
    func testLaunch_home_showsStatusOrOfflineAndIsAccessible() throws {
        let app = XCUIApplication()
        app.launch()

        let home = app.descendants(matching: .any)
            .matching(NSPredicate(format: "identifier IN %@", ["home.status", "home.error"]))
            .firstMatch
        XCTAssertTrue(home.waitForExistence(timeout: 20), app.debugDescription)
        try app.performAccessibilityAudit()
    }
}
