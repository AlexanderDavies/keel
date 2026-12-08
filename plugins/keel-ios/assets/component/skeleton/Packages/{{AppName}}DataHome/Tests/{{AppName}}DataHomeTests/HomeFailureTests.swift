import Foundation
import Testing
import {{AppName}}FoundationNetwork
@testable import {{AppName}}DataHome

struct HomeFailureTests {
    @Test func connectivity_map_isOffline() {
        #expect(HomeFailure(.offline) == .offline)
        #expect(HomeFailure(.timeout) == .offline)
    }

    @Test func cancelled_map_isCancelled() {
        #expect(HomeFailure(.cancelled) == .cancelled)
    }

    @Test func upgradeRequired_map_isUpgradeRequired() {
        #expect(HomeFailure(.upgradeRequired) == .upgradeRequired)
    }

    @Test func otherFailures_map_isUnavailableWithTrace() {
        #expect(HomeFailure(.server(status: 500, code: nil, traceId: "t-5")) == .unavailable(traceId: "t-5"))
        #expect(HomeFailure(.decoding(traceId: "t-6")) == .unavailable(traceId: "t-6"))
        #expect(HomeFailure(.rateLimited(retryAfter: nil, traceId: "t-7")) == .unavailable(traceId: "t-7"))
        #expect(HomeFailure(.unauthorized) == .unavailable(traceId: nil))
    }
}
