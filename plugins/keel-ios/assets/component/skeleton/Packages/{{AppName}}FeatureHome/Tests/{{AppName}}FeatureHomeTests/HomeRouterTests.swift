import Testing
@testable import {{AppName}}FeatureHome

@MainActor
struct HomeRouterTests {
    @Test func new_path_isEmpty() {
        #expect(HomeRouter().path.isEmpty)
    }

    @Test func deepInStack_openHome_popsToRoot() {
        let router = HomeRouter()
        router.path = [.home, .home]

        router.open(.home)

        #expect(router.path.isEmpty)
    }
}
