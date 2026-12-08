import Foundation
import Testing
import {{AppName}}FoundationNetwork
import {{AppName}}FoundationUtilities
@testable import {{AppName}}DataHome

/// Decodes the project's contract fixtures for `home-…`, read where they live (`docs/contracts/fixtures/`, guide §18.4):
/// a change to the wire shape fails here, and there is no copy to keep in sync.
struct HomeFixtureTests {
    /// The project root: the nearest folder above this file that holds `.keel/`.
    static func projectRoot(from file: String = #filePath) throws -> URL {
        var folder = URL(fileURLWithPath: file).deletingLastPathComponent()
        while folder.path != "/" {
            if FileManager.default.fileExists(atPath: folder.appending(path: ".keel").path) {
                return folder
            }
            folder.deleteLastPathComponent()
        }
        throw FixtureError.noProjectRoot(file)
    }

    enum FixtureError: Error {
        case noProjectRoot(String)
    }

    /// A file under the project root, e.g. `docs/contracts/fixtures/home-ping-response-ok.json`.
    static func fixture(_ path: String) throws -> Data {
        try Data(contentsOf: projectRoot().appending(path: path))
    }

    static let pingOk = "docs/contracts/fixtures/home-ping-response-ok.json"

    @Test func pingOkFixture_decode_isTheStatus() throws {
        let body = try Self.fixture(Self.pingOk)
        let url = try #require(URL(string: "http://localhost:8080/v1/ping"))
        let response = try #require(HTTPURLResponse(url: url, statusCode: 200, httpVersion: nil, headerFields: nil))

        let ping: PingResponse = try decodeEnvelope(body, response: response)

        #expect(ping == PingResponse(status: "ok"))
    }

    @Test func pingOkFixture_client_mapsToServerStatusWithTrace() async throws {
        let body = try Self.fixture(Self.pingOk)
        let envelope = try #require(try JSONSerialization.jsonObject(with: body) as? [String: Any])
        let transport = FakeHTTPTransport([.response(status: 200, body: body, headers: [:])])
        let checkedAt = Date(timeIntervalSince1970: 1_796_724_000)
        let baseURL = try #require(URL(string: "http://localhost:8080"))
        let client = URLSessionHomeClient(baseURL: baseURL, transport: transport, clock: FixedClock(checkedAt))

        let status = try await client.ping()

        #expect(status == ServerStatus(status: "ok", checkedAt: checkedAt, traceId: envelope["traceId"] as? String))
        #expect(status.traceId?.count == 32)
    }
}
