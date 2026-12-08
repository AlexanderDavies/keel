import Foundation
import OrdersFoundationAuth
import Testing
@testable import Orders

@MainActor
struct SignInViewModelTests {
    struct Unreachable: Error {}

    @Test func storedSession_start_isSignedIn() async {
        let model = SignInViewModel(auth: FakeAuthService(signedIn: true))

        #expect(model.state == .checking)
        await model.start()

        #expect(model.state == .signedIn)
    }

    @Test func noSession_start_isSignedOut() async {
        let model = SignInViewModel(auth: FakeAuthService(signedIn: false))

        await model.start()

        #expect(model.state == .signedOut)
    }

    @Test func signIn_succeeds_isSignedIn() async {
        let auth = FakeAuthService(signedIn: false)
        let model = SignInViewModel(auth: auth)

        await model.signIn()

        #expect(model.state == .signedIn)
        #expect(await auth.signInCount == 1)
    }

    @Test func pageClosed_signIn_isSignedOutWithoutAnError() async {
        let auth = FakeAuthService(signedIn: false)
        await auth.failNext(with: AuthError.cancelled)
        let model = SignInViewModel(auth: auth)

        await model.signIn()

        #expect(model.state == .signedOut)
    }

    @Test func serverUnreachable_signIn_showsTheErrorAndCanRetry() async {
        let auth = FakeAuthService(signedIn: false)
        await auth.failNext(with: Unreachable())
        let model = SignInViewModel(auth: auth)

        await model.signIn()
        #expect(model.state == .failed(message: "signin.error"))
        #expect(String(localized: "signin.error") == "Couldn't sign in. Check your connection and try again.")
        await model.signIn()

        #expect(model.state == .signedIn)
    }

    @Test func signOut_endsTheSession() async {
        let auth = FakeAuthService(signedIn: true)
        let model = SignInViewModel(auth: auth)
        await model.start()

        await model.signOut()

        #expect(model.state == .signedOut)
        #expect(await !auth.isSignedIn)
    }

    @Test func sessionEnded_observe_showsSignIn() async {
        let model = SignInViewModel(auth: FakeAuthService(signedIn: true))
        await model.start()
        let (events, ended) = AsyncStream.makeStream(of: Void.self)

        ended.yield()
        ended.finish()
        await model.observe(events)

        #expect(model.state == .signedOut)
    }
}
