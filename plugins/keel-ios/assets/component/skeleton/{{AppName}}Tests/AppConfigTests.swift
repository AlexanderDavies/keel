import Foundation
import Testing
@testable import {{AppName}}

struct AppConfigTests {
    @Test func debugLocalBundle_load_readsTheXcconfigValues() throws {
        let config = try AppConfig.load()

        #expect(config.apiBaseURL.absoluteString.hasPrefix("http://localhost:"))
        #expect(!config.appVersion.isEmpty)
    }

    @Test func debugLocalBundle_infoPlist_allowsPlainHTTPToLocalhostOnly() throws {
        let ats = try #require(Bundle.main.infoDictionary?["NSAppTransportSecurity"] as? [String: Any])
        let domains = try #require(ats["NSExceptionDomains"] as? [String: Any])

        #expect(Array(domains.keys) == ["localhost"])
        #expect(ats["NSAllowsArbitraryLoads"] == nil)
    }

    @Test func allKeys_init_parsesEveryValue() throws {
        let config = try AppConfig(info: [
            "API_BASE_URL": "https://api.example.com",
            "OIDC_ISSUER": "http://localhost:8180/realms/orders",
            "OIDC_CLIENT_ID": " app-ios ",
            "CFBundleShortVersionString": "1.2.3",
        ])

        #expect(config.apiBaseURL == URL(string: "https://api.example.com"))
        #expect(config.oidcIssuer == URL(string: "http://localhost:8180/realms/orders"))
        #expect(config.oidcClientID == "app-ios")
        #expect(config.appVersion == "1.2.3")
    }

    @Test func unwiredSignIn_init_leavesOIDCEmpty() throws {
        let config = try AppConfig(info: ["API_BASE_URL": "http://localhost:8080", "OIDC_ISSUER": "", "OIDC_CLIENT_ID": ""])

        #expect(config.oidcIssuer == nil)
        #expect(config.oidcClientID == nil)
        #expect(config.appVersion == "0")
    }

    @Test func missingBaseURL_init_throwsMissing() {
        #expect(throws: AppConfig.LoadError.missing(key: "API_BASE_URL")) {
            try AppConfig(info: ["API_BASE_URL": "  "])
        }
    }

    @Test func unexpandedBaseURL_init_throwsInvalid() {
        // An xcconfig URL written with a plain double slash is cut at the slashes: "http:".
        #expect(throws: AppConfig.LoadError.invalidURL(key: "API_BASE_URL", value: "http:")) {
            try AppConfig(info: ["API_BASE_URL": "http:"])
        }
    }

    @Test func nonHTTPIssuer_init_throwsInvalid() {
        #expect(throws: AppConfig.LoadError.invalidURL(key: "OIDC_ISSUER", value: "ftp://idp")) {
            try AppConfig(info: ["API_BASE_URL": "http://localhost:8080", "OIDC_ISSUER": "ftp://idp"])
        }
    }
}
