import Foundation
import Testing
import {{AppName}}FoundationUtilities

struct ClockTests {
    @Test func fixedClock_now_returnsTheInstant() {
        let instant = Date(timeIntervalSince1970: 1_700_000_000)

        #expect(FixedClock(instant).now() == instant)
    }

    @Test func systemClock_now_isTheCurrentTime() {
        let before = Date()
        let now = SystemClock().now()

        #expect(now >= before)
        #expect(now.timeIntervalSince(before) < 5)
    }

    @Test func anyClock_existential_isUsable() {
        let clocks: [any {{AppName}}FoundationUtilities.Clock] = [SystemClock(), FixedClock(.distantPast)]

        #expect(clocks.last?.now() == .distantPast)
    }
}
