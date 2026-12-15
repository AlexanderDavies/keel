import SwiftUI
import OrdersFeatureHome
import OrdersUI

/// The app's root: sign-in until there is a session, then Home in its navigation stack (with "Sign out" below it); the
/// startup error if startup failed. Home's view model is built per session, so nothing of a previous user's screen
/// survives a sign-out. Routes deep links (one that arrives while signed out opens after sign-in) and hands scene
/// phase to the lifecycle coordinator.
@MainActor
struct RootView: View {
    private let startup: AppStartup
    @State private var router = HomeRouter()
    @State private var pendingLink = PendingDeepLink()
    @State private var session: SignInViewModel?
    @State private var home: HomeViewModel?
    @State private var lifecycle: LifecycleCoordinator?
    @Environment(\.scenePhase) private var scenePhase

    init(startup: AppStartup) {
        self.startup = startup
        if case let .ready(environment) = startup {
            _session = State(initialValue: ViewModelFactory(environment: environment).signIn())
        }
    }

    var body: some View {
        switch startup {
        case let .ready(environment):
            if let session {
                ZStack {
                    if session.state == .signedIn, let home {
                        NavigationStack(path: $router.path) {
                            HomeView(model: home)
                                .safeAreaInset(edge: .bottom) {
                                    // Not a toolbar item: toolbar text does not follow Dynamic Type.
                                    Button {
                                        Task { await session.signOut() }
                                    } label: {
                                        Text("signin.signOut")
                                            .font(TypeToken.body)
                                            .frame(minHeight: Spacing.minimumHitTarget)
                                    }
                                    .tint(ColorToken.accent)
                                    .padding(.bottom, Spacing.small)
                                    .accessibilityIdentifier("signin.signOut")
                                }
                        }
                    } else {
                        SignInView(model: session)
                    }
                }
                .onOpenURL { url in
                    guard let route = environment.deepLinks.route(for: url) else { return }
                    if session.state == .signedIn, home != nil {
                        router.open(route)
                    } else {
                        pendingLink.hold(route)
                    }
                }
                .task { await session.start() }
                .task { await session.observe(environment.sessionEnded) }
                .onChange(of: session.state == .signedIn, initial: true) { _, signedIn in
                    startSession(signedIn ? environment : nil)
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

    /// A fresh Home for a new session, or none once signed out.
    private func startSession(_ environment: AppEnvironment?) {
        router = HomeRouter()
        guard let environment else {
            home = nil
            lifecycle = nil
            return
        }
        let model = ViewModelFactory(environment: environment).home()
        home = model
        lifecycle = LifecycleCoordinator { await model.load() }
        if let route = pendingLink.take() {
            router.open(route)
        }
    }
}
