import Foundation
import Testing
import {{AppName}}DataHome
@testable import {{AppName}}FeatureHome

struct StatusDisplayMapperTests {
    let mapper = StatusDisplayMapper(locale: Locale(identifier: "en_GB"), timeZone: .gmt)
    let checkedAt = Date(timeIntervalSince1970: 1_796_724_000)   // 2026-12-08 10:00 GMT

    @Test func ok_display_isUpWithTheTime() {
        let display = mapper.display(ServerStatus(status: "ok", checkedAt: checkedAt, traceId: "t"))

        #expect(display.title == "The server is up")
        #expect(display.detail == "Checked at 10:00")
        #expect(display.isHealthy)
        #expect(display.accessibilityLabel == "The server is up. Checked at 10:00")
    }

    @Test func otherStatus_display_namesIt() {
        let display = mapper.display(ServerStatus(status: "degraded", checkedAt: checkedAt, traceId: nil))

        #expect(display.title == "The server reports “degraded”")
        #expect(!display.isHealthy)
    }

    @Test func timeZone_display_usesTheInjectedZone() throws {
        let tokyo = StatusDisplayMapper(locale: Locale(identifier: "en_GB"), timeZone: try #require(TimeZone(identifier: "Asia/Tokyo")))

        #expect(tokyo.display(ServerStatus(status: "ok", checkedAt: checkedAt, traceId: nil)).detail == "Checked at 19:00")
    }

    @Test func defaults_useTheCurrentLocaleAndZone() {
        let display = StatusDisplayMapper().display(.sample)

        #expect(!display.detail.isEmpty)
    }
}
