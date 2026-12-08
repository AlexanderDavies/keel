import Foundation

/// The HTTP seam every `*Client` sends through. The app uses `URLSessionHTTPTransport`; tests use `FakeHTTPTransport`.
public protocol HTTPTransport: Sendable {
    func send(_ request: URLRequest) async throws -> (Data, HTTPURLResponse)
}

extension HTTPTransport {
    /// Sends `request` and returns the envelope's `data`; every failure is an `APIError`.
    public func fetch<T: Decodable & Sendable>(_ request: URLRequest, as type: T.Type = T.self) async throws(APIError) -> T {
        try await fetchTraced(request, as: type).value
    }

    /// `fetch`, also returning the envelope's `traceId`.
    public func fetchTraced<T: Decodable & Sendable>(
        _ request: URLRequest,
        as type: T.Type = T.self
    ) async throws(APIError) -> (value: T, traceId: String?) {
        let data: Data
        let response: HTTPURLResponse
        do {
            (data, response) = try await send(request)
        } catch {
            throw APIError(error)
        }
        return try decodeTracedEnvelope(data, response: response)
    }
}
