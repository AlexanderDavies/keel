import AppAuth
import Foundation
import OrdersFoundationDiagnostics
import OrdersFoundationNetwork
import OrdersFoundationStorage
import UIKit

/// The app's `AuthService`: AppAuth's Authorization Code + PKCE (S256) on Keycloak's hosted page, in an ephemeral
/// browser session, with the session in the Keychain. The logic is `SessionAuthService`'s (tested with a fake
/// provider); this file is the thin AppAuth adapter, checked by the sign-in UI test, not unit tests.
public struct AppAuthService: AuthService, BearerTokenSource {
    private let session: SessionAuthService

    /// `issuer` is `OIDC_ISSUER` (`…/realms/<realm>`), `clientID` is `OIDC_CLIENT_ID`, `redirectURL` is
    /// `<bundle id>:/oauth2redirect` (the realm client's only redirect URI). `transport` sends the check that the
    /// identity server answers before the hosted page opens (`CheckedIdentityProvider`); it carries no token.
    public init(
        issuer: URL,
        clientID: String,
        redirectURL: URL,
        keyStorage: any KeyStorage,
        transport: any HTTPTransport,
        onSignOut: @escaping @Sendable () async -> Void
    ) {
        let provider = CheckedIdentityProvider(
            checking: AppAuthProvider(issuer: issuer, clientID: clientID, redirectURL: redirectURL),
            issuer: issuer,
            transport: transport
        )
        session = SessionAuthService(provider: provider, store: KeychainTokenStore(storage: keyStorage), onSignOut: onSignOut)
    }

    public var isSignedIn: Bool {
        get async { await session.isSignedIn }
    }

    public func accessToken() async throws -> String {
        try await session.accessToken()
    }

    public func accessToken(replacing rejected: String) async throws -> String {
        try await session.accessToken(replacing: rejected)
    }

    public func signIn() async throws {
        try await session.signIn()
    }

    public func signOut() async {
        await session.signOut()
    }
}

/// AppAuth against Keycloak's OpenID Connect endpoints under the issuer (`/protocol/openid-connect/…`, as its discovery
/// document lists them). AppAuth calls back on the main queue.
struct AppAuthProvider: IdentityProvider {
    let issuer: URL
    let clientID: String
    let redirectURL: URL
    private let log = Log.logger(category: "auth")

    init(issuer: URL, clientID: String, redirectURL: URL) {
        self.issuer = issuer
        self.clientID = clientID
        self.redirectURL = redirectURL
    }

    private func endpoint(_ name: String) -> URL {
        issuer.appending(path: "protocol/openid-connect/\(name)")
    }

    /// With `issuer` set, AppAuth checks the ID token's `iss` against it (it skips that check when `issuer` is nil).
    private var configuration: OIDServiceConfiguration {
        OIDServiceConfiguration(authorizationEndpoint: endpoint("auth"), tokenEndpoint: endpoint("token"), issuer: issuer)
    }

    func authorize() async throws -> SessionTokens {
        try await authorizeOnMain()
    }

    /// The hosted page in an ephemeral session: no cookie is shared with Safari or kept for the next sign-in, and iOS
    /// shows no "wants to use … to sign in" prompt. The request carries a PKCE S256 challenge, `state` and `nonce`.
    @MainActor
    private func authorizeOnMain() async throws -> SessionTokens {
        guard let presenter = Self.presenter(),
              let agent = OIDExternalUserAgentIOS(presenting: presenter, prefersEphemeralSession: true) else {
            throw URLError(.cannotLoadFromNetwork)
        }
        let request = OIDAuthorizationRequest(
            configuration: configuration, clientId: clientID, clientSecret: nil, scopes: [OIDScopeOpenID],
            redirectURL: redirectURL, responseType: OIDResponseTypeCode, additionalParameters: nil
        )
        return try await withCheckedThrowingContinuation { continuation in
            Self.flow = OIDAuthState.authState(byPresenting: request, externalUserAgent: agent) { state, error in
                Self.flow = nil
                continuation.resume(with: Self.tokens(state?.lastTokenResponse, error))
            }
        }
    }

    func refresh(refreshToken: String) async throws -> SessionTokens {
        let request = OIDTokenRequest(
            configuration: configuration, grantType: OIDGrantTypeRefreshToken, authorizationCode: nil,
            redirectURL: nil, clientID: clientID, clientSecret: nil, scope: nil, refreshToken: refreshToken,
            codeVerifier: nil, additionalParameters: nil
        )
        return try await withCheckedThrowingContinuation { continuation in
            OIDAuthorizationService.perform(request) { response, error in
                continuation.resume(with: Self.tokens(response, error))
            }
        }
    }

    /// RFC 7009 revocation at Keycloak: the refresh token, and with it the server-side session, ends now rather than
    /// at its idle timeout. Best effort: a failure is logged and the local sign-out stands.
    func revoke(refreshToken: String) {
        var request = URLRequest(url: endpoint("revoke"), timeoutInterval: 15)
        request.httpMethod = "POST"
        request.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
        var form = URLComponents()
        form.queryItems = [
            URLQueryItem(name: "client_id", value: clientID),
            URLQueryItem(name: "token", value: refreshToken),
            URLQueryItem(name: "token_type_hint", value: "refresh_token"),
        ]
        request.httpBody = Data((form.percentEncodedQuery ?? "").utf8)
        let log = log
        Task.detached {
            do {
                let (_, response) = try await URLSession(configuration: .ephemeral).data(for: request)
                if let status = (response as? HTTPURLResponse)?.statusCode, status != 200 {
                    log.error("token revocation answered \(status, privacy: .public)")
                }
            } catch {
                log.error("token revocation failed: \(String(describing: type(of: error)), privacy: .public)")
            }
        }
    }

    /// The flow in progress: AppAuth needs it kept until it calls back.
    @MainActor private static var flow: (any OIDExternalUserAgentSession)?

    /// The top view controller of the foreground window: AppAuth presents the hosted page from it.
    @MainActor
    private static func presenter() -> UIViewController? {
        // The window comes only from UIKit's application object; nothing here is a dependency to inject.
        let scenes = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene } // swiftlint:disable:this no_shared
        let window = scenes.first { $0.activationState == .foregroundActive }?.keyWindow ?? scenes.first?.keyWindow
        var top = window?.rootViewController
        while let presented = top?.presentedViewController {
            top = presented
        }
        return top
    }

    /// AppAuth's answer as `SessionTokens`, or the error the session understands: the page closed → `cancelled`; the
    /// server refused the grant → `signedOut`; no connection → the `URLError`.
    private static func tokens(_ response: OIDTokenResponse?, _ error: (any Error)?) -> Result<SessionTokens, any Error> {
        if let response, let accessToken = response.accessToken {
            return .success(SessionTokens(
                accessToken: accessToken,
                expiresAt: response.accessTokenExpirationDate ?? Date(),
                refreshToken: response.refreshToken
            ))
        }
        guard let error = error as NSError? else { return .failure(URLError(.badServerResponse)) }
        if error.domain == OIDGeneralErrorDomain,
           [OIDErrorCode.userCanceledAuthorizationFlow.rawValue, OIDErrorCode.programCanceledAuthorizationFlow.rawValue]
               .contains(error.code) {
            return .failure(AuthError.cancelled)
        }
        if error.domain == OIDOAuthTokenErrorDomain {
            return .failure(AuthError.signedOut)
        }
        if let underlying = error.userInfo[NSUnderlyingErrorKey] as? URLError {
            return .failure(underlying)
        }
        return .failure(error)
    }
}
