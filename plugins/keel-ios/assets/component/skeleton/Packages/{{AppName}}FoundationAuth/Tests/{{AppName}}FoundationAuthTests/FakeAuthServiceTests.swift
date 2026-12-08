import Testing
import {{AppName}}FoundationAuth

struct FakeAuthServiceTests {
    struct Cancelled: Error {}

    @Test func signedIn_accessToken_returnsTheToken() async throws {
        let auth: any AuthService = FakeAuthService(token: "abc")

        #expect(await auth.isSignedIn)
        #expect(try await auth.accessToken() == "abc")
    }

    @Test func signedOut_accessToken_throwsSignedOut() async {
        let auth = FakeAuthService(signedIn: false)

        await #expect(throws: AuthError.signedOut) {
            try await auth.accessToken()
        }
        #expect(await auth.tokenRequests == 1)
    }

    @Test func signInThenOut_changesState() async throws {
        let auth = FakeAuthService(signedIn: false)

        try await auth.signIn()
        #expect(await auth.isSignedIn)
        #expect(await auth.signInCount == 1)
        await auth.signOut()
        #expect(await !auth.isSignedIn)
    }

    @Test func scriptedFailure_failsOnceOnly() async throws {
        let auth = FakeAuthService(signedIn: false)
        await auth.failNext(with: Cancelled())

        await #expect(throws: Cancelled.self) {
            try await auth.signIn()
        }
        try await auth.signIn()
        #expect(await auth.isSignedIn)
    }
}
