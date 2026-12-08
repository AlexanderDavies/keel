import Foundation
import Testing
import {{AppName}}FeatureHome
@testable import {{AppName}}

struct DeepLinkHandlerTests {
    let handler = DeepLinkHandler(scheme: "{{bundle_id}}")

    func route(_ string: String) throws -> HomeRoute? {
        handler.route(for: try #require(URL(string: string)))
    }

    @Test func homeLink_route_isHome() throws {
        #expect(try route("{{bundle_id}}://home") == .home)
        #expect(try route("{{bundle_id}}://HOME/") == .home)
    }

    @Test func otherScheme_route_isIgnored() throws {
        #expect(try route("https://home") == nil)
        #expect(try route("com.example.other://home") == nil)
    }

    @Test func oauthRedirect_route_isLeftToSignIn() throws {
        #expect(try route("{{bundle_id}}:/oauth2redirect?code=abc") == nil)
        #expect(try route("{{bundle_id}}://oauth2redirect?code=abc") == nil)
    }

    @Test func unknownHost_route_isIgnored() throws {
        #expect(try route("{{bundle_id}}://settings") == nil)
        #expect(try route("{{bundle_id}}:") == nil)
    }

    @Test func appBundle_infoPlist_registersTheBundleIdScheme() throws {
        let types = try #require(Bundle.main.infoDictionary?["CFBundleURLTypes"] as? [[String: Any]])
        let schemes = types.flatMap { $0["CFBundleURLSchemes"] as? [String] ?? [] }

        #expect(schemes == ["{{bundle_id}}"])
    }
}
