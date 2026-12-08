import Foundation

/// The build configuration (`Config/<Debug-Local|Staging|Release>.xcconfig`), read from Info.plist once at launch.
/// Non-secret: endpoints and the public OIDC client only.
struct AppConfig: Equatable, Sendable {
    enum LoadError: Error, Equatable {
        case missing(key: String)
        case invalidURL(key: String, value: String)
    }

    let apiBaseURL: URL
    /// nil until the app is wired to `iam`.
    let oidcIssuer: URL?
    /// nil until the app is wired to `iam`.
    let oidcClientID: String?
    /// `CFBundleShortVersionString`, sent as `X-App-Version`.
    let appVersion: String

    init(apiBaseURL: URL, oidcIssuer: URL?, oidcClientID: String?, appVersion: String) {
        self.apiBaseURL = apiBaseURL
        self.oidcIssuer = oidcIssuer
        self.oidcClientID = oidcClientID
        self.appVersion = appVersion
    }

    init(info: [String: Any]) throws(LoadError) {
        apiBaseURL = try Self.url(info, "API_BASE_URL")
        let issuer = Self.text(info, "OIDC_ISSUER")
        oidcIssuer = try issuer.map { value throws(LoadError) in
            guard let url = Self.httpURL(value) else { throw .invalidURL(key: "OIDC_ISSUER", value: value) }
            return url
        }
        oidcClientID = Self.text(info, "OIDC_CLIENT_ID")
        appVersion = Self.text(info, "CFBundleShortVersionString") ?? "0"
    }

    static func load(from bundle: Bundle = .main) throws(LoadError) -> AppConfig {
        try AppConfig(info: bundle.infoDictionary ?? [:])
    }

    private static func text(_ info: [String: Any], _ key: String) -> String? {
        guard let value = info[key] as? String else { return nil }
        let trimmed = value.trimmingCharacters(in: .whitespaces)
        return trimmed.isEmpty ? nil : trimmed
    }

    private static func url(_ info: [String: Any], _ key: String) throws(LoadError) -> URL {
        guard let value = text(info, key) else { throw .missing(key: key) }
        guard let url = httpURL(value) else { throw .invalidURL(key: key, value: value) }
        return url
    }

    private static func httpURL(_ value: String) -> URL? {
        guard let url = URL(string: value), let scheme = url.scheme?.lowercased(),
              scheme == "http" || scheme == "https", url.host?.isEmpty == false else { return nil }
        return url
    }
}
