import Foundation
import OrdersFoundationStorage
import Testing
@testable import OrdersFoundationAuth

struct DeleteRefused: Error {}

/// Key storage whose deletes always fail, as a locked or broken Keychain might.
struct UndeletableStorage: KeyStorage {
    let inner = InMemoryKeyStorage()
    func get(key: String) throws -> Data? { try inner.get(key: key) }
    func set(_ value: Data, key: String) throws { try inner.set(value, key: key) }
    func delete(key: String) throws { throw DeleteRefused() }
}

struct KeychainTokenStoreTests {
    static let tokens = SessionTokens(
        accessToken: "access", expiresAt: Date(timeIntervalSince1970: 1_000), refreshToken: "refresh"
    )

    @Test func saved_load_roundTripsUnderOneKey() throws {
        let storage = InMemoryKeyStorage()
        let store = KeychainTokenStore(storage: storage)

        try store.save(Self.tokens)

        #expect(try store.load() == Self.tokens)
        #expect(try storage.get(key: "auth.session") != nil)
    }

    @Test func cleared_load_isNil() throws {
        let store = KeychainTokenStore(storage: InMemoryKeyStorage())
        try store.save(Self.tokens)

        try store.clear()

        #expect(try store.load() == nil)
        try store.clear()   // already empty: fine
    }

    @Test func corruptItem_load_throws() {
        let store = KeychainTokenStore(storage: InMemoryKeyStorage(["auth.session": Data("{".utf8)]))

        #expect(throws: DecodingError.self) { try store.load() }
    }

    /// A throwaway `UserDefaults` suite: a fresh install has none of the app's keys.
    static func freshDefaults() -> UserDefaults {
        let name = "test.\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: name) ?? .standard
        defaults.removePersistentDomain(forName: name)
        return defaults
    }

    /// The Keychain outlives a deleted app; UserDefaults does not. A reinstall starts signed out.
    @Test func firstLaunch_forgetPreviousInstall_clearsTheSessionAndMarksTheInstall() throws {
        let store = KeychainTokenStore(storage: InMemoryKeyStorage())
        try store.save(Self.tokens)
        let defaults = Self.freshDefaults()

        try store.forgetPreviousInstall(defaults: defaults)

        #expect(try store.load() == nil)
        #expect(defaults.bool(forKey: KeychainTokenStore.installedMarker))
    }

    @Test func laterLaunch_forgetPreviousInstall_keepsTheSession() throws {
        let store = KeychainTokenStore(storage: InMemoryKeyStorage())
        let defaults = Self.freshDefaults()
        try store.forgetPreviousInstall(defaults: defaults)
        try store.save(Self.tokens)

        try store.forgetPreviousInstall(defaults: defaults)

        #expect(try store.load() == Self.tokens)
    }

    @Test func refusedDelete_forgetPreviousInstall_throwsAndTriesAgainNextLaunch() throws {
        let store = KeychainTokenStore(storage: UndeletableStorage())
        let defaults = Self.freshDefaults()

        #expect(throws: DeleteRefused.self) { try store.forgetPreviousInstall(defaults: defaults) }

        #expect(!defaults.bool(forKey: KeychainTokenStore.installedMarker))
    }

    @Test func tokens_access_isTheAccessTokenAndExpiry() {
        #expect(Self.tokens.access == AccessToken(value: "access", expiresAt: Date(timeIntervalSince1970: 1_000)))
    }
}
