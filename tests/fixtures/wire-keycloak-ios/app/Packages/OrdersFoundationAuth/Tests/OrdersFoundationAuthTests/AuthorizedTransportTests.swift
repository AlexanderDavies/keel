import Foundation
import OrdersFoundationNetwork
import Testing
@testable import OrdersFoundationAuth

struct AuthorizedTransportTests {
    /// A `BearerTokenSource` that hands out `token-1`, `token-2`, … and records what it was asked.
    actor Tokens: BearerTokenSource {
        private var issued = 1
        private let signedIn: Bool
        private(set) var replaced: [String] = []
        private(set) var signOuts = 0

        init(signedIn: Bool = true) {
            self.signedIn = signedIn
        }

        func accessToken() async throws -> String {
            guard signedIn else { throw AuthError.signedOut }
            return "token-\(issued)"
        }

        func accessToken(replacing rejected: String) async throws -> String {
            replaced.append(rejected)
            issued += 1
            return try await accessToken()
        }

        func signOut() async {
            signOuts += 1
        }
    }

    /// A call that needs sign-in: one that needs none (`GET /v1/ping`) never goes out on this transport.
    static let request = URLRequest(url: URL(string: "http://localhost:8081/v1/orders")!)

    func bearer(_ request: URLRequest) -> String? {
        request.value(forHTTPHeaderField: "Authorization")
    }

    @Test func signedIn_send_addsTheBearerToken() async throws {
        let base = FakeHTTPTransport([.json("{}")])
        let tokens = Tokens()

        let (_, response) = try await AuthorizedTransport(base: base, tokens: tokens).send(Self.request)

        #expect(response.statusCode == 200)
        #expect(base.requests.map(bearer) == ["Bearer token-1"])
        #expect(await tokens.replaced == [])
    }

    @Test func unauthorized_send_refreshesOnceAndRetriesOnce() async throws {
        let base = FakeHTTPTransport([.json("{}", status: 401), .json("{}")])
        let tokens = Tokens()

        let (_, response) = try await AuthorizedTransport(base: base, tokens: tokens).send(Self.request)

        #expect(response.statusCode == 200)
        #expect(base.requests.map(bearer) == ["Bearer token-1", "Bearer token-2"])
        #expect(await tokens.replaced == ["token-1"])
        #expect(await tokens.signOuts == 0)
    }

    @Test func unauthorizedTwice_send_signsOutAndReturnsThe401() async throws {
        let base = FakeHTTPTransport([.json("{}", status: 401), .json("{}", status: 401)])
        let tokens = Tokens()

        let (_, response) = try await AuthorizedTransport(base: base, tokens: tokens).send(Self.request)

        #expect(response.statusCode == 401)
        #expect(base.requests.count == 2)
        #expect(await tokens.signOuts == 1)
    }

    @Test func unauthorizedTwice_fetch_isAPIErrorUnauthorized() async {
        let base = FakeHTTPTransport([.json("{}", status: 401), .json("{}", status: 401)])
        let transport = AuthorizedTransport(base: base, tokens: Tokens())

        await #expect(throws: APIError.unauthorized) {
            let _: [String: String] = try await transport.fetch(Self.request)
        }
    }

    @Test func signedOut_send_throwsUnauthorizedWithoutSending() async {
        let base = FakeHTTPTransport([.json("{}")])

        await #expect(throws: APIError.unauthorized) {
            try await AuthorizedTransport(base: base, tokens: Tokens(signedIn: false)).send(Self.request)
        }
        #expect(base.requests.isEmpty)
    }

    @Test func otherFailure_send_passesThrough() async throws {
        let base = FakeHTTPTransport([.json("{}", status: 503)])
        let tokens = Tokens()

        let (_, response) = try await AuthorizedTransport(base: base, tokens: tokens).send(Self.request)

        #expect(response.statusCode == 503)
        #expect(base.requests.count == 1)
        #expect(await tokens.replaced == [])
    }

    @Test func request_authorized_keepsItsOtherHeaders() {
        var request = Self.request
        request.setValue("1.0", forHTTPHeaderField: "X-App-Version")

        let authorized = request.authorized(with: "abc")

        #expect(authorized.value(forHTTPHeaderField: "Authorization") == "Bearer abc")
        #expect(authorized.value(forHTTPHeaderField: "X-App-Version") == "1.0")
    }
}
