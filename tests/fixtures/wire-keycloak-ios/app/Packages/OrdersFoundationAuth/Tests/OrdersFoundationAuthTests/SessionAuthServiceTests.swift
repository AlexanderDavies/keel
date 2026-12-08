import Foundation
import OrdersFoundationStorage
import OrdersFoundationUtilities
import Testing
@testable import OrdersFoundationAuth

struct SessionAuthServiceTests {
    struct Broken: Error {}

    /// Counts the sign-out hook's calls (the app wipes user data there).
    actor Wipes {
        private(set) var count = 0

        func record() {
            count += 1
        }
    }

    static let now = Date(timeIntervalSince1970: 2_000_000)
    static let fresh = SessionTokens(accessToken: "access-1", expiresAt: now.addingTimeInterval(300), refreshToken: "refresh-1")
    static let expiring = SessionTokens(accessToken: "access-old", expiresAt: now.addingTimeInterval(5), refreshToken: "refresh-old")
    static let renewed = SessionTokens(accessToken: "access-2", expiresAt: now.addingTimeInterval(300), refreshToken: "refresh-2")

    struct Subject {
        let auth: SessionAuthService
        let provider: FakeIdentityProvider
        let store: KeychainTokenStore
        let wipes: Wipes
    }

    func make(stored: SessionTokens? = nil, provider: FakeIdentityProvider = FakeIdentityProvider()) throws -> Subject {
        let store = KeychainTokenStore(storage: InMemoryKeyStorage())
        if let stored {
            try store.save(stored)
        }
        let wipes = Wipes()
        let auth = SessionAuthService(provider: provider, store: store, clock: FixedClock(Self.now)) {
            await wipes.record()
        }
        return Subject(auth: auth, provider: provider, store: store, wipes: wipes)
    }

    @Test func nothingStored_isSignedOutAndHasNoToken() async throws {
        let subject = try make()

        #expect(await !subject.auth.isSignedIn)
        await #expect(throws: AuthError.signedOut) { try await subject.auth.accessToken() }
        #expect(subject.provider.refreshes == [])
    }

    @Test func signIn_savesTheSessionInTheStore() async throws {
        let subject = try make(provider: FakeIdentityProvider(authorize: [.success(Self.fresh)]))

        try await subject.auth.signIn()

        #expect(await subject.auth.isSignedIn)
        #expect(try subject.store.load() == Self.fresh)
        #expect(try await subject.auth.accessToken() == "access-1")
        #expect(subject.provider.refreshes == [])
    }

    @Test func pageClosed_signIn_staysSignedOut() async throws {
        let subject = try make(provider: FakeIdentityProvider(authorize: [.failure(AuthError.cancelled)]))

        await #expect(throws: AuthError.cancelled) { try await subject.auth.signIn() }

        #expect(await !subject.auth.isSignedIn)
        #expect(try subject.store.load() == nil)
    }

    @Test func storedSession_afterRelaunch_isSignedInWithoutRefreshing() async throws {
        let subject = try make(stored: Self.fresh)

        #expect(await subject.auth.isSignedIn)
        #expect(try await subject.auth.accessToken() == "access-1")
        #expect(subject.provider.refreshes == [])
    }

    @Test func expiringToken_concurrentCallers_refreshOnceAndSaveTheRotatedToken() async throws {
        let subject = try make(stored: Self.expiring, provider: FakeIdentityProvider(refresh: [.success(Self.renewed)]))

        let tokens = try await withThrowingTaskGroup(of: String.self) { group in
            for _ in 0..<8 {
                group.addTask { try await subject.auth.accessToken() }
            }
            return try await group.reduce(into: []) { $0.append($1) }
        }

        #expect(Set(tokens) == ["access-2"])
        #expect(subject.provider.refreshes == ["refresh-old"])
        #expect(try subject.store.load() == Self.renewed)
    }

    @Test func refreshWithoutANewRefreshToken_keepsTheOldOne() async throws {
        let rotatedAccessOnly = SessionTokens(accessToken: "access-2", expiresAt: Self.now.addingTimeInterval(300), refreshToken: nil)
        let subject = try make(stored: Self.expiring, provider: FakeIdentityProvider(refresh: [.success(rotatedAccessOnly)]))

        #expect(try await subject.auth.accessToken() == "access-2")

        #expect(try subject.store.load()?.refreshToken == "refresh-old")
    }

    @Test func rejectedRefresh_endsTheSession() async throws {
        let subject = try make(stored: Self.expiring, provider: FakeIdentityProvider(refresh: [.failure(AuthError.signedOut)]))

        await #expect(throws: AuthError.signedOut) { try await subject.auth.accessToken() }

        #expect(await !subject.auth.isSignedIn)
        #expect(try subject.store.load() == nil)
        #expect(await subject.wipes.count == 1)
    }

    @Test func offlineRefresh_keepsTheSessionAndRetriesNextTime() async throws {
        let provider = FakeIdentityProvider(refresh: [.failure(URLError(.notConnectedToInternet)), .success(Self.renewed)])
        let subject = try make(stored: Self.expiring, provider: provider)

        await #expect(throws: URLError.self) { try await subject.auth.accessToken() }
        #expect(await subject.auth.isSignedIn)
        #expect(try await subject.auth.accessToken() == "access-2")
        #expect(await subject.wipes.count == 0)
    }

    @Test func rejectedToken_accessTokenReplacing_refreshesOnce() async throws {
        let subject = try make(stored: Self.fresh, provider: FakeIdentityProvider(refresh: [.success(Self.renewed)]))

        let first = try await subject.auth.accessToken(replacing: "access-1")
        let second = try await subject.auth.accessToken(replacing: "access-1")   // a late 401 for the same token

        #expect([first, second] == ["access-2", "access-2"])
        #expect(subject.provider.refreshes == ["refresh-1"])
    }

    @Test func signOut_wipesTokensAndUserDataAndRevokes() async throws {
        let subject = try make(stored: Self.fresh)

        await subject.auth.signOut()

        #expect(await !subject.auth.isSignedIn)
        #expect(try subject.store.load() == nil)
        #expect(await subject.wipes.count == 1)
        #expect(subject.provider.revoked == ["refresh-1"])
        await #expect(throws: AuthError.signedOut) { try await subject.auth.accessToken() }
    }

    @Test func signOutDuringRefresh_neitherKeepsNorSavesTheLateToken() async throws {
        let provider = FakeIdentityProvider(refresh: [.success(Self.renewed)], holdRefresh: true)
        let subject = try make(stored: Self.expiring, provider: provider)

        let pending = Task { try await subject.auth.accessToken() }
        await provider.refreshStarted()
        await subject.auth.signOut()
        provider.releaseRefresh()

        await #expect(throws: AuthError.signedOut) { try await pending.value }
        #expect(try subject.store.load() == nil)
        #expect(await !subject.auth.isSignedIn)
    }

    @Test func unreadableStore_isSignedOut() async throws {
        let storage = InMemoryKeyStorage([KeychainTokenStore.key: Data("not json".utf8)])
        let auth = SessionAuthService(provider: FakeIdentityProvider(), store: KeychainTokenStore(storage: storage)) {}

        #expect(await !auth.isSignedIn)
    }

    @Test func unsavableSession_signIn_throws() async throws {
        let store = KeychainTokenStore(storage: FailingKeyStorage())
        let auth = SessionAuthService(provider: FakeIdentityProvider(authorize: [.success(Self.fresh)]), store: store) {}

        await #expect(throws: FailingKeyStorage.Failure.self) { try await auth.signIn() }
        await auth.signOut()   // a failing delete is logged, never thrown
        #expect(await !auth.isSignedIn)
    }
}

/// A `KeyStorage` whose every call fails, like a locked Keychain.
struct FailingKeyStorage: KeyStorage {
    struct Failure: Error {}

    func get(key: String) throws -> Data? {
        throw Failure()
    }

    func set(_ value: Data, key: String) throws {
        throw Failure()
    }

    func delete(key: String) throws {
        throw Failure()
    }
}
