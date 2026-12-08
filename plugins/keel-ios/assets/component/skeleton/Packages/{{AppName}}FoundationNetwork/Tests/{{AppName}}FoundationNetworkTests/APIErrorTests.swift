import Foundation
import Testing
import {{AppName}}FoundationNetwork

struct APIErrorTests {
    struct Other: Error {}

    @Test(arguments: [
        URLError.Code.notConnectedToInternet, .networkConnectionLost, .cannotConnectToHost, .cannotFindHost,
        .dnsLookupFailed, .dataNotAllowed, .internationalRoamingOff, .callIsActive,
    ])
    func connectivityURLError_map_isOffline(code: URLError.Code) {
        #expect(APIError(URLError(code)) == .offline)
    }

    @Test func timedOut_map_isTimeout() {
        #expect(APIError(URLError(.timedOut)) == .timeout)
    }

    @Test func otherURLError_map_isServerZeroWithCode() {
        #expect(APIError(URLError(.badURL)) == .server(status: 0, code: "URLError(-1000)", traceId: nil))
    }

    @Test func cancellation_map_isCancelled() {
        #expect(APIError(CancellationError()) == .cancelled)
        #expect(APIError(URLError(.cancelled)) == .cancelled)
    }

    @Test func apiError_map_isUnchanged() {
        #expect(APIError(APIError.upgradeRequired) == .upgradeRequired)
    }

    @Test func otherError_map_isServerZero() {
        #expect(APIError(Other()) == .server(status: 0, code: nil, traceId: nil))
    }

    @Test func transient_isOfflineTimeout429And5xxOnly() {
        let transient: [APIError] = [
            .offline, .timeout,
            .server(status: 429, code: nil, traceId: nil),
            .server(status: 500, code: nil, traceId: nil),
            .server(status: 503, code: nil, traceId: nil),
            .rateLimited(retryAfter: nil, traceId: nil),
        ]
        let permanent: [APIError] = [
            .unauthorized, .upgradeRequired, .decoding(traceId: nil),
            .server(status: 400, code: nil, traceId: nil),
            .server(status: 404, code: nil, traceId: nil),
            .server(status: 0, code: nil, traceId: nil),
            .cancelled,
        ]

        #expect(transient.allSatisfy { $0.isTransient })
        #expect(!permanent.contains { $0.isTransient })
    }

    @Test func traceId_isCarriedByServerAndDecodingErrors() {
        #expect(APIError.server(status: 500, code: nil, traceId: "t").traceId == "t")
        #expect(APIError.decoding(traceId: "d").traceId == "d")
        #expect(APIError.rateLimited(retryAfter: nil, traceId: "r").traceId == "r")
        #expect(APIError.offline.traceId == nil)
        #expect(APIError.cancelled.traceId == nil)
        #expect(APIError.unauthorized.traceId == nil)
    }

    @Test func errorItem_init_keepsFields() {
        let item = APIErrorItem(code: "C", message: "m", field: "f")

        #expect(item == APIErrorItem(code: "C", message: "m", field: "f"))
        #expect(APIErrorItem(code: "C", message: "m").field == nil)
    }
}
