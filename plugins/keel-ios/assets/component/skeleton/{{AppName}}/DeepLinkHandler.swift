import Foundation
import {{AppName}}FeatureHome

/// Parses the app's own URLs (`<bundle id>://home`) into feature routes, which go to the routers (guide §11.4).
/// The sign-in redirect (`<bundle id>:/oauth2redirect`) belongs to the auth flow and is never a route.
struct DeepLinkHandler: Sendable {
    let scheme: String

    func route(for url: URL) -> HomeRoute? {
        guard let urlScheme = url.scheme, urlScheme.caseInsensitiveCompare(scheme) == .orderedSame else { return nil }
        if url.path.lowercased() == "/oauth2redirect" {
            return nil
        }
        switch url.host()?.lowercased() {
        case "home":
            return .home
        default:
            return nil
        }
    }
}
