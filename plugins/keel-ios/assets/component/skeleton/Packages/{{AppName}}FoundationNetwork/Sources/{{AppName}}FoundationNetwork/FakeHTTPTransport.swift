import Foundation
import os

/// An `HTTPTransport` that answers from a script, in order, and records every request. With the script used up it
/// throws `URLError(.resourceUnavailable)`.
public final class FakeHTTPTransport: HTTPTransport {
    public enum Reply: Sendable {
        case response(status: Int, body: Data, headers: [String: String])
        case failure(URLError)

        /// A response whose body is `json` (UTF-8).
        public static func json(_ json: String, status: Int = 200) -> Reply {
            .response(status: status, body: Data(json.utf8), headers: ["Content-Type": "application/json"])
        }
    }

    private struct State: Sendable {
        var replies: [Reply]
        var requests: [URLRequest] = []
    }

    private let state: OSAllocatedUnfairLock<State>

    public init(_ replies: [Reply] = []) {
        state = OSAllocatedUnfairLock(initialState: State(replies: replies))
    }

    /// Appends replies to the script.
    public func enqueue(_ replies: Reply...) {
        state.withLock { $0.replies += replies }
    }

    /// Every request sent so far, in order.
    public var requests: [URLRequest] {
        state.withLock { $0.requests }
    }

    public func send(_ request: URLRequest) async throws -> (Data, HTTPURLResponse) {
        let reply = state.withLock { state -> Reply? in
            state.requests.append(request)
            return state.replies.isEmpty ? nil : state.replies.removeFirst()
        }
        switch reply {
        case nil:
            throw URLError(.resourceUnavailable)
        case let .failure(error):
            throw error
        case let .response(status, body, headers):
            guard let url = request.url,
                  let response = HTTPURLResponse(url: url, statusCode: status, httpVersion: "HTTP/1.1",
                                                 headerFields: headers) else { throw URLError(.badURL) }
            return (body, response)
        }
    }
}
