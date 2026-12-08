import XCTest

/// Launch, end to end in the built app: signed out, the sign-in screen; signed in (a session kept from an earlier
/// run), Home with the server status or (no server running) the offline state. Sign-in itself is `SignInTests`.
final class HomeUITests: XCTestCase {
    override func setUp() {
        continueAfterFailure = false
    }

    @MainActor
    func testLaunch_showsSignInOrHomeAndIsAccessible() throws {
        let app = XCUIApplication()
        app.launch()

        let screen = app.descendants(matching: .any)
            .matching(NSPredicate(format: "identifier IN %@", ["home.status", "home.error", "signin.button"]))
            .firstMatch
        XCTAssertTrue(screen.waitForExistence(timeout: 20), app.debugDescription)
        try app.performAccessibilityAudit()
    }
}
