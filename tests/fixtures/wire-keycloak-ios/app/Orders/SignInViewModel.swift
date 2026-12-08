import Foundation
import Observation
import OrdersFoundationAuth
import OrdersFoundationDiagnostics

/// The session as the app shows it (guide §9.3): checking the Keychain at launch, signed out (the sign-in screen),
/// signing in on the identity server's hosted page, signed in (Home). Lives in the app target, beside the composition
/// root, because features reach no Foundation package. Refreshes happen behind `AuthService` and never show here.
@MainActor
@Observable
final class SignInViewModel {
    enum State: Equatable {
        case checking
        case signedOut
        case signingIn
        case signedIn
        case failed(message: LocalizedStringResource)
    }

    private(set) var state: State = .checking

    private let auth: any AuthService
    private let log = Log.logger(category: "auth")

    init(auth: any AuthService) {
        self.auth = auth
    }

    /// Whether a session survived from the last launch.
    func start() async {
        state = await auth.isSignedIn ? .signedIn : .signedOut
    }

    /// Opens the hosted page. Closing it is not a failure; any other error offers another try.
    func signIn() async {
        guard state != .signingIn else { return }
        state = .signingIn
        do {
            try await auth.signIn()
            state = .signedIn
        } catch AuthError.cancelled {
            state = .signedOut
        } catch {
            log.error("sign-in failed: \(String(describing: type(of: error)), privacy: .public)")
            state = .failed(message: "signin.error")
        }
    }

    /// Ends the session: the tokens and the user's local data are wiped.
    func signOut() async {
        await auth.signOut()
        state = .signedOut
    }

    /// Shows sign-in whenever the session ends elsewhere (the server refused a refresh, or a second 401).
    func observe(_ sessionEnded: AsyncStream<Void>) async {
        for await _ in sessionEnded {
            state = .signedOut
        }
    }
}
