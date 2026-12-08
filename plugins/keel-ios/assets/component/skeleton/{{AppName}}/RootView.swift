import SwiftUI
import {{AppName}}FeatureHome
import {{AppName}}UI

/// The app's root: Home in its navigation stack once startup succeeded, the startup error otherwise. Routes deep
/// links and hands scene phase to the lifecycle coordinator.
@MainActor
struct RootView: View {
    private let startup: AppStartup
    @State private var router = HomeRouter()
    @State private var home: HomeViewModel?
    @State private var lifecycle: LifecycleCoordinator?
    @Environment(\.scenePhase) private var scenePhase

    init(startup: AppStartup) {
        self.startup = startup
        if case let .ready(environment) = startup {
            let home = ViewModelFactory(environment: environment).home()
            _home = State(initialValue: home)
            _lifecycle = State(initialValue: LifecycleCoordinator { await home.load() })
        }
    }

    var body: some View {
        switch startup {
        case let .ready(environment):
            if let home {
                NavigationStack(path: $router.path) {
                    HomeView(model: home)
                }
                .onOpenURL { url in
                    if let route = environment.deepLinks.route(for: url) {
                        router.open(route)
                    }
                }
                .onChange(of: scenePhase) { _, phase in
                    Task { await lifecycle?.handle(phase) }
                }
            }
        case let .failed(error):
            ErrorState(title: "startup.error.title", message: error.message, retry: nil)
                .accessibilityIdentifier("startup.error")
        }
    }
}
