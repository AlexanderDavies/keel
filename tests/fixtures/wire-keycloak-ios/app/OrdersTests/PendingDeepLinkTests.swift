import Testing
import OrdersFeatureHome
@testable import Orders

struct PendingDeepLinkTests {
    @Test func held_take_returnsItOnce() {
        var pending = PendingDeepLink()
        pending.hold(.home)

        #expect(pending.take() == .home)
        #expect(pending.take() == nil)
    }

    @Test func nothingHeld_take_isNil() {
        var pending = PendingDeepLink()

        #expect(pending.take() == nil)
    }

    @Test func heldTwice_take_isTheNewer() {
        var pending = PendingDeepLink()
        pending.hold(.home)
        pending.hold(.home)

        #expect(pending.take() == .home)
        #expect(pending.route == nil)
    }
}
