import Foundation
import Testing
@testable import {{AppName}}DataHome

struct StatusMapperTests {
    @Test func pingResponse_map_keepsStatusTimeAndTrace() {
        let checkedAt = Date(timeIntervalSince1970: 1_796_724_000)

        let status = StatusMapper.status(from: PingResponse(status: "ok"), traceId: "t-1", checkedAt: checkedAt)

        #expect(status == ServerStatus(status: "ok", checkedAt: checkedAt, traceId: "t-1"))
        #expect(status.isOK)
    }

    @Test func otherStatus_map_isNotOK() {
        let status = StatusMapper.status(from: PingResponse(status: "degraded"), traceId: nil, checkedAt: .distantPast)

        #expect(!status.isOK)
        #expect(status.traceId == nil)
    }

    @Test func sample_isOK() {
        #expect(ServerStatus.sample.isOK)
    }
}
