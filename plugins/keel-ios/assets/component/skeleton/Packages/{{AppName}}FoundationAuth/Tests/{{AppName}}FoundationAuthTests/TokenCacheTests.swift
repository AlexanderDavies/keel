import Foundation
import Testing
import {{AppName}}FoundationUtilities
@testable import {{AppName}}FoundationAuth

struct TokenCacheTests {
    struct RefreshFailed: Error {}

    /// Counts refreshes; each one suspends a few times so concurrent callers pile up behind it.
    actor Refresher {
        private(set) var count = 0
        let expiresAt: Date

        init(expiresAt: Date) {
            self.expiresAt = expiresAt
        }

        func refresh() async throws -> AccessToken {
            count += 1
            for _ in 0..<5 {
                await Task.yield()
            }
            return AccessToken(value: "token-\(count)", expiresAt: expiresAt)
        }
    }

    static let now = Date(timeIntervalSince1970: 1_000_000)
    static let clock = FixedClock(now)

    @Test func tenConcurrentCallers_validToken_refreshOnce() async throws {
        let cache = TokenCache(clock: Self.clock)
        let refresher = Refresher(expiresAt: Self.now.addingTimeInterval(300))

        let tokens = try await withThrowingTaskGroup(of: AccessToken.self) { group in
            for _ in 0..<10 {
                group.addTask { try await cache.validToken { try await refresher.refresh() } }
            }
            return try await group.reduce(into: []) { $0.append($1) }
        }

        #expect(tokens.count == 10)
        #expect(Set(tokens.map(\.value)) == ["token-1"])
        #expect(await refresher.count == 1)
    }

    @Test func freshToken_validToken_doesNotRefresh() async throws {
        let fresh = AccessToken(value: "fresh", expiresAt: Self.now.addingTimeInterval(120))
        let cache = TokenCache(clock: Self.clock, token: fresh)
        let refresher = Refresher(expiresAt: Self.now.addingTimeInterval(300))

        let token = try await cache.validToken { try await refresher.refresh() }

        #expect(token == fresh)
        #expect(await refresher.count == 0)
    }

    @Test func expiringToken_validToken_refreshesAndKeepsTheNewOne() async throws {
        let cache = TokenCache(clock: Self.clock, token: AccessToken(value: "old", expiresAt: Self.now.addingTimeInterval(10)))
        let refresher = Refresher(expiresAt: Self.now.addingTimeInterval(300))

        let first = try await cache.validToken { try await refresher.refresh() }
        let second = try await cache.validToken { try await refresher.refresh() }

        #expect(first.value == "token-1")
        #expect(second == first)
        #expect(await refresher.count == 1)
    }

    @Test func failedRefresh_validToken_throwsAndTheNextCallRetries() async throws {
        let cache = TokenCache(clock: Self.clock)
        let refresher = Refresher(expiresAt: Self.now.addingTimeInterval(300))

        await #expect(throws: RefreshFailed.self) {
            try await cache.validToken { throw RefreshFailed() }
        }
        let token = try await cache.validToken { try await refresher.refresh() }

        #expect(token.value == "token-1")
    }

    @Test func storedToken_isReturnedUntilCleared() async throws {
        let cache = TokenCache(clock: Self.clock)
        let stored = AccessToken(value: "signed-in", expiresAt: Self.now.addingTimeInterval(600))
        let refresher = Refresher(expiresAt: Self.now.addingTimeInterval(300))

        await cache.store(stored)
        #expect(try await cache.validToken { try await refresher.refresh() } == stored)
        await cache.clear()
        #expect(try await cache.validToken { try await refresher.refresh() }.value == "token-1")
    }

    @Test func clearedWhileRefreshing_doesNotKeepTheToken() async throws {
        let cache = TokenCache(clock: Self.clock)
        let refresher = Refresher(expiresAt: Self.now.addingTimeInterval(300))
        let (started, signal) = AsyncStream.makeStream(of: Void.self)
        let (release, gate) = AsyncStream.makeStream(of: Void.self)

        let pending = Task {
            try await cache.validToken {
                signal.yield()
                for await _ in release { break }
                return AccessToken(value: "late", expiresAt: Self.now.addingTimeInterval(300))
            }
        }
        for await _ in started { break }
        await cache.clear()
        gate.yield()
        _ = try? await pending.value

        #expect(try await cache.validToken { try await refresher.refresh() }.value == "token-1")
    }

    @Test func clearedWhileRefreshing_throwsSignedOutToEveryWaiter() async throws {
        let cache = TokenCache(clock: Self.clock)
        let (started, signal) = AsyncStream.makeStream(of: Void.self)
        let (release, gate) = AsyncStream.makeStream(of: Void.self)
        let refresh: @Sendable () async throws -> AccessToken = {
            signal.yield()
            for await _ in release { break }
            return AccessToken(value: "pre-sign-out", expiresAt: Self.now.addingTimeInterval(300))
        }

        let owner = Task { try await cache.validToken(refresh: refresh) }
        for await _ in started { break }
        // The joiner finds the refresh in flight and waits for it (were it late, its own refresh would fail instead).
        let joiner = Task { try await cache.validToken { throw RefreshFailed() } }
        for _ in 0..<20 {
            await Task.yield()
        }
        await cache.clear()
        gate.yield()

        await #expect(throws: AuthError.signedOut) { try await owner.value }
        await #expect(throws: AuthError.signedOut) { try await joiner.value }
    }

    @Test func invalidatedToken_validToken_refreshesOnceForEveryCaller() async throws {
        let rejected = AccessToken(value: "rejected", expiresAt: Self.now.addingTimeInterval(600))
        let cache = TokenCache(clock: Self.clock, token: rejected)
        let refresher = Refresher(expiresAt: Self.now.addingTimeInterval(300))

        await cache.invalidate("rejected")
        await cache.invalidate("rejected")
        let tokens = try await withThrowingTaskGroup(of: AccessToken.self) { group in
            for _ in 0..<5 {
                group.addTask { try await cache.validToken { try await refresher.refresh() } }
            }
            return try await group.reduce(into: []) { $0.append($1) }
        }

        #expect(Set(tokens.map(\.value)) == ["token-1"])
        #expect(await refresher.count == 1)
    }

    @Test func otherToken_invalidate_keepsTheCurrentOne() async throws {
        let fresh = AccessToken(value: "fresh", expiresAt: Self.now.addingTimeInterval(600))
        let cache = TokenCache(clock: Self.clock, token: fresh)
        let refresher = Refresher(expiresAt: Self.now.addingTimeInterval(300))

        await cache.invalidate("older")

        #expect(try await cache.validToken { try await refresher.refresh() } == fresh)
        #expect(await refresher.count == 0)
    }

    @Test func expiry_isExpiring_usesTheLeeway() {
        let token = AccessToken(value: "t", expiresAt: Self.now.addingTimeInterval(30))

        #expect(token.isExpiring(at: Self.now))
        #expect(!token.isExpiring(at: Self.now, leeway: 10))
        #expect(token.isExpiring(at: Self.now.addingTimeInterval(31), leeway: 0))
    }
}
