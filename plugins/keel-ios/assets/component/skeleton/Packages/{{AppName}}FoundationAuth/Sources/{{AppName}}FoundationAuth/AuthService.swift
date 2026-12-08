import Foundation

/// Sign-in: OIDC Authorization Code + PKCE on the identity provider's hosted page (never a password field in the app).
/// Tokens live in the Keychain; `accessToken()` refreshes at most once at a time; `signOut()` wipes the session.
public protocol AuthService: Sendable {
    var isSignedIn: Bool { get async }
    /// A valid access token, refreshed first when it is about to expire; throws `AuthError.signedOut` without a session.
    func accessToken() async throws -> String
    func signIn() async throws
    func signOut() async
}

public enum AuthError: Error, Equatable, Sendable {
    /// No session, or the identity server ended it: show sign-in.
    case signedOut
    /// The user closed the sign-in page: not a failure, never shown or logged as one.
    case cancelled
}

/// An access token and when it expires.
public struct AccessToken: Equatable, Sendable {
    public let value: String
    public let expiresAt: Date

    public init(value: String, expiresAt: Date) {
        self.value = value
        self.expiresAt = expiresAt
    }

    /// True when the token expires within `leeway` seconds of `now` (or already has).
    public func isExpiring(at now: Date, leeway: TimeInterval = 30) -> Bool {
        expiresAt.timeIntervalSince(now) <= leeway
    }
}
