import Observation

/// Owns Home's navigation stack; deep links arrive here through the app's `DeepLinkHandler`.
@MainActor
@Observable
public final class HomeRouter {
    /// The screens pushed above Home.
    public var path: [HomeRoute] = []

    public init() {}

    public func open(_ route: HomeRoute) {
        switch route {
        case .home:
            path.removeAll()
        }
    }
}
