import SwiftUI

/// The `@main` entry. It builds nothing itself: the composition root (`AppStartup.live()`) creates every dependency
/// once, from `AppConfig`, and a failure shows the startup-error screen.
@main
@MainActor
struct {{AppName}}App: App {
    @State private var startup = AppStartup.live()

    var body: some Scene {
        WindowGroup {
            RootView(startup: startup)
        }
    }
}
