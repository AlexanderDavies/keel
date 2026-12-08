import Foundation
import Testing
import {{AppName}}FoundationNetwork
import {{AppName}}FoundationUtilities
@testable import {{AppName}}DataHome

struct URLSessionHomeClientTests {
    static let checkedAt = Date(timeIntervalSince1970: 1_796_724_000)
    static let okBody = #"{"data": {"status": "ok"}, "errors": null, "traceId": "t-1"}"#
    static let unavailable = #"{"data": null, "errors": [{"code": "UNAVAILABLE", "message": "m"}], "traceId": "t-5"}"#

    func client(_ transport: FakeHTTPTransport) throws -> URLSessionHomeClient {
        URLSessionHomeClient(
            baseURL: try #require(URL(string: "http://localhost:8080/")),
            transport: transport,
            clock: FixedClock(Self.checkedAt),
            retry: RetryPolicy(sleep: { _ in })
        )
    }

    @Test func ok_ping_getsV1PingAndStampsTheTime() async throws {
        let transport = FakeHTTPTransport([.json(Self.okBody)])

        let status = try await client(transport).ping()

        #expect(status == ServerStatus(status: "ok", checkedAt: Self.checkedAt, traceId: "t-1"))
        let request = try #require(transport.requests.first)
        #expect(request.url?.absoluteString == "http://localhost:8080/v1/ping")
        #expect(request.httpMethod == "GET")
    }

    @Test func offline_ping_retriesThenThrowsOffline() async throws {
        let failure = FakeHTTPTransport.Reply.failure(URLError(.notConnectedToInternet))
        let transport = FakeHTTPTransport([failure, failure, failure])
        let client = try client(transport)

        await #expect(throws: APIError.offline) {
            try await client.ping()
        }
        #expect(transport.requests.count == 3)
    }

    @Test func unavailableThenOk_ping_recovers() async throws {
        let transport = FakeHTTPTransport([.json(Self.unavailable, status: 503), .json(Self.okBody)])

        let status = try await client(transport).ping()

        #expect(status.traceId == "t-1")
        #expect(transport.requests.count == 2)
    }

    @Test func serverError_ping_carriesTheTraceId() async throws {
        let transport = FakeHTTPTransport([.json(Self.unavailable, status: 400)])
        let client = try client(transport)

        await #expect(throws: APIError.server(status: 400, code: "UNAVAILABLE", traceId: "t-5")) {
            try await client.ping()
        }
    }

    @Test func cancelled_ping_throwsCancelled() async throws {
        let transport = FakeHTTPTransport([.failure(URLError(.cancelled))])
        let client = try client(transport)

        await #expect(throws: APIError.cancelled) {
            try await client.ping()
        }
        #expect(transport.requests.count == 1)
    }
}
