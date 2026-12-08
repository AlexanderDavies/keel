import Foundation
import {{AppName}}FoundationUtilities

/// Holds the current access token and refreshes it single-flight: however many callers find it expiring at once,
/// one refresh runs and every caller gets its result.
public actor TokenCache {
    private let clock: any {{AppName}}FoundationUtilities.Clock
    private var current: AccessToken?
    private var refreshing: Task<AccessToken, any Error>?

    public init(clock: any {{AppName}}FoundationUtilities.Clock = SystemClock(), token: AccessToken? = nil) {
        self.clock = clock
        current = token
    }

    /// The current token when it is not expiring; otherwise the result of one shared call to `refresh`.
    public func validToken(refresh: @escaping @Sendable () async throws -> AccessToken) async throws -> AccessToken {
        if let current, !current.isExpiring(at: clock.now()) {
            return current
        }
        if let refreshing {
            return try await refreshing.value
        }
        let task = Task { try await refresh() }
        refreshing = task
        do {
            let token = try await task.value
            if refreshing == task {  // not cleared (signed out) while refreshing
                current = token
                refreshing = nil
            }
            return token
        } catch {
            if refreshing == task {
                refreshing = nil
            }
            throw error
        }
    }

    /// Replaces the current token, e.g. after sign-in.
    public func store(_ token: AccessToken) {
        current = token
    }

    /// Forgets the token and abandons a refresh in flight, e.g. on sign-out.
    public func clear() {
        current = nil
        refreshing?.cancel()
        refreshing = nil
    }
}
