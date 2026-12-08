import Foundation
import OrdersFoundationNetwork

/// What `AuthorizedTransport` needs from the session.
public protocol BearerTokenSource: Sendable {
    func accessToken() async throws -> String
    /// A new token after the server answered 401 to `rejected`: one refresh, shared by every caller holding it.
    func accessToken(replacing rejected: String) async throws -> String
    func signOut() async
}

/// An `HTTPTransport` that sends the signed-in user's access token as `Authorization: Bearer`. On a 401 it refreshes
/// once and retries once; a second 401 ends the session (guide §9.2). Signed out, it sends nothing and throws
/// `APIError.unauthorized`. The token is never logged.
public struct AuthorizedTransport: HTTPTransport {
    private let base: any HTTPTransport
    private let tokens: any BearerTokenSource

    public init(base: any HTTPTransport, tokens: any BearerTokenSource) {
        self.base = base
        self.tokens = tokens
    }

    public func send(_ request: URLRequest) async throws -> (Data, HTTPURLResponse) {
        let token = try await bearer { try await tokens.accessToken() }
        let first = try await base.send(request.authorized(with: token))
        guard first.1.statusCode == 401 else { return first }
        let fresh = try await bearer { try await tokens.accessToken(replacing: token) }
        let second = try await base.send(request.authorized(with: fresh))
        if second.1.statusCode == 401 {
            await tokens.signOut()
        }
        return second
    }

    private func bearer(_ fetch: () async throws -> String) async throws -> String {
        do {
            return try await fetch()
        } catch AuthError.signedOut {
            throw APIError.unauthorized
        }
    }
}

extension URLRequest {
    /// This request with `Authorization: Bearer <token>`.
    func authorized(with token: String) -> URLRequest {
        var request = self
        request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        return request
    }
}
