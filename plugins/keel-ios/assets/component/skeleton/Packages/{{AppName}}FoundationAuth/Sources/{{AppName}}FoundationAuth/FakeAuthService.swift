import Foundation

/// An `AuthService` for tests and previews: signed in or out as told, with a fixed token and scripted failures.
public actor FakeAuthService: AuthService {
    public private(set) var signInCount = 0
    public private(set) var tokenRequests = 0
    private var signedIn: Bool
    private let token: String
    private var nextError: (any Error)?

    public init(signedIn: Bool = true, token: String = "fake-access-token") {
        self.signedIn = signedIn
        self.token = token
    }

    public var isSignedIn: Bool {
        signedIn
    }

    /// The next `accessToken()` or `signIn()` throws `error`.
    public func failNext(with error: any Error) {
        nextError = error
    }

    public func accessToken() async throws -> String {
        tokenRequests += 1
        try throwScriptedError()
        guard signedIn else { throw AuthError.signedOut }
        return token
    }

    public func signIn() async throws {
        signInCount += 1
        try throwScriptedError()
        signedIn = true
    }

    public func signOut() async {
        signedIn = false
    }

    private func throwScriptedError() throws {
        if let error = nextError {
            nextError = nil
            throw error
        }
    }
}
