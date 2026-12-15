import Foundation
import OrdersFoundationStorage

/// What the identity server issued for the signed-in user. Held only in the Keychain and in memory; never logged.
public struct SessionTokens: Codable, Equatable, Sendable {
    public let accessToken: String
    public let expiresAt: Date
    /// Keycloak rotates it on every refresh (each works once); nil when a response carried none.
    public let refreshToken: String?

    public init(accessToken: String, expiresAt: Date, refreshToken: String?) {
        self.accessToken = accessToken
        self.expiresAt = expiresAt
        self.refreshToken = refreshToken
    }

    var access: AccessToken {
        AccessToken(value: accessToken, expiresAt: expiresAt)
    }
}

/// The session in the Keychain (`KeychainKeyStorage` in the app: this device only, after first unlock), one item
/// under `auth.session`. Never `UserDefaults`, a plist or view state (guide §9.4, §16.1).
public struct KeychainTokenStore: Sendable {
    static let key = "auth.session"
    private let storage: any KeyStorage

    public init(storage: any KeyStorage) {
        self.storage = storage
    }

    public func load() throws -> SessionTokens? {
        guard let data = try storage.get(key: Self.key) else { return nil }
        return try JSONDecoder().decode(SessionTokens.self, from: data)
    }

    public func save(_ tokens: SessionTokens) throws {
        try storage.set(try JSONEncoder().encode(tokens), key: Self.key)
    }

    public func clear() throws {
        try storage.delete(key: Self.key)
    }

    /// The `UserDefaults` key that marks this install as launched. UserDefaults goes with a deleted app; the Keychain
    /// does not, so without it a reinstall would come back signed in as whoever used the app before.
    public static let installedMarker = "auth.installed"

    /// On an install's first launch, forgets any session a previous install left in the Keychain, then marks the
    /// install; later launches keep the session. A refused delete throws and leaves the marker unset, so the next
    /// launch tries again.
    public func forgetPreviousInstall(defaults: UserDefaults) throws {
        guard !defaults.bool(forKey: Self.installedMarker) else { return }
        try clear()
        defaults.set(true, forKey: Self.installedMarker)
    }
}
