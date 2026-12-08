import Foundation
import OrdersFoundationDiagnostics
import OrdersFoundationUtilities

/// The identity server's side of sign-in. The app's is AppAuth against Keycloak (`AppAuthService.swift`).
public protocol IdentityProvider: Sendable {
    /// Authorization Code + PKCE on the server's hosted page. Throws `AuthError.cancelled` when the user closes it.
    func authorize() async throws -> SessionTokens
    /// New tokens for `refreshToken`. Throws `AuthError.signedOut` when the server rejects it (the session ended) and
    /// the transport's error (a `URLError`) when it could not be reached.
    func refresh(refreshToken: String) async throws -> SessionTokens
    /// Revokes `refreshToken` at the server, best effort, without waiting.
    func revoke(refreshToken: String)
}

/// The session (guide §9): signed out → signing in on the hosted page → signed in, refreshed in the background
/// (single-flight, through `TokenCache`) → signed out. Tokens live in `KeychainTokenStore`; signing out (or the server
/// ending the session) wipes them, then runs `onSignOut`, where the app wipes the user's local data (§6.6).
public actor SessionAuthService: AuthService, BearerTokenSource {
    private let provider: any IdentityProvider
    private let store: KeychainTokenStore
    private let cache: TokenCache
    private let onSignOut: @Sendable () async -> Void
    private let log = Log.logger(category: "auth")
    /// Bumped on sign-out: a refresh that finishes in a later generation is not saved.
    private var generation = 0

    public init(
        provider: any IdentityProvider,
        store: KeychainTokenStore,
        clock: any OrdersFoundationUtilities.Clock = SystemClock(),
        onSignOut: @escaping @Sendable () async -> Void
    ) {
        self.provider = provider
        self.store = store
        self.onSignOut = onSignOut
        cache = TokenCache(clock: clock, token: (try? store.load())?.access)
    }

    public var isSignedIn: Bool {
        session() != nil
    }

    public func accessToken() async throws -> String {
        guard session() != nil else { throw AuthError.signedOut }
        return try await cache.validToken { try await self.refreshed() }.value
    }

    public func accessToken(replacing rejected: String) async throws -> String {
        await cache.invalidate(rejected)
        return try await accessToken()
    }

    public func signIn() async throws {
        let tokens = try await provider.authorize()
        generation += 1
        try store.save(tokens)
        await cache.store(tokens.access)
    }

    public func signOut() async {
        generation += 1
        let refreshToken = session()?.refreshToken
        await cache.clear()
        do {
            try store.clear()
        } catch {
            log.error("session delete failed: \(String(describing: type(of: error)), privacy: .public)")
        }
        await onSignOut()
        if let refreshToken {
            provider.revoke(refreshToken: refreshToken)
        }
    }

    /// One refresh (`TokenCache` runs at most one at a time). A rejected refresh token ends the session.
    private func refreshed() async throws -> AccessToken {
        let generation = generation
        guard let refreshToken = session()?.refreshToken else { throw AuthError.signedOut }
        let tokens: SessionTokens
        do {
            tokens = try await provider.refresh(refreshToken: refreshToken)
        } catch AuthError.signedOut {
            if generation == self.generation {
                log.info("session ended by the identity server")
                await signOut()
            }
            throw AuthError.signedOut
        }
        guard generation == self.generation else { throw AuthError.signedOut }
        let saved = SessionTokens(
            accessToken: tokens.accessToken,
            expiresAt: tokens.expiresAt,
            refreshToken: tokens.refreshToken ?? refreshToken
        )
        try store.save(saved)
        return saved.access
    }

    /// The stored session; an unreadable one counts as signed out (logged, never its content).
    private func session() -> SessionTokens? {
        do {
            return try store.load()
        } catch {
            log.error("session read failed: \(String(describing: type(of: error)), privacy: .public)")
            return nil
        }
    }
}
