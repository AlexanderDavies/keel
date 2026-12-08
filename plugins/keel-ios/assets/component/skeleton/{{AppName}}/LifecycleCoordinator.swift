import SwiftUI

/// Owns the app's reaction to scene phase (guide §11.1); features never observe it. Coming back from the background
/// refreshes what is on screen; the launch's first `.active` does not (the screen loads itself).
@MainActor
final class LifecycleCoordinator {
    private let onForeground: @MainActor () async -> Void
    private var wasInBackground = false

    init(onForeground: @escaping @MainActor () async -> Void) {
        self.onForeground = onForeground
    }

    func handle(_ phase: ScenePhase) async {
        switch phase {
        case .background:
            wasInBackground = true
        case .active where wasInBackground:
            wasInBackground = false
            await onForeground()
        default:
            break
        }
    }
}
