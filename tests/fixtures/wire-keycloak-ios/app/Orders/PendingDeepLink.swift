import OrdersFeatureHome

/// A deep link that arrived while signed out: held, then opened once the user signs in, so it is not lost behind the
/// sign-in screen. One at a time: a newer link replaces an older one.
struct PendingDeepLink: Equatable {
    private(set) var route: HomeRoute?

    mutating func hold(_ route: HomeRoute) {
        self.route = route
    }

    /// The held route, once: taking it clears it.
    mutating func take() -> HomeRoute? {
        defer { route = nil }
        return route
    }
}
