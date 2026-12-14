import XCTest

/// Sign-in end to end: Keycloak's hosted page as the local test user `dev-user`, then Home loads the server's status
/// (sent without a token: `GET /v1/ping` needs no sign-in). Needs `../dev.sh up` and the server running
/// (`./gradlew bootRun` in ../api); `scripts/coverage.sh` runs it only with KEEL_IOS_SIGNIN_TESTS=1. The page opens in
/// an ephemeral session, so every run sees the form.
final class SignInTests: XCTestCase {
    override func setUp() {
        continueAfterFailure = false
    }

    @MainActor
    func testSignIn_devUser_homeLoadsFromTheServer() throws {
        let app = XCUIApplication()
        app.launch()
        let signIn = app.buttons["signin.button"]
        let signOut = app.buttons["signin.signOut"]

        // A session left by an earlier run is ended first.
        XCTAssertTrue(either(signIn, signOut, timeout: 20), app.debugDescription)
        if signOut.exists {
            signOut.tap()
            XCTAssertTrue(signIn.waitForExistence(timeout: 20), app.debugDescription)
        }
        signIn.tap()

        let username = app.webViews.textFields.firstMatch
        XCTAssertTrue(username.waitForExistence(timeout: 30), app.debugDescription)
        username.tap()
        username.typeText("dev-user")
        let password = app.webViews.secureTextFields.firstMatch
        password.tap()
        password.typeText("dev-local-only")
        app.webViews.buttons["Sign In"].tap()

        // Home's status comes from the server: "The server is up", not the error state.
        let status = app.descendants(matching: .any)["home.status"]
        XCTAssertTrue(status.waitForExistence(timeout: 30), app.debugDescription)
        XCTAssertTrue(status.label.hasPrefix("The server is up"), status.label)
        XCTAssertTrue(signOut.exists)
        try app.performAccessibilityAudit()
    }

    @MainActor
    private func either(_ first: XCUIElement, _ second: XCUIElement, timeout: TimeInterval) -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if first.exists || second.exists {
                return true
            }
            _ = first.waitForExistence(timeout: 0.5)
        }
        return false
    }
}
