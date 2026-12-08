import Foundation
import {{AppName}}FoundationDiagnostics
import {{AppName}}FoundationNetwork
import {{AppName}}FoundationUtilities

/// `HomeClient` over the app's `HTTPTransport` (a `URLSessionHTTPTransport` in the app): retried as a GET, decoded
/// from the envelope, stamped with this device's time. Failures are logged with the server's `traceId`; a cancelled
/// call is not a failure and is not logged.
public struct URLSessionHomeClient: HomeClient {
    private let baseURL: URL
    private let transport: any HTTPTransport
    private let clock: any {{AppName}}FoundationUtilities.Clock
    private let retry: RetryPolicy
    private let log = Log.logger(category: "home.client")

    public init(
        baseURL: URL,
        transport: any HTTPTransport,
        clock: any {{AppName}}FoundationUtilities.Clock,
        retry: RetryPolicy = RetryPolicy()
    ) {
        self.baseURL = baseURL
        self.transport = transport
        self.clock = clock
        self.retry = retry
    }

    public func ping() async throws(APIError) -> ServerStatus {
        var request = URLRequest(url: baseURL.appending(path: "v1/ping"))
        request.httpMethod = "GET"
        do {
            let (response, traceId) = try await retry.run(method: "GET") { () async throws(APIError) in
                try await transport.fetchTraced(request, as: PingResponse.self)
            }
            return StatusMapper.status(from: response, traceId: traceId, checkedAt: clock.now())
        } catch {
            if error != .cancelled {
                log.error("ping failed: \(String(describing: error), privacy: .public) traceId=\(error.traceId ?? "-", privacy: .public)")
            }
            throw error
        }
    }
}
