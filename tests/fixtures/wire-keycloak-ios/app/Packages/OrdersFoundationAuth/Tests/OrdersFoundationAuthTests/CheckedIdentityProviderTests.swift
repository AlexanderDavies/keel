import Foundation
import OrdersFoundationNetwork
import Testing
@testable import OrdersFoundationAuth

struct CheckedIdentityProviderTests {
    static let tokens = SessionTokens(
        accessToken: "access", expiresAt: Date(timeIntervalSince1970: 1_000), refreshToken: "refresh"
    )

    func make(_ provider: FakeIdentityProvider, _ transport: FakeHTTPTransport) throws -> CheckedIdentityProvider {
        CheckedIdentityProvider(
            checking: provider,
            issuer: try #require(URL(string: "http://localhost:8180/realms/orders")),
            transport: transport
        )
    }

    @Test func serverAnswers_authorize_opensThePageAndReturnsItsTokens() async throws {
        let provider = FakeIdentityProvider(authorize: [.success(Self.tokens)])
        let transport = FakeHTTPTransport([.json("{}")])

        let tokens = try await make(provider, transport).authorize()

        #expect(tokens == Self.tokens)
        #expect(provider.authorizeCount == 1)
        #expect(transport.requests.count == 1)
        let request = try #require(transport.requests.first)
        #expect(request.url?.absoluteString == "http://localhost:8180/realms/orders/.well-known/openid-configuration")
        #expect(request.httpMethod == "GET")
        #expect(request.timeoutInterval == 5)
        #expect(request.cachePolicy == .reloadIgnoringLocalCacheData)
    }

    @Test(arguments: [URLError.Code.cannotConnectToHost, .timedOut, .notConnectedToInternet])
    func noAnswer_authorize_failsWithoutOpeningThePage(_ code: URLError.Code) async throws {
        let provider = FakeIdentityProvider(authorize: [.success(Self.tokens)])
        let checked = try make(provider, FakeHTTPTransport([.failure(URLError(code))]))

        await #expect(throws: URLError(code)) { try await checked.authorize() }

        #expect(provider.authorizeCount == 0)
    }

    @Test(arguments: [302, 404, 503])
    func notA2xx_authorize_failsWithoutOpeningThePage(_ status: Int) async throws {
        let provider = FakeIdentityProvider(authorize: [.success(Self.tokens)])
        let checked = try make(provider, FakeHTTPTransport([.json("{}", status: status)]))

        await #expect(throws: URLError(.badServerResponse)) { try await checked.authorize() }

        #expect(provider.authorizeCount == 0)
    }

    @Test func checkCancelled_authorize_isACancel() async throws {
        let provider = FakeIdentityProvider(authorize: [.success(Self.tokens)])
        let checked = try make(provider, FakeHTTPTransport([.failure(URLError(.cancelled))]))

        await #expect(throws: AuthError.cancelled) { try await checked.authorize() }

        #expect(provider.authorizeCount == 0)
    }

    @Test func taskCancelledAsTheServerAnswers_authorize_isACancel() async throws {
        let provider = FakeIdentityProvider(authorize: [.success(Self.tokens)])
        let checked = try make(provider, FakeHTTPTransport([.json("{}")]))

        let signIn = Task {
            withUnsafeCurrentTask { $0?.cancel() }
            return try await checked.authorize()
        }

        await #expect(throws: AuthError.cancelled) { try await signIn.value }
        #expect(provider.authorizeCount == 0)
    }

    @Test func pageClosed_authorize_isStillACancel() async throws {
        let provider = FakeIdentityProvider(authorize: [.failure(AuthError.cancelled)])
        let checked = try make(provider, FakeHTTPTransport([.json("{}")]))

        await #expect(throws: AuthError.cancelled) { try await checked.authorize() }
    }

    @Test func refreshAndRevoke_makeNoCheck() async throws {
        let provider = FakeIdentityProvider(refresh: [.success(Self.tokens)])
        let transport = FakeHTTPTransport()
        let checked = try make(provider, transport)

        #expect(try await checked.refresh(refreshToken: "old") == Self.tokens)
        checked.revoke(refreshToken: "refresh")

        #expect(provider.refreshes == ["old"])
        #expect(provider.revoked == ["refresh"])
        #expect(transport.requests.isEmpty)
    }
}
