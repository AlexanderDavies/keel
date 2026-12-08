import Foundation
import Testing
@testable import {{AppName}}FoundationNetwork

struct TransportTests {
    struct Ping: Decodable, Equatable, Sendable {
        let status: String
    }

    static let pingURL = URL(string: "http://localhost:8080/v1/ping")

    func pingRequest() throws -> URLRequest {
        URLRequest(url: try #require(Self.pingURL))
    }

    @Test func prepared_request_carriesAppVersionAcceptAndTimeout() throws {
        let request = try pingRequest().prepared(appVersion: "1.4.0")

        #expect(request.value(forHTTPHeaderField: "X-App-Version") == "1.4.0")
        #expect(request.value(forHTTPHeaderField: "Accept") == "application/json")
        #expect(request.timeoutInterval == 15)
    }

    @Test func preparedWithOwnAcceptAndShortTimeout_keepsThem() throws {
        var request = try pingRequest()
        request.setValue("text/plain", forHTTPHeaderField: "Accept")
        request.timeoutInterval = 5

        let prepared = request.prepared(appVersion: "1")

        #expect(prepared.value(forHTTPHeaderField: "Accept") == "text/plain")
        #expect(prepared.timeoutInterval == 5)
    }

    @Test func urlSessionTransport_send_addsAppVersion() async throws {
        let transport = URLSessionHTTPTransport(appVersion: "2.0.1", protocolClasses: [EchoURLProtocol.self])

        let (data, response) = try await transport.send(try pingRequest())

        #expect(response.statusCode == 200)
        let headers = try JSONDecoder().decode([String: String].self, from: data)
        #expect(headers["X-App-Version"] == "2.0.1")
    }

    @Test func fake_fetch_decodesAndRecordsRequests() async throws {
        let fake = FakeHTTPTransport([.json(#"{"data": {"status": "ok"}, "traceId": "t"}"#)])

        let ping: Ping = try await fake.fetch(try pingRequest())

        #expect(ping == Ping(status: "ok"))
        #expect(fake.requests.map { $0.url } == [Self.pingURL])
    }

    @Test func fake_failure_fetchMapsToAPIError() async throws {
        let fake = FakeHTTPTransport()
        fake.enqueue(.failure(URLError(.notConnectedToInternet)))
        let request = try pingRequest()

        await #expect(throws: APIError.offline) {
            try await fake.fetch(request, as: Ping.self)
        }
    }

    @Test func fake_fetchTraced_returnsDataAndTraceId() async throws {
        let fake = FakeHTTPTransport([.json(#"{"data": {"status": "ok"}, "traceId": "t-2"}"#)])

        let (ping, traceId) = try await fake.fetchTraced(try pingRequest(), as: Ping.self)

        #expect(ping == Ping(status: "ok"))
        #expect(traceId == "t-2")
    }

    @Test func fake_cancelledURLSession_fetchIsCancelled() async throws {
        let fake = FakeHTTPTransport([.failure(URLError(.cancelled))])
        let request = try pingRequest()

        await #expect(throws: APIError.cancelled) {
            try await fake.fetch(request, as: Ping.self)
        }
    }

    @Test func fake_scriptUsedUp_throwsResourceUnavailable() async throws {
        let fake = FakeHTTPTransport()
        let request = try pingRequest()

        await #expect(throws: URLError(.resourceUnavailable)) {
            try await fake.send(request)
        }
    }

    @Test func fake_requestWithoutURL_throwsBadURL() async throws {
        let fake = FakeHTTPTransport([.json("{}")])
        var request = try pingRequest()
        request.url = nil

        await #expect(throws: URLError(.badURL)) {
            try await fake.send(request)
        }
    }
}

// Answers every request with 200 and its headers as a JSON object: no network, no shared state.
// @unchecked Sendable as URLProtocol itself is; this subclass adds no stored state.
final class EchoURLProtocol: URLProtocol, @unchecked Sendable {
    override static func canInit(with request: URLRequest) -> Bool {
        true
    }

    override static func canonicalRequest(for request: URLRequest) -> URLRequest {
        request
    }

    override func startLoading() {
        guard let url = request.url,
              let response = HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: nil),
              let body = try? JSONEncoder().encode(request.allHTTPHeaderFields ?? [:]) else {
            client?.urlProtocol(self, didFailWithError: URLError(.badURL))
            return
        }
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: body)
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}
}
