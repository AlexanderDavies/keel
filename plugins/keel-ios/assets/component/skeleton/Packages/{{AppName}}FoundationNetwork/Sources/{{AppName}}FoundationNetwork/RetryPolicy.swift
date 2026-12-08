import Foundation

/// Retries an idempotent request (GET, HEAD, OPTIONS, PUT, DELETE) on a transient failure: at most `maxAttempts`
/// attempts, exponential backoff with jitter between them, or the server's `Retry-After` on a 429 (up to
/// `maxRetryAfter`; a longer one fails at once). Anything else fails on the first attempt; a write is retried only
/// once it carries an idempotency key or client id, as a PUT. Cancellation ends it with `APIError.cancelled`.
public struct RetryPolicy: Sendable {
    public static let idempotentMethods: Set<String> = ["GET", "HEAD", "OPTIONS", "PUT", "DELETE"]

    public let maxAttempts: Int
    public let baseDelay: Duration
    /// The longest `Retry-After` worth waiting for in the foreground.
    public let maxRetryAfter: Duration
    private let jitter: @Sendable () -> Double
    private let sleep: @Sendable (Duration) async throws -> Void

    /// `jitter` returns a factor in 0...1; `sleep` waits (tests pass one that records instead).
    public init(
        maxAttempts: Int = 3,
        baseDelay: Duration = .milliseconds(250),
        maxRetryAfter: Duration = .seconds(30),
        jitter: @escaping @Sendable () -> Double = { Double.random(in: 0...1) },
        sleep: @escaping @Sendable (Duration) async throws -> Void = { try await Task.sleep(for: $0) }
    ) {
        self.maxAttempts = max(1, maxAttempts)
        self.baseDelay = baseDelay
        self.maxRetryAfter = maxRetryAfter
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
                var wait = delay(beforeRetry: attempt)
                if case let .rateLimited(retryAfter?, _) = error {
                    guard retryAfter <= maxRetryAfter else { throw error }
                    wait = retryAfter
                }
                do {
                    try await sleep(wait)
                } catch {
                    throw APIError.cancelled
                }
                attempt += 1
            }
        }
    }
}
