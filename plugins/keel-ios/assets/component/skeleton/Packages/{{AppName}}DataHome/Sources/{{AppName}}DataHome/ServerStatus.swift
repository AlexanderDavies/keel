import Foundation

/// The server's answer to `GET /v1/ping` (docs/contracts/ping.md), as the app keeps it: the status, when this device
/// got it, and the server's trace id for that call.
public struct ServerStatus: Equatable, Sendable {
    public let status: String
    public let checkedAt: Date
    public let traceId: String?

    public init(status: String, checkedAt: Date, traceId: String?) {
        self.status = status
        self.checkedAt = checkedAt
        self.traceId = traceId
    }

    /// The server says it is healthy.
    public var isOK: Bool {
        status == "ok"
    }

    /// A fixed healthy status, for previews and tests.
    public static let sample = ServerStatus(
        status: "ok",
        checkedAt: Date(timeIntervalSince1970: 1_796_724_000),
        traceId: "4bf92f3577b34da6a3ce929d0e0e4736"
    )
}
