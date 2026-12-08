import Foundation

/// Retries an idempotent request (GET, HEAD, OPTIONS, PUT, DELETE) on a transient failure: at most `maxAttempts`
/// attempts, exponential backoff with jitter between them. Anything else fails on the first attempt; a write is
/// retried only once it carries an idempotency key or client id, as a PUT.
public struct RetryPolicy: Sendable {
    public static let idempotentMethods: Set<String> = ["GET", "HEAD", "OPTIONS", "PUT", "DELETE"]

    public let maxAttempts: Int
    public let baseDelay: Duration
    private let jitter: @Sendable () -> Double
    private let sleep: @Sendable (Duration) async throws -> Void

    /// `jitter` returns a factor in 0...1; `sleep` waits (tests pass one that records instead).
    public init(
        maxAttempts: Int = 3,
        baseDelay: Duration = .milliseconds(250),
        jitter: @escaping @Sendable () -> Double = { Double.random(in: 0...1) },
        sleep: @escaping @Sendable (Duration) async throws -> Void = { try await Task.sleep(for: $0) }
    ) {
        self.maxAttempts = max(1, maxAttempts)
        self.baseDelay = baseDelay
        self.jitter = jitter
        self.sleep = sleep
    }

    /// The wait before retry number `retry` (1 = the first retry): `baseDelay × 2^(retry−1) × (0.5 + jitter)`.
    public func delay(beforeRetry retry: Int) -> Duration {
        baseDelay * (Double(1 << max(0, retry - 1)) * (0.5 + jitter()))
    }

    /// Runs `operation`, retrying it while this policy allows.
    public func run<T>(
        method: String,
        isolation: isolated (any Actor)? = #isolation,
        _ operation: () async throws(APIError) -> T
    ) async throws(APIError) -> T {
        let attempts = Self.idempotentMethods.contains(method.uppercased()) ? maxAttempts : 1
        var attempt = 1
        while true {
            do {
                return try await operation()
            } catch {
                guard attempt < attempts, error.isTransient else { throw error }
                do {
                    try await sleep(delay(beforeRetry: attempt))
                } catch {
                    throw APIError.timeout
                }
                attempt += 1
            }
        }
    }
}
