import {{AppName}}FoundationNetwork

/// The HTTP seam for Home: `GET /v1/ping` (docs/contracts/ping.md).
public protocol HomeClient: Sendable {
    /// The server's status now. Throws `.cancelled` when the caller's task is cancelled.
    func ping() async throws(APIError) -> ServerStatus
}
