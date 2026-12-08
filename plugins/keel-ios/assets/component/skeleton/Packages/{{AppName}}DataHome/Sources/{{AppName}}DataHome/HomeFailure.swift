import {{AppName}}FoundationNetwork

/// What a failed ping means for Home, so the feature decides on these cases and never on transport errors.
public enum HomeFailure: Equatable, Sendable {
    /// No connection or a timeout: show the saved status with the offline banner.
    case offline
    /// The load was cancelled: not a failure; show and log nothing.
    case cancelled
    /// This app version is no longer supported.
    case upgradeRequired
    /// Any other failure; `traceId` is the server's, to quote as a reference.
    case unavailable(traceId: String?)

    public init(_ error: APIError) {
        switch error {
        case .offline, .timeout:
            self = .offline
        case .cancelled:
            self = .cancelled
        case .upgradeRequired:
            self = .upgradeRequired
        case .unauthorized, .server, .decoding, .rateLimited:
            self = .unavailable(traceId: error.traceId)
        }
    }
}
