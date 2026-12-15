import Foundation
import Testing
import OrdersDataHome
import OrdersFeatureHome
import OrdersFoundationAuth
import OrdersFoundationNetwork
import OrdersFoundationStorage
@testable import Orders

@MainActor
struct AppEnvironmentTests {
    struct Broken: Error {}
    struct NotReady: Error {}

    static let config = AppConfig(
        apiBaseURL: URL(fileURLWithPath: "/"),
        oidcIssuer: URL(string: "http://localhost:8180/realms/orders"),
        oidcClientID: "app-ios",
        appVersion: "1"
    )

    static let pingOK = FakeHTTPTransport.Reply.json(#"{"data": {"status": "ok"}, "errors": null, "traceId": "t-1"}"#)

    func start(
        _ config: AppConfig = Self.config,
        scheme: String = "com.example.orders.app",
        keyStorage: InMemoryKeyStorage = InMemoryKeyStorage(),
        defaults: UserDefaults = Self.launchedBefore(),
        transport: FakeHTTPTransport = FakeHTTPTransport()
    ) -> AppStartup {
        AppStartup.start(loadConfig: { config }, openDatabase: { try AppDatabase.inMemory() }, keyStorage: keyStorage,
                         defaults: defaults, scheme: scheme, makeTransport: { _ in transport })
    }

    /// A throwaway `UserDefaults` suite, as after a fresh install.
    static func freshInstall() -> UserDefaults {
        let name = "test.\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: name) ?? .standard
        defaults.removePersistentDomain(forName: name)
        return defaults
    }

    /// The same, for an install that has launched before.
    static func launchedBefore() -> UserDefaults {
        let defaults = freshInstall()
        defaults.set(true, forKey: KeychainTokenStore.installedMarker)
        return defaults
    }

    func ready(_ startup: AppStartup) throws -> AppEnvironment {
        guard case let .ready(environment) = startup else {
            throw NotReady()
        }
        return environment
    }

    func temporaryFolder() throws -> URL {
        let folder = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        return folder
    }

    @Test func appBundle_live_isReadyWithTheMigratedStore() async throws {
        let folder = try temporaryFolder()
        defer { try? FileManager.default.removeItem(at: folder) }

        let startup = AppStartup.live(bundle: .main, databaseFolder: folder, defaults: Self.launchedBefore())

        guard case let .ready(environment) = startup else {
            Issue.record("expected ready, got \(startup)")
            return
        }
        #expect(environment.config.apiBaseURL.absoluteString.hasPrefix("http://localhost:"))
        #expect(environment.config.oidcIssuer?.absoluteString.hasPrefix("http://localhost:") == true)
        #expect(environment.config.oidcIssuer?.path().hasPrefix("/realms/") == true)
        #expect(environment.config.oidcClientID?.hasSuffix("-ios") == true)
        #expect(environment.deepLinks.scheme == "com.example.orders.app")
        #expect(FileManager.default.fileExists(atPath: folder.appending(path: AppStartup.databaseName).path))
        #expect(try await environment.statusRepository.latest() == nil)
    }

    @Test func missingConfig_start_failsWithTheConfigError() {
        let startup = AppStartup.start(
            loadConfig: { () throws(AppConfig.LoadError) -> AppConfig in throw .missing(key: "API_BASE_URL") },
            openDatabase: { try AppDatabase.inMemory() },
            keyStorage: InMemoryKeyStorage(), defaults: Self.launchedBefore(),
            scheme: "com.example.orders.app"
        )

        #expect(startup.failure == .config(.missing(key: "API_BASE_URL")))
    }

    @Test func unopenableStore_start_failsWithStorage() {
        let startup = AppStartup.start(
            loadConfig: { Self.config },
            openDatabase: { throw Broken() },
            keyStorage: InMemoryKeyStorage(), defaults: Self.launchedBefore(),
            scheme: "com.example.orders.app"
        )

        #expect(startup.failure == .storage)
    }

    @Test func databaseFolderIsAFile_live_failsWithStorage() throws {
        let folder = try temporaryFolder()
        defer { try? FileManager.default.removeItem(at: folder) }
        let file = folder.appending(path: "not-a-folder")
        try Data().write(to: file)

        #expect(AppStartup.live(bundle: .main, databaseFolder: file, defaults: Self.launchedBefore()).failure == .storage)
    }

    @Test func failure_message_isUserCopy() {
        #expect(String(localized: StartupError.storage.message) == "The app couldn't open its local data. Restart it to try again.")
        #expect(String(localized: StartupError.config(.missing(key: "API_BASE_URL")).message)
                == "The app is misconfigured (API_BASE_URL). Install a corrected build.")
        #expect(String(localized: StartupError.config(.invalidURL(key: "OIDC_ISSUER", value: "x")).message)
                == "The app is misconfigured (OIDC_ISSUER). Install a corrected build.")
    }

    @Test func ready_failure_isNil() throws {
        #expect(start().failure == nil)
    }

    @Test func noSignInConfig_start_failsNamingTheSetting() {
        let noIssuer = AppConfig(apiBaseURL: Self.config.apiBaseURL, oidcIssuer: nil, oidcClientID: "app-ios", appVersion: "1")
        let noClient = AppConfig(apiBaseURL: Self.config.apiBaseURL, oidcIssuer: Self.config.oidcIssuer, oidcClientID: nil,
                                 appVersion: "1")

        #expect(start(noIssuer).failure == .config(.missing(key: "OIDC_ISSUER")))
        #expect(start(noClient).failure == .config(.missing(key: "OIDC_CLIENT_ID")))
        #expect(start(scheme: "").failure == .config(.missing(key: "PRODUCT_BUNDLE_IDENTIFIER")))
    }

    /// The Keychain outlives a deleted app: a reinstall's first launch forgets the previous install's session.
    @Test func freshInstall_start_isSignedOut() async throws {
        let keyStorage = InMemoryKeyStorage()
        try KeychainTokenStore(storage: keyStorage).save(
            SessionTokens(accessToken: "access-1", expiresAt: .distantFuture, refreshToken: "refresh-1")
        )
        let environment = try ready(start(keyStorage: keyStorage, defaults: Self.freshInstall()))

        #expect(await !environment.auth.isSignedIn)
        #expect(try KeychainTokenStore(storage: keyStorage).load() == nil)
    }

    /// `GET /v1/ping` needs no sign-in: it goes out on the plain transport, never with a token.
    @Test func signedIn_ping_goesOutWithoutAToken() async throws {
        let keyStorage = InMemoryKeyStorage()
        try KeychainTokenStore(storage: keyStorage).save(
            SessionTokens(accessToken: "access-1", expiresAt: .distantFuture, refreshToken: "refresh-1")
        )
        let transport = FakeHTTPTransport([Self.pingOK])
        let environment = try ready(start(keyStorage: keyStorage, transport: transport))

        #expect(await environment.auth.isSignedIn)
        #expect(try await environment.homeClient.ping().isOK)

        #expect(transport.requests.map(\.url?.lastPathComponent) == ["ping"])
        #expect(transport.requests.first?.value(forHTTPHeaderField: "Authorization") == nil)
    }

    @Test func signedOut_ping_stillAnswers() async throws {
        let transport = FakeHTTPTransport([Self.pingOK])
        let environment = try ready(start(transport: transport))

        #expect(await !environment.auth.isSignedIn)
        #expect(try await environment.homeClient.ping().isOK)
        #expect(transport.requests.count == 1)
    }

    /// Signed in with an expired access token, which only the identity server can renew: ping asks for no token, so no
    /// refresh stands in its way (on `AuthorizedTransport` it would wait on one, and fail while that server is down).
    @Test func expiredSession_ping_answersWithoutAToken() async throws {
        let keyStorage = InMemoryKeyStorage()
        try KeychainTokenStore(storage: keyStorage).save(
            SessionTokens(accessToken: "expired", expiresAt: .distantPast, refreshToken: "refresh-1")
        )
        let transport = FakeHTTPTransport([Self.pingOK])
        let environment = try ready(start(keyStorage: keyStorage, transport: transport))

        #expect(try await environment.homeClient.ping().isOK)

        #expect(transport.requests.map(\.url?.lastPathComponent) == ["ping"])
        #expect(transport.requests.first?.value(forHTTPHeaderField: "Authorization") == nil)
        #expect(await environment.auth.isSignedIn)
    }

    /// The composition root puts the check in front of AppAuth: nothing answers, so no hosted page opens.
    @Test func identityServerDown_signIn_asksTheIssuerAndFails() async throws {
        let transport = FakeHTTPTransport([.failure(URLError(.cannotConnectToHost))])
        let environment = try ready(start(transport: transport))

        await #expect(throws: URLError(.cannotConnectToHost)) { try await environment.auth.signIn() }

        #expect(transport.requests.map(\.url?.absoluteString)
                == ["http://localhost:8180/realms/orders/.well-known/openid-configuration"])
    }

    @Test func signOut_wipesUserDataAndEndsTheSession() async throws {
        let environment = try ready(start())
        try await environment.statusRepository.save(.sample)
        var ended = environment.sessionEnded.makeAsyncIterator()

        await environment.auth.signOut()

        #expect(try await environment.statusRepository.latest() == nil)
        #expect(await ended.next() != nil)
    }

    @Test func factory_home_startsLoadingAndLoadsFromTheEnvironment() async throws {
        let environment = AppEnvironment(
            config: Self.config,
            auth: FakeAuthService(),
            sessionEnded: AsyncStream { $0.finish() },
            homeClient: FakeHomeClient([.status(.sample)]),
            statusRepository: FakeStatusRepository(),
            deepLinks: DeepLinkHandler(scheme: "com.example.orders.app")
        )
        let model = ViewModelFactory(environment: environment).home()

        #expect(model.state == .loading)
        await model.load()
        guard case .loaded(_, offline: false) = model.state else {
            Issue.record("expected loaded, got \(model.state)")
            return
        }
        #expect(ViewModelFactory(environment: environment).signIn().state == .checking)
    }
}

@MainActor
struct LifecycleCoordinatorTests {
    final class Counter {
        var count = 0
    }

    @Test func launchActive_handle_doesNotRefresh() async {
        let counter = Counter()
        let lifecycle = LifecycleCoordinator { counter.count += 1 }

        await lifecycle.handle(.active)
        await lifecycle.handle(.inactive)
        await lifecycle.handle(.active)

        #expect(counter.count == 0)
    }

    @Test func backFromBackground_handle_refreshesOnce() async {
        let counter = Counter()
        let lifecycle = LifecycleCoordinator { counter.count += 1 }

        await lifecycle.handle(.active)
        await lifecycle.handle(.background)
        await lifecycle.handle(.inactive)
        await lifecycle.handle(.active)
        await lifecycle.handle(.active)

        #expect(counter.count == 1)
    }
}
