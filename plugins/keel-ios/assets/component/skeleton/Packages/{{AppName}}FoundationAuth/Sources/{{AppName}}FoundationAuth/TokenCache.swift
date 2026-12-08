import Foundation
import {{AppName}}FoundationUtilities

/// Holds the current access token and refreshes it single-flight: however many callers find it expiring at once,
/// one refresh runs and every caller gets its result.
public actor TokenCache {
    private let clock: any {{AppName}}FoundationUtilities.Clock
    private var current: AccessToken?
    private var refreshing: Task<AccessToken, any Error>?
    /// Bumped by `clear()`: a refresh that finishes in a later generation belongs to a session that has ended.
    private var generation = 0

    public init(clock: any {{AppName}}FoundationUtilities.Clock = SystemClock(), token: AccessToken? = nil) {
        self.clock = clock
        current = token
    }

    /// The current token when it is not expiring; otherwise the result of one shared call to `refresh`. Throws
    /// `AuthError.signedOut` to every caller when `clear()` runs while the refresh is in flight, so a token from the
    /// ended session never reaches a caller.
    public func validToken(refresh: @escaping @Sendable () async throws -> AccessToken) async throws -> AccessToken {
        if let current, !current.isExpiring(at: clock.now()) {
            return current
        }
        let generation = generation
        if let refreshing {
            return try await outcome(of: refreshing, generation: generation)
        }
        let task = Task { try await refresh() }
        refreshing = task
        do {
            let token = try await outcome(of: task, generation: generation)
            current = token
            refreshing = nil
            return token
        } catch {
            if generation == self.generation {
                refreshing = nil
            }
            throw error
        }
    }

    /// The refresh's result, or `AuthError.signedOut` when the cache was cleared since `generation`.
    private func outcome(of task: Task<AccessToken, any Error>, generation: Int) async throws -> AccessToken {
        do {
            let token = try await task.value
            guard generation == self.generation else { throw AuthError.signedOut }
            return token
        } catch {
            guard generation == self.generation else { throw AuthError.signedOut }
            throw error
        }
    }

    /// Replaces the current token, e.g. after sign-in.
    public func store(_ token: AccessToken) {
        current = token
    }

    /// Forgets `value` if it is the current token, e.g. after the server answered 401 to it: the next `validToken`
    /// refreshes. A token already replaced is left alone, so concurrent 401s for one token cause one refresh.
    public func invalidate(_ value: String) {
        if current?.value == value {
            current = nil
        }
    }

    /// Forgets the token and abandons a refresh in flight, e.g. on sign-out.
    public func clear() {
        generation += 1
        current = nil
        refreshing?.cancel()
        refreshing = nil
    }
}
