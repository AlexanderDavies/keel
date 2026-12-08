import Foundation

/// `HTTPTransport` over its own `URLSession` (never `URLSession.shared`): 15 s per request, 30 s per resource, and
/// `X-App-Version` on every request. A thin platform adapter; the logic it uses lives in tested types.
public final class URLSessionHTTPTransport: HTTPTransport {
    private let session: URLSession
    private let appVersion: String

    public init(appVersion: String, protocolClasses: [AnyClass]? = nil) {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = URLRequest.requestTimeout
        configuration.timeoutIntervalForResource = 30
        configuration.waitsForConnectivity = false
        if let protocolClasses {
            configuration.protocolClasses = protocolClasses
        }
        session = URLSession(configuration: configuration)
        self.appVersion = appVersion
    }

    public func send(_ request: URLRequest) async throws -> (Data, HTTPURLResponse) {
        let (data, response) = try await session.data(for: request.prepared(appVersion: appVersion))
        guard let http = response as? HTTPURLResponse else { throw URLError(.badServerResponse) }
        return (data, http)
    }
}
