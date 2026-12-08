import Foundation
import OrdersFoundationStorage
import Testing
@testable import OrdersFoundationAuth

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

    @Test func tokens_access_isTheAccessTokenAndExpiry() {
        #expect(Self.tokens.access == AccessToken(value: "access", expiresAt: Date(timeIntervalSince1970: 1_000)))
    }
}
