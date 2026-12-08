import SwiftUI

/// The `@main` entry. It builds nothing itself: the composition root creates every dependency once, from `AppConfig`.
@main
@MainActor
struct {{AppName}}App: App {
    var body: some Scene {
        WindowGroup {
            RootView()
        }
    }
}
