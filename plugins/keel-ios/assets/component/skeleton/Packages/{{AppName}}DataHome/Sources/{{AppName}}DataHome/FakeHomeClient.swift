import Foundation
import os
import {{AppName}}FoundationNetwork

/// A `HomeClient` that answers from a script, in order, for tests and previews; with the script used up it is offline.
/// `.gated` holds its answer until `openGate()`, so a test can look at the screen mid-load; `.never` answers only by
/// being cancelled.
public final class FakeHomeClient: HomeClient {
    public enum Reply: Sendable {
        case status(ServerStatus)
        case gated(ServerStatus)
        case offline
        case serverError(traceId: String)
        case upgradeRequired
        case failure(APIError)
        case never
    }

    private struct State {
        var replies: [Reply]
        var pings = 0
        var gateOpen = false
        var gateWaiters: [CheckedContinuation<Void, Never>] = []
        var pingWaiters: [(count: Int, continuation: CheckedContinuation<Void, Never>)] = []
    }

    private let state: OSAllocatedUnfairLock<State>

    public init(_ replies: [Reply] = []) {
        state = OSAllocatedUnfairLock(uncheckedState: State(replies: replies))
    }

    /// How many times `ping()` was called.
    public var pings: Int {
        state.withLock { $0.pings }
    }

    /// Returns once `ping()` has been called at least `times` times.
    public func waitUntilPinged(times: Int = 1) async {
        await withCheckedContinuation { continuation in
            let ready = state.withLockUnchecked { state -> Bool in
                guard state.pings < times else { return true }
                state.pingWaiters.append((times, continuation))
                return false
            }
            if ready {
                continuation.resume()
            }
        }
    }

    /// Lets every `.gated` reply, waiting or still to come, answer.
    public func openGate() {
        let waiters = state.withLockUnchecked { state in
            state.gateOpen = true
            defer { state.gateWaiters = [] }
            return state.gateWaiters
        }
        waiters.forEach { $0.resume() }
    }

    public func ping() async throws(APIError) -> ServerStatus {
        let (reply, ready) = state.withLockUnchecked { state in
            state.pings += 1
            let count = state.pings
            let ready = state.pingWaiters.filter { $0.count <= count }.map(\.continuation)
            state.pingWaiters.removeAll { $0.count <= count }
            return (state.replies.isEmpty ? Reply.offline : state.replies.removeFirst(), ready)
        }
        ready.forEach { $0.resume() }
        switch reply {
        case let .status(status):
            return status
        case let .gated(status):
            await passGate()
            return status
        case .offline:
            throw .offline
        case let .serverError(traceId):
            throw .server(status: 500, code: "INTERNAL", traceId: traceId)
        case .upgradeRequired:
            throw .upgradeRequired
        case let .failure(error):
            throw error
        case .never:
            do {
                try await Task.sleep(for: .seconds(86_400))
            } catch {
                throw .cancelled
            }
            throw .timeout
        }
    }

    private func passGate() async {
        await withCheckedContinuation { continuation in
            let open = state.withLockUnchecked { state -> Bool in
                if !state.gateOpen {
                    state.gateWaiters.append(continuation)
                }
                return state.gateOpen
            }
            if open {
                continuation.resume()
            }
        }
    }
}
