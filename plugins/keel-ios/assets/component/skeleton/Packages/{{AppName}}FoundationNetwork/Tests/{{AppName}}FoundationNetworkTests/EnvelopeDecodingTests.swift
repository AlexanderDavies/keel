import Foundation
import Testing
import {{AppName}}FoundationNetwork

struct EnvelopeDecodingTests {
    struct Ping: Decodable, Equatable, Sendable {
        let status: String
    }

    struct Stamped: Decodable, Equatable, Sendable {
        let stamp: Date
    }

    func response(_ status: Int) throws -> HTTPURLResponse {
        let url = try #require(URL(string: "http://localhost:8080/v1/ping"))
        return try #require(HTTPURLResponse(url: url, statusCode: status, httpVersion: nil, headerFields: nil))
    }

    func decode<T: Decodable & Sendable>(_ json: String, status: Int = 200, as type: T.Type = Ping.self) throws -> T {
        try decodeEnvelope(Data(json.utf8), response: response(status))
    }

    func failure(_ json: String, status: Int) throws -> APIError? {
        do {
            _ = try decode(json, status: status, as: Ping.self)
            return nil
        } catch let error as APIError {
            return error
        }
    }

    @Test func okEnvelope_decode_returnsData() throws {
        let ping = try decode(#"{"data": {"status": "ok"}, "errors": null, "traceId": "t-1"}"#)

        #expect(ping == Ping(status: "ok"))
    }

    @Test func unknownFields_decode_areIgnored() throws {
        let json = #"{"data": {"status": "ok", "uptime": 12}, "meta": {"page": 1}, "traceId": "t-1"}"#

        #expect(try decode(json) == Ping(status: "ok"))
    }

    @Test func missingTraceId_decode_stillDecodes() throws {
        #expect(try decode(#"{"data": {"status": "ok"}}"#) == Ping(status: "ok"))
    }

    @Test func isoDates_decode_withAndWithoutFractionalSeconds() throws {
        let plain = try decode(#"{"data": {"stamp": "2026-12-08T10:00:00Z"}}"#, as: Stamped.self)
        let fractional = try decode(#"{"data": {"stamp": "2026-12-08T10:00:00.250Z"}}"#, as: Stamped.self)

        #expect(plain.stamp == Date(timeIntervalSince1970: 1_796_724_000))
        #expect(fractional.stamp.timeIntervalSince(plain.stamp) == 0.25)
    }

    @Test func badDate_decode_isADecodingError() throws {
        #expect(throws: APIError.decoding(traceId: "t-9")) {
            try decode(#"{"data": {"stamp": "yesterday"}, "traceId": "t-9"}"#, as: Stamped.self)
        }
    }

    @Test func errorsEnvelope_400_isServerErrorWithCodeAndTrace() throws {
        let json = #"{"data": null, "errors": [{"code": "VALIDATION", "message": "bad", "field": "name"}], "traceId": "t-2"}"#

        #expect(try failure(json, status: 400) == .server(status: 400, code: "VALIDATION", traceId: "t-2"))
    }

    @Test func errorsWith2xx_decode_isServerError() throws {
        let json = #"{"data": null, "errors": [{"code": "PARTIAL", "message": "m"}], "traceId": "t-3"}"#

        #expect(try failure(json, status: 200) == .server(status: 200, code: "PARTIAL", traceId: "t-3"))
    }

    @Test func nullData_decode_isADecodingErrorWithTrace() throws {
        #expect(try failure(#"{"data": null, "errors": null, "traceId": "t-4"}"#, status: 200) == .decoding(traceId: "t-4"))
    }

    @Test func wrongShape_decode_isADecodingErrorWithTrace() throws {
        #expect(try failure(#"{"data": {"state": "ok"}, "traceId": "t-5"}"#, status: 200) == .decoding(traceId: "t-5"))
    }

    @Test func notJSON_2xx_isADecodingError() throws {
        #expect(try failure("<html>ok</html>", status: 200) == .decoding(traceId: nil))
    }

    @Test func notJSON_502_isServerErrorWithoutCode() throws {
        #expect(try failure("<html>Bad Gateway</html>", status: 502) == .server(status: 502, code: nil, traceId: nil))
    }

    @Test func status401_decode_isUnauthorized() throws {
        let json = #"{"data": null, "errors": [{"code": "UNAUTHORIZED", "message": "m"}], "traceId": "t-6"}"#

        #expect(try failure(json, status: 401) == .unauthorized)
    }

    @Test func status426_decode_isUpgradeRequired() throws {
        #expect(try failure("{}", status: 426) == .upgradeRequired)
    }

    @Test func status503_decode_isServerError() throws {
        let json = #"{"data": null, "errors": [{"code": "UNAVAILABLE", "message": "m"}], "traceId": "t-7"}"#

        #expect(try failure(json, status: 503) == .server(status: 503, code: "UNAVAILABLE", traceId: "t-7"))
    }

    func rateLimit(retryAfter: String?) throws -> APIError? {
        let url = try #require(URL(string: "http://localhost:8080/v1/ping"))
        let headers = retryAfter.map { ["Retry-After": $0] }
        let response = try #require(HTTPURLResponse(url: url, statusCode: 429, httpVersion: nil, headerFields: headers))
        let body = Data(#"{"data": null, "errors": [{"code": "RATE_LIMITED", "message": "m"}], "traceId": "t-4"}"#.utf8)
        do {
            let _: Ping = try decodeEnvelope(body, response: response)
            return nil
        } catch {
            return error
        }
    }

    @Test func status429WithSeconds_decode_isRateLimitedWithRetryAfter() throws {
        #expect(try rateLimit(retryAfter: "3") == .rateLimited(retryAfter: .seconds(3), traceId: "t-4"))
        #expect(try rateLimit(retryAfter: " 0 ") == .rateLimited(retryAfter: .zero, traceId: "t-4"))
    }

    @Test func status429WithHTTPDate_decode_waitsUntilThen() throws {
        let future = try rateLimit(retryAfter: "Fri, 31 Dec 2100 23:59:59 GMT")
        let past = try rateLimit(retryAfter: "Wed, 21 Oct 2015 07:28:00 GMT")

        guard case let .rateLimited(wait?, traceId) = future else {
            Issue.record("expected rateLimited with a wait, got \(String(describing: future))")
            return
        }
        #expect(wait > .seconds(2_000_000_000))
        #expect(traceId == "t-4")
        #expect(past == .rateLimited(retryAfter: .zero, traceId: "t-4"))
    }

    @Test func status429WithoutOrWithBadRetryAfter_decode_hasNoWait() throws {
        #expect(try rateLimit(retryAfter: nil) == .rateLimited(retryAfter: nil, traceId: "t-4"))
        #expect(try rateLimit(retryAfter: "soon") == .rateLimited(retryAfter: nil, traceId: "t-4"))
        #expect(try rateLimit(retryAfter: "-5") == .rateLimited(retryAfter: nil, traceId: "t-4"))
    }
}
