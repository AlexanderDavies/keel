import Foundation
import os
import Testing
import {{AppName}}FoundationNetwork

struct RetryPolicyTests {
    /// Counts attempts and records the waits, so no test sleeps.
    final class Recorder: Sendable {
        private let state = OSAllocatedUnfairLock(initialState: (attempts: 0, sleeps: [Duration]()))

        var attempts: Int { state.withLock { $0.attempts } }
        var sleeps: [Duration] { state.withLock { $0.sleeps } }

        func attempt() { state.withLock { $0.attempts += 1 } }
        func slept(_ duration: Duration) { state.withLock { $0.sleeps.append(duration) } }
    }

    func policy(_ recorder: Recorder, jitter: Double = 0.5) -> RetryPolicy {
        RetryPolicy(maxAttempts: 3, baseDelay: .milliseconds(100), jitter: { jitter }, sleep: { recorder.slept($0) })
    }

    func failing(_ recorder: Recorder, with error: APIError) -> () async throws(APIError) -> Int {
        { () async throws(APIError) -> Int in
            recorder.attempt()
            throw error
        }
    }

    @Test(arguments: ["GET", "PUT", "DELETE", "get"])
    func idempotentMethod_transientFailure_triesThreeTimes(method: String) async {
        let recorder = Recorder()

        await #expect(throws: APIError.offline) {
            try await policy(recorder).run(method: method, failing(recorder, with: .offline))
        }
        #expect(recorder.attempts == 3)
        #expect(recorder.sleeps == [.milliseconds(100), .milliseconds(200)])
    }

    @Test(arguments: ["POST", "PATCH"])
    func nonIdempotentMethod_transientFailure_triesOnce(method: String) async {
        let recorder = Recorder()

        await #expect(throws: APIError.timeout) {
            try await policy(recorder).run(method: method, failing(recorder, with: .timeout))
        }
        #expect(recorder.attempts == 1)
        #expect(recorder.sleeps.isEmpty)
    }

    @Test func permanentFailure_get_triesOnce() async {
        let recorder = Recorder()
        let notFound = APIError.server(status: 404, code: "NOT_FOUND", traceId: "t")

        await #expect(throws: notFound) {
            try await policy(recorder).run(method: "GET", failing(recorder, with: notFound))
        }
        #expect(recorder.attempts == 1)
    }

    @Test func recoversOnSecondAttempt_get_returnsTheValue() async throws {
        let recorder = Recorder()

        let value = try await policy(recorder).run(method: "GET") { () throws(APIError) -> Int in
            recorder.attempt()
            if recorder.attempts == 1 { throw APIError.server(status: 503, code: nil, traceId: nil) }
            return 7
        }

        #expect(value == 7)
        #expect(recorder.attempts == 2)
    }

    @Test func jitter_delay_scalesBetweenHalfAndOneAndAHalf() {
        let recorder = Recorder()

        #expect(policy(recorder, jitter: 0).delay(beforeRetry: 1) == .milliseconds(50))
        #expect(policy(recorder, jitter: 1).delay(beforeRetry: 1) == .milliseconds(150))
        #expect(policy(recorder, jitter: 0.5).delay(beforeRetry: 3) == .milliseconds(400))
    }

    @Test func cancelledWhileWaiting_run_throwsCancelled() async {
        let recorder = Recorder()
        let policy = RetryPolicy(sleep: { _ in throw CancellationError() })

        await #expect(throws: APIError.cancelled) {
            try await policy.run(method: "GET", failing(recorder, with: .offline))
        }
        #expect(recorder.attempts == 1)
    }

    @Test func cancelledOperation_get_isNotRetried() async {
        let recorder = Recorder()

        await #expect(throws: APIError.cancelled) {
            try await policy(recorder).run(method: "GET", failing(recorder, with: .cancelled))
        }
        #expect(recorder.attempts == 1)
        #expect(recorder.sleeps.isEmpty)
    }

    @Test func cancelledTask_realSleep_throwsCancelled() async {
        let policy = RetryPolicy(baseDelay: .seconds(60))
        let task = Task { () async throws(APIError) -> Int in
            try await policy.run(method: "GET") { () async throws(APIError) -> Int in throw .offline }
        }
        task.cancel()

        let result = await task.result

        #expect(throws: APIError.cancelled) { try result.get() }
    }

    @Test func rateLimitedWithRetryAfter_get_waitsRetryAfter() async {
        let recorder = Recorder()
        let limited = APIError.rateLimited(retryAfter: .seconds(2), traceId: "t")

        await #expect(throws: limited) {
            try await policy(recorder).run(method: "GET", failing(recorder, with: limited))
        }
        #expect(recorder.attempts == 3)
        #expect(recorder.sleeps == [.seconds(2), .seconds(2)])
    }

    @Test func rateLimitedWithoutRetryAfter_get_backsOff() async {
        let recorder = Recorder()

        await #expect(throws: APIError.rateLimited(retryAfter: nil, traceId: nil)) {
            try await policy(recorder).run(method: "GET", failing(recorder, with: .rateLimited(retryAfter: nil, traceId: nil)))
        }
        #expect(recorder.sleeps == [.milliseconds(100), .milliseconds(200)])
    }

    @Test func rateLimitedBeyondTheCap_get_failsWithoutWaiting() async {
        let recorder = Recorder()
        let limited = APIError.rateLimited(retryAfter: .seconds(600), traceId: nil)

        await #expect(throws: limited) {
            try await policy(recorder).run(method: "GET", failing(recorder, with: limited))
        }
        #expect(recorder.attempts == 1)
        #expect(recorder.sleeps.isEmpty)
    }

    @Test func defaults_areThreeAttempts() {
        let policy = RetryPolicy(maxAttempts: 0)

        #expect(RetryPolicy().maxAttempts == 3)
        #expect(RetryPolicy().maxRetryAfter == .seconds(30))
        #expect(policy.maxAttempts == 1)
        #expect(RetryPolicy().delay(beforeRetry: 1) <= .milliseconds(375))
    }
}
