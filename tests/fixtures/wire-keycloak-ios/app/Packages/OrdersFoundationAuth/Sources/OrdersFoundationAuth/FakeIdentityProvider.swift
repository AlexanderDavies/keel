import Foundation
import os

/// An `IdentityProvider` for tests and previews: `authorize` and `refresh` answer from their scripts in order (with a
/// script used up, `URLError(.resourceUnavailable)`); refreshes and revocations are recorded. With `holdRefresh`, each
/// refresh waits for `releaseRefresh()` after `refreshStarted()` returns.
public final class FakeIdentityProvider: IdentityProvider {
    private struct State {
        var authorize: [Result<SessionTokens, any Error>]
        var refresh: [Result<SessionTokens, any Error>]
        var authorizeCount = 0
        var refreshes: [String] = []
        var revoked: [String] = []
    }

    private let state: OSAllocatedUnfairLock<State>
    private let holdRefresh: Bool
    private let started = AsyncStream.makeStream(of: Void.self)
    private let released = AsyncStream.makeStream(of: Void.self)

    public init(
        authorize: [Result<SessionTokens, any Error>] = [],
        refresh: [Result<SessionTokens, any Error>] = [],
        holdRefresh: Bool = false
    ) {
        state = OSAllocatedUnfairLock(uncheckedState: State(authorize: authorize, refresh: refresh))
        self.holdRefresh = holdRefresh
    }

    /// How many times the hosted page was asked for.
    public var authorizeCount: Int {
        state.withLock { $0.authorizeCount }
    }

    /// The refresh tokens sent, in order.
    public var refreshes: [String] {
        state.withLock { $0.refreshes }
    }

    /// The refresh tokens revoked, in order.
    public var revoked: [String] {
        state.withLock { $0.revoked }
    }

    /// Returns once a held refresh has started.
    public func refreshStarted() async {
        for await _ in started.stream {
            break
        }
    }

    /// Lets a held refresh finish.
    public func releaseRefresh() {
        released.continuation.yield()
    }

    public func authorize() async throws -> SessionTokens {
        try state.withLockUnchecked { state in
            state.authorizeCount += 1
            return Self.next(&state.authorize)
        }.get()
    }

    public func refresh(refreshToken: String) async throws -> SessionTokens {
        let result = state.withLockUnchecked { state in
            state.refreshes.append(refreshToken)
            return Self.next(&state.refresh)
        }
        if holdRefresh {
            started.continuation.yield()
            for await _ in released.stream {
                break
            }
        }
        return try result.get()
    }

    public func revoke(refreshToken: String) {
        state.withLock { $0.revoked.append(refreshToken) }
    }

    private static func next(_ script: inout [Result<SessionTokens, any Error>]) -> Result<SessionTokens, any Error> {
        script.isEmpty ? .failure(URLError(.resourceUnavailable)) : script.removeFirst()
    }
}
