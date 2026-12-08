import Foundation

/// Every way a server call fails, typed at the Foundation boundary; Data packages map these to their own errors.
public enum APIError: Error, Equatable, Sendable {
    /// No connection (or it dropped): show cached data with an offline banner.
    case offline
    case timeout
    /// 401 after the one token refresh: the session has ended.
    case unauthorized
    /// 426: this app version is no longer supported; show the blocking upgrade screen.
    case upgradeRequired
    /// 429: too many requests. `retryAfter` is the server's `Retry-After`, when it sent one.
    case rateLimited(retryAfter: Duration?, traceId: String?)
    /// The caller's task was cancelled (the screen went away): not a failure, never shown or logged as one.
    case cancelled
    /// Any other failure response; `status` 0 means no HTTP response at all.
    case server(status: Int, code: String?, traceId: String?)
    /// The response was not the expected envelope or shape.
    case decoding(traceId: String?)

    /// The `APIError` for any error a transport throws.
    public init(_ error: any Error) {
        if let error = error as? APIError {
            self = error
            return
        }
        if error is CancellationError {
            self = .cancelled
            return
        }
        guard let error = error as? URLError else {
            self = .server(status: 0, code: nil, traceId: nil)
            return
        }
        switch error.code {
        case .timedOut:
            self = .timeout
        case .cancelled:
            self = .cancelled
        case .notConnectedToInternet, .networkConnectionLost, .cannotConnectToHost, .cannotFindHost, .dnsLookupFailed,
             .dataNotAllowed, .internationalRoamingOff, .callIsActive:
            self = .offline
        default:
            self = .server(status: 0, code: "URLError(\(error.code.rawValue))", traceId: nil)
        }
    }

    /// A failure worth retrying (for an idempotent request): no connection, a timeout, 429 or a 5xx.
    public var isTransient: Bool {
        switch self {
        case .offline, .timeout, .rateLimited:
            true
        case let .server(status, _, _):
            status == 429 || (500..<600).contains(status)
        case .unauthorized, .upgradeRequired, .decoding, .cancelled:
            false
        }
    }

    /// The server's trace id, to log with the failure (`privacy: .public`).
    public var traceId: String? {
        switch self {
        case let .server(_, _, traceId), let .decoding(traceId), let .rateLimited(_, traceId):
            traceId
        case .offline, .timeout, .unauthorized, .upgradeRequired, .cancelled:
            nil
        }
    }
}
