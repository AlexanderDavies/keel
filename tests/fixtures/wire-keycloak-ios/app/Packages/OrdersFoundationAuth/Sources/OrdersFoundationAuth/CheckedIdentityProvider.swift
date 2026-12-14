import Foundation
import OrdersFoundationDiagnostics
import OrdersFoundationNetwork

/// An `IdentityProvider` that asks the identity server for its discovery document before `provider` opens the hosted
/// page. Without the check an unreachable server shows a browser error inside the page, and closing that page looks
/// like the user cancelled. Refreshing and revoking go straight to `provider`.
public struct CheckedIdentityProvider: IdentityProvider {
    private let provider: any IdentityProvider
    private let issuer: URL
    private let transport: any HTTPTransport
    private let log = Log.logger(category: "auth")

    /// `transport` is the plain one: the check carries no token.
    public init(checking provider: any IdentityProvider, issuer: URL, transport: any HTTPTransport) {
        self.provider = provider
        self.issuer = issuer
        self.transport = transport
    }

    /// Throws a `URLError`, without opening the page, when the server gives no answer in 5 seconds or anything but a 2xx.
    public func authorize() async throws -> SessionTokens {
        try await checkServerAnswers()
        return try await provider.authorize()
    }

    public func refresh(refreshToken: String) async throws -> SessionTokens {
        try await provider.refresh(refreshToken: refreshToken)
    }

    public func revoke(refreshToken: String) {
        provider.revoke(refreshToken: refreshToken)
    }

    private func checkServerAnswers() async throws {
        // Never a cached answer: that would say nothing about the server now.
        let request = URLRequest(
            url: issuer.appending(path: ".well-known/openid-configuration"),
            cachePolicy: .reloadIgnoringLocalCacheData,
            timeoutInterval: 5
        )
        let status: Int
        do {
            status = try await transport.send(request).1.statusCode
        } catch {
            let reason = APIError(error)
            if reason == .cancelled { throw AuthError.cancelled }
            log.error("identity server unreachable: \(String(describing: reason), privacy: .public)")
            throw error
        }
        guard !Task.isCancelled else { throw AuthError.cancelled }
        guard (200..<300).contains(status) else {
            log.error("identity server answered \(status, privacy: .public)")
            throw URLError(.badServerResponse)
        }
    }
}
