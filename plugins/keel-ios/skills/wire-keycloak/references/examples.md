# wire-keycloak — the worked example

The files `keel-ios:wire-keycloak` writes or changes, for the app `app` (bundle `com.example.orders.app`, `AppName` `Orders`) calling `api` in the project `orders`, Keycloak on 8180. Keel keeps the same files in `tests/fixtures/wire-keycloak-ios/` and its tests check they match. Substitute the literals as the skill says. Paths under `app/` are relative to the app folder; `iam/realm-additions.json` is the client to append to the realm file's `clients`.

## `iam/realm-additions.json`

```json
{
  "clients": [
    {
      "clientId": "app-ios",
      "name": "app (iOS app)",
      "description": "The iOS app in app/: signs users in on the hosted page and calls the api server.",
      "enabled": true,
      "protocol": "openid-connect",
      "publicClient": true,
      "standardFlowEnabled": true,
      "implicitFlowEnabled": false,
      "directAccessGrantsEnabled": false,
      "serviceAccountsEnabled": false,
      "frontchannelLogout": false,
      "fullScopeAllowed": false,
      "redirectUris": [
        "com.example.orders.app:/oauth2redirect"
      ],
      "webOrigins": [],
      "attributes": {
        "pkce.code.challenge.method": "S256",
        "post.logout.redirect.uris": "com.example.orders.app:/oauth2redirect"
      },
      "defaultClientScopes": [
        "basic",
        "roles",
        "api-api"
      ],
      "optionalClientScopes": []
    }
  ]
}
```

## `app/CLAUDE.md`

```markdown
## Project notes


- Signs in through the Keycloak realm in `../iam` with the public client `app-ios`: Authorization Code + PKCE (S256)
  on Keycloak's hosted page, in an ephemeral browser session, redirect `com.example.orders.app:/oauth2redirect`. The
  app has no password field and no secret. Tokens live only in the Keychain (`KeychainTokenStore`);
  `AuthorizedTransport` sends the bearer token, refreshes once on a 401 and retries once, and a second 401 signs out.
  Before the hosted page opens, `CheckedIdentityProvider` checks that Keycloak answers (its discovery document, 5 s):
  if not, sign-in fails with the app's error instead of a browser error page that looks like a cancel when closed.
  Sign-out wipes the session and every Data package's user data (`wipeUserData()`) and revokes the refresh token.
  The user is the token's `sub`: the server reads it from the token, and the app never sends a user id.
- Calls that need no sign-in go out on the plain transport, never `AuthorizedTransport`: `GET /v1/ping` carries no
  token, so a Keycloak outage can't hide the server status on Home. A call that needs sign-in takes the authorized one.
- Debug-Local: `OIDC_ISSUER` is `http://localhost:8180/realms/orders`, `OIDC_CLIENT_ID` is `app-ios`. The sign-in UI
  test (`OrdersAppUITests/SignInTests`, as `dev-user`) runs with `KEEL_IOS_SIGNIN_TESTS=1 ./scripts/coverage.sh`
  after `../dev.sh up` and `./gradlew bootRun` in `../api`.
```

## `app/Config/Debug-Local.xcconfig`

```
// Debug-Local: the simulator against the local stack (`../dev.sh up`). Non-secret and checked in; read into
// AppConfig through Info.plist. URLs are written http:/$()/host because an xcconfig line ends at a double slash.
API_BASE_URL = http:/$()/localhost:8081
// Sign-in: the realm on ../iam's Keycloak and this app's public client (no secret: Authorization Code + PKCE).
OIDC_ISSUER = http:/$()/localhost:8180/realms/orders
OIDC_CLIENT_ID = app-ios
// Only Debug-Local allows plain HTTP, and only to localhost (the ATS exception in Info.plist).
INFOPLIST_PREPROCESSOR_DEFINITIONS = KEEL_ATS_LOCALHOST=1
```

## `app/Orders/AppEnvironment.swift`

```swift
import Foundation
import OrdersDataHome
import OrdersFoundationAuth
import OrdersFoundationDiagnostics
import OrdersFoundationNetwork
import OrdersFoundationStorage
import OrdersFoundationUtilities

/// The composition root (guide §4.3): the one place concrete types are chosen and wired, once, from `AppConfig`.
/// Tests and previews build it from fakes.
struct AppEnvironment: Sendable {
    let config: AppConfig
    let auth: any AuthService
    /// Yields each time the session ends (signed out here, or ended by the identity server): RootView shows sign-in.
    let sessionEnded: AsyncStream<Void>
    let homeClient: any HomeClient
    let statusRepository: any StatusRepository
    let deepLinks: DeepLinkHandler
}

/// Why the app could not start: shown on a startup-error screen, never a crash.
enum StartupError: Error, Equatable {
    case config(AppConfig.LoadError)
    case storage

    var message: LocalizedStringResource {
        switch self {
        case let .config(.missing(key)), let .config(.invalidURL(key, _)):
            "startup.error.config \(key)"
        case .storage:
            "startup.error.storage"
        }
    }
}

/// The app at launch: ready with its environment, or failed with the reason.
enum AppStartup {
    case ready(AppEnvironment)
    case failed(StartupError)

    static let databaseName = "Orders.sqlite"

    /// The app as shipped: `AppConfig` from `bundle`, the database in `databaseFolder` (Application Support by
    /// default), the session in the Keychain (forgotten on an install's first launch), the URL scheme (and sign-in
    /// redirect) from the bundle id.
    static func live(bundle: Bundle = .main, databaseFolder: URL? = nil, defaults: UserDefaults = .standard)
        -> AppStartup {
        start(
            loadConfig: { () throws(AppConfig.LoadError) -> AppConfig in try AppConfig.load(from: bundle) },
            openDatabase: {
                let folder = try databaseFolder ?? FileManager.default.url(
                    for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true
                )
                try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
                return try AppDatabase(path: folder.appending(path: databaseName).path)
            },
            keyStorage: KeychainKeyStorage(service: bundle.bundleIdentifier ?? ""),
            defaults: defaults,
            scheme: bundle.bundleIdentifier ?? ""
        )
    }

    /// Builds every dependency once; a failure becomes `.failed`, logged. `makeTransport` builds the plain transport that
    /// API calls and the sign-in check go out on.
    static func start(
        loadConfig: () throws(AppConfig.LoadError) -> AppConfig,
        openDatabase: () throws -> AppDatabase,
        keyStorage: any KeyStorage,
        defaults: UserDefaults,
        scheme: String,
        makeTransport: (AppConfig) -> any HTTPTransport = { URLSessionHTTPTransport(appVersion: $0.appVersion) }
    ) -> AppStartup {
        let log = Log.logger(category: "startup")
        let config: AppConfig
        do {
            config = try loadConfig()
        } catch {
            log.error("startup failed: config \(String(describing: error), privacy: .public)")
            return .failed(.config(error))
        }
        // Sign-in (../iam): the public client's issuer and id, and the redirect `<bundle id>:/oauth2redirect`.
        guard let issuer = config.oidcIssuer, let clientID = config.oidcClientID,
              let redirect = URL(string: "\(scheme):/oauth2redirect"), !scheme.isEmpty else {
            let key = config.oidcIssuer == nil ? "OIDC_ISSUER" : config.oidcClientID == nil ? "OIDC_CLIENT_ID"
                : "PRODUCT_BUNDLE_IDENTIFIER"
            log.error("startup failed: config \(key, privacy: .public) missing")
            return .failed(.config(.missing(key: key)))
        }
        let database: AppDatabase
        do {
            database = try openDatabase()
            try database.register(HomeMigrations.all)
        } catch {
            log.error("startup failed: storage \(String(describing: error), privacy: .public)")
            return .failed(.storage)
        }
        let statusRepository = GRDBStatusRepository(database: database)
        // The Keychain outlives a deleted app: a reinstall starts signed out, never as the previous user.
        do {
            try KeychainTokenStore(storage: keyStorage).forgetPreviousInstall(defaults: defaults)
        } catch {
            log.error("startup: old session not cleared \(String(describing: error), privacy: .public)")
        }
        let (sessionEnded, ended) = AsyncStream.makeStream(of: Void.self)
        let transport = makeTransport(config)
        // Signing out wipes the session (AppAuthService) and then every Data package's user data (guide §6.6).
        let auth = AppAuthService(
            issuer: issuer, clientID: clientID, redirectURL: redirect, keyStorage: keyStorage, transport: transport
        ) {
            do {
                try await statusRepository.wipeUserData()
            } catch {
                // GRDBStatusRepository logged the failure (`home.store`); the session is gone either way.
            }
            ended.yield()
        }
        // A call that needs no sign-in goes out on `transport`, never with a token, so an identity-server outage cannot
        // hide it: Home's `GET /v1/ping` is one. A client whose calls need sign-in also takes
        // `AuthorizedTransport(base: transport, tokens: auth)` for those calls only.
        return .ready(AppEnvironment(
            config: config,
            auth: auth,
            sessionEnded: sessionEnded,
            homeClient: URLSessionHomeClient(baseURL: config.apiBaseURL, transport: transport, clock: SystemClock()),
            statusRepository: statusRepository,
            deepLinks: DeepLinkHandler(scheme: scheme)
        ))
    }

    /// The reason the app could not start, or nil when it is ready.
    var failure: StartupError? {
        if case let .failed(error) = self {
            return error
        }
        return nil
    }
}
```

## `app/Orders/Localizable.xcstrings`

```json
{
  "sourceLanguage": "en",
  "strings": {
    "signin.button": {
      "comment": "The button that opens the identity server's sign-in page.",
      "extractionState": "manual",
      "localizations": {
        "en": {
          "stringUnit": {
            "state": "translated",
            "value": "Sign in"
          }
        }
      }
    },
    "signin.error": {
      "comment": "Shown when sign-in failed for any reason but the user closing the page.",
      "extractionState": "manual",
      "localizations": {
        "en": {
          "stringUnit": {
            "state": "translated",
            "value": "Couldn't sign in. Check your connection and try again."
          }
        }
      }
    },
    "signin.message": {
      "comment": "Under the sign-in title: what signing in does.",
      "extractionState": "manual",
      "localizations": {
        "en": {
          "stringUnit": {
            "state": "translated",
            "value": "Sign in to see your data. You'll continue on the sign-in page."
          }
        }
      }
    },
    "signin.signOut": {
      "comment": "The toolbar button that ends the session and removes the user's data from this device.",
      "extractionState": "manual",
      "localizations": {
        "en": {
          "stringUnit": {
            "state": "translated",
            "value": "Sign out"
          }
        }
      }
    },
    "signin.title": {
      "comment": "The title of the signed-out screen.",
      "extractionState": "manual",
      "localizations": {
        "en": {
          "stringUnit": {
            "state": "translated",
            "value": "Welcome"
          }
        }
      }
    },
    "startup.error.config %@": {
      "comment": "Startup failed reading the build configuration; the argument is the setting's name.",
      "extractionState": "manual",
      "localizations": {
        "en": {
          "stringUnit": {
            "state": "translated",
            "value": "The app is misconfigured (%@). Install a corrected build."
          }
        }
      }
    },
    "startup.error.storage": {
      "comment": "Startup failed opening the local database.",
      "extractionState": "manual",
      "localizations": {
        "en": {
          "stringUnit": {
            "state": "translated",
            "value": "The app couldn't open its local data. Restart it to try again."
          }
        }
      }
    },
    "startup.error.title": {
      "comment": "The title of the screen shown when the app can't start.",
      "extractionState": "manual",
      "localizations": {
        "en": {
          "stringUnit": {
            "state": "translated",
            "value": "The app couldn't start"
          }
        }
      }
    }
  },
  "version": "1.0"
}
```

## `app/Orders/PendingDeepLink.swift`

```swift
import OrdersFeatureHome

/// A deep link that arrived while signed out: held, then opened once the user signs in, so it is not lost behind the
/// sign-in screen. One at a time: a newer link replaces an older one.
struct PendingDeepLink: Equatable {
    private(set) var route: HomeRoute?

    mutating func hold(_ route: HomeRoute) {
        self.route = route
    }

    /// The held route, once: taking it clears it.
    mutating func take() -> HomeRoute? {
        defer { route = nil }
        return route
    }
}
```

## `app/Orders/RootView.swift`

```swift
import SwiftUI
import OrdersFeatureHome
import OrdersUI

/// The app's root: sign-in until there is a session, then Home in its navigation stack (with "Sign out" below it); the
/// startup error if startup failed. Home's view model is built per session, so nothing of a previous user's screen
/// survives a sign-out. Routes deep links (one that arrives while signed out opens after sign-in) and hands scene
/// phase to the lifecycle coordinator.
@MainActor
struct RootView: View {
    private let startup: AppStartup
    @State private var router = HomeRouter()
    @State private var pendingLink = PendingDeepLink()
    @State private var session: SignInViewModel?
    @State private var home: HomeViewModel?
    @State private var lifecycle: LifecycleCoordinator?
    @Environment(\.scenePhase) private var scenePhase

    init(startup: AppStartup) {
        self.startup = startup
        if case let .ready(environment) = startup {
            _session = State(initialValue: ViewModelFactory(environment: environment).signIn())
        }
    }

    var body: some View {
        switch startup {
        case let .ready(environment):
            if let session {
                ZStack {
                    if session.state == .signedIn, let home {
                        NavigationStack(path: $router.path) {
                            HomeView(model: home)
                                .safeAreaInset(edge: .bottom) {
                                    // Not a toolbar item: toolbar text does not follow Dynamic Type.
                                    Button {
                                        Task { await session.signOut() }
                                    } label: {
                                        Text("signin.signOut")
                                            .font(TypeToken.body)
                                            .frame(minHeight: Spacing.minimumHitTarget)
                                    }
                                    .tint(ColorToken.accent)
                                    .padding(.bottom, Spacing.small)
                                    .accessibilityIdentifier("signin.signOut")
                                }
                        }
                    } else {
                        SignInView(model: session)
                    }
                }
                .onOpenURL { url in
                    guard let route = environment.deepLinks.route(for: url) else { return }
                    if session.state == .signedIn, home != nil {
                        router.open(route)
                    } else {
                        pendingLink.hold(route)
                    }
                }
                .task { await session.start() }
                .task { await session.observe(environment.sessionEnded) }
                .onChange(of: session.state == .signedIn, initial: true) { _, signedIn in
                    startSession(signedIn ? environment : nil)
                }
                .onChange(of: scenePhase) { _, phase in
                    Task { await lifecycle?.handle(phase) }
                }
            }
        case let .failed(error):
            ErrorState(title: "startup.error.title", message: error.message, retry: nil)
                .accessibilityIdentifier("startup.error")
        }
    }

    /// A fresh Home for a new session, or none once signed out.
    private func startSession(_ environment: AppEnvironment?) {
        router = HomeRouter()
        guard let environment else {
            home = nil
            lifecycle = nil
            return
        }
        let model = ViewModelFactory(environment: environment).home()
        home = model
        lifecycle = LifecycleCoordinator { await model.load() }
        if let route = pendingLink.take() {
            router.open(route)
        }
    }
}
```

## `app/Orders/SignInView.swift`

```swift
import OrdersFoundationAuth
import OrdersUI
import SwiftUI

/// The signed-out screen: one button that opens the identity server's hosted sign-in page. The app never asks for a
/// password itself (guide §9.1). Logic lives in `SignInViewModel`.
@MainActor
struct SignInView: View {
    let model: SignInViewModel

    var body: some View {
        ScrollView {
            VStack(spacing: Spacing.large) {
                VStack(spacing: Spacing.small) {
                    Text("signin.title")
                        .font(TypeToken.title)
                        .foregroundStyle(ColorToken.textPrimary)
                    Text("signin.message")
                        .font(TypeToken.body)
                        .foregroundStyle(ColorToken.textSecondary)
                }
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
                if case let .failed(message) = model.state {
                    Text(message)
                        .font(TypeToken.body)
                        .foregroundStyle(ColorToken.danger)
                        .multilineTextAlignment(.center)
                        .fixedSize(horizontal: false, vertical: true)
                        .accessibilityIdentifier("signin.error")
                }
                if model.state == .checking || model.state == .signingIn {
                    ProgressView()
                } else {
                    Button {
                        Task { await model.signIn() }
                    } label: {
                        Text("signin.button")
                            .font(TypeToken.headline)
                            .frame(minHeight: Spacing.minimumHitTarget)
                            .padding(.horizontal, Spacing.large)
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(ColorToken.accent)
                    .accessibilityIdentifier("signin.button")
                }
            }
            .padding(Spacing.xLarge)
            .frame(maxWidth: .infinity)
        }
        .background(ColorToken.background)
    }
}

// Previews from the same fake the tests use (guide §5.5).
#Preview("Signed out") {
    SignInView(model: SignInViewModel(auth: FakeAuthService(signedIn: false)))
}

#Preview("Large text") {
    SignInView(model: SignInViewModel(auth: FakeAuthService(signedIn: false)))
        .environment(\.dynamicTypeSize, .accessibility3)
}
```

## `app/Orders/SignInViewModel.swift`

```swift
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
```

## `app/Orders/ViewModelFactory.swift`

```swift
import OrdersDataHome
import OrdersFeatureHome

/// Builds each screen's view model from the environment (guide §4.4); views never construct their collaborators.
@MainActor
struct ViewModelFactory {
    let environment: AppEnvironment

    func signIn() -> SignInViewModel {
        SignInViewModel(auth: environment.auth)
    }

    func home() -> HomeViewModel {
        HomeViewModel(
            client: environment.homeClient,
            repository: environment.statusRepository,
            mapper: StatusDisplayMapper()
        )
    }
}
```

## `app/OrdersAppUITests/HomeUITests.swift`

```swift
import XCTest

/// Launch, end to end in the built app: signed out, the sign-in screen; signed in (a session kept from an earlier
/// run), Home with the server status or (no server running) the offline state. Sign-in itself is `SignInTests`.
final class HomeUITests: XCTestCase {
    override func setUp() {
        continueAfterFailure = false
    }

    @MainActor
    func testLaunch_showsSignInOrHomeAndIsAccessible() throws {
        let app = XCUIApplication()
        app.launch()

        let screen = app.descendants(matching: .any)
            .matching(NSPredicate(format: "identifier IN %@", ["home.status", "home.error", "signin.button"]))
            .firstMatch
        XCTAssertTrue(screen.waitForExistence(timeout: 20), app.debugDescription)
        try app.performAccessibilityAudit()
    }
}
```

## `app/OrdersAppUITests/SignInTests.swift`

```swift
import XCTest

/// Sign-in end to end: Keycloak's hosted page as the local test user `dev-user`, then Home loads the server's status
/// (sent without a token: `GET /v1/ping` needs no sign-in). Needs `../dev.sh up` and the server running
/// (`./gradlew bootRun` in ../api); `scripts/coverage.sh` runs it only with KEEL_IOS_SIGNIN_TESTS=1. The page opens in
/// an ephemeral session, so every run sees the form.
final class SignInTests: XCTestCase {
    override func setUp() {
        continueAfterFailure = false
    }

    @MainActor
    func testSignIn_devUser_homeLoadsFromTheServer() throws {
        let app = XCUIApplication()
        app.launch()
        let signIn = app.buttons["signin.button"]
        let signOut = app.buttons["signin.signOut"]

        // A session left by an earlier run is ended first.
        XCTAssertTrue(either(signIn, signOut, timeout: 20), app.debugDescription)
        if signOut.exists {
            signOut.tap()
            XCTAssertTrue(signIn.waitForExistence(timeout: 20), app.debugDescription)
        }
        signIn.tap()

        let username = app.webViews.textFields.firstMatch
        XCTAssertTrue(username.waitForExistence(timeout: 30), app.debugDescription)
        username.tap()
        username.typeText("dev-user")
        let password = app.webViews.secureTextFields.firstMatch
        password.tap()
        password.typeText("dev-local-only")
        app.webViews.buttons["Sign In"].tap()

        // Home's status comes from the server: "The server is up", not the error state.
        let status = app.descendants(matching: .any)["home.status"]
        XCTAssertTrue(status.waitForExistence(timeout: 30), app.debugDescription)
        XCTAssertTrue(status.label.hasPrefix("The server is up"), status.label)
        XCTAssertTrue(signOut.exists)
        try app.performAccessibilityAudit()
    }

    @MainActor
    private func either(_ first: XCUIElement, _ second: XCUIElement, timeout: TimeInterval) -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if first.exists || second.exists {
                return true
            }
            _ = first.waitForExistence(timeout: 0.5)
        }
        return false
    }
}
```

## `app/OrdersTests/AppEnvironmentTests.swift`

```swift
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
```

## `app/OrdersTests/PendingDeepLinkTests.swift`

```swift
import Testing
import OrdersFeatureHome
@testable import Orders

struct PendingDeepLinkTests {
    @Test func held_take_returnsItOnce() {
        var pending = PendingDeepLink()
        pending.hold(.home)

        #expect(pending.take() == .home)
        #expect(pending.take() == nil)
    }

    @Test func nothingHeld_take_isNil() {
        var pending = PendingDeepLink()

        #expect(pending.take() == nil)
    }

    @Test func heldTwice_take_isTheNewer() {
        var pending = PendingDeepLink()
        pending.hold(.home)
        pending.hold(.home)

        #expect(pending.take() == .home)
        #expect(pending.route == nil)
    }
}
```

## `app/OrdersTests/SignInViewModelTests.swift`

```swift
import Foundation
import OrdersFoundationAuth
import OrdersFoundationNetwork
import OrdersFoundationStorage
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

    /// The identity server down: the app's error, not a cancel, and the hosted page never opens; a retry signs in.
    @Test func identityServerDown_signIn_showsTheErrorWithoutThePageAndCanRetry() async throws {
        let tokens = SessionTokens(accessToken: "access", expiresAt: .distantFuture, refreshToken: "refresh")
        let hostedPage = FakeIdentityProvider(authorize: [.success(tokens)])
        let checked = CheckedIdentityProvider(
            checking: hostedPage,
            issuer: try #require(URL(string: "http://localhost:8180/realms/orders")),
            transport: FakeHTTPTransport([.failure(URLError(.cannotConnectToHost)), .json("{}")])
        )
        let store = KeychainTokenStore(storage: InMemoryKeyStorage())
        let model = SignInViewModel(auth: SessionAuthService(provider: checked, store: store) {})

        await model.signIn()
        #expect(model.state == .failed(message: "signin.error"))
        #expect(hostedPage.authorizeCount == 0)
        await model.signIn()

        #expect(model.state == .signedIn)
        #expect(hostedPage.authorizeCount == 1)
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
```

## `app/Packages/OrdersFoundationAuth/Package.swift`

```swift
// swift-tools-version: 6.0
import PackageDescription

// Foundation: sign-in. The AuthService seam and token cache, AppAuth (Authorization Code + PKCE on the identity server's
// hosted page), the session in the Keychain, and the transport that sends the bearer token. AppAuth is pinned here only.
let package = Package(
    name: "OrdersFoundationAuth",
    defaultLocalization: "en",
    platforms: [.iOS(.v17)],
    products: [
        .library(name: "OrdersFoundationAuth", targets: ["OrdersFoundationAuth"]),
    ],
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
        .package(path: "../OrdersFoundationDiagnostics"),
        .package(path: "../OrdersFoundationStorage"),
        .package(path: "../OrdersFoundationNetwork"),
        .package(url: "https://github.com/openid/AppAuth-iOS", exact: "3.1.0"),
    ],
    targets: [
        .target(
            name: "OrdersFoundationAuth",
            dependencies: [
                .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
                .product(name: "OrdersFoundationDiagnostics", package: "OrdersFoundationDiagnostics"),
                .product(name: "OrdersFoundationStorage", package: "OrdersFoundationStorage"),
                .product(name: "OrdersFoundationNetwork", package: "OrdersFoundationNetwork"),
                .product(name: "AppAuth", package: "AppAuth-iOS"),
            ]
        ),
        .testTarget(
            name: "OrdersFoundationAuthTests",
            dependencies: [
                "OrdersFoundationAuth",
                .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
                .product(name: "OrdersFoundationStorage", package: "OrdersFoundationStorage"),
                .product(name: "OrdersFoundationNetwork", package: "OrdersFoundationNetwork"),
            ]
        ),
    ]
)
```

## `app/Packages/OrdersFoundationAuth/Sources/OrdersFoundationAuth/AppAuthService.swift`

```swift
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
```

## `app/Packages/OrdersFoundationAuth/Sources/OrdersFoundationAuth/AuthorizedTransport.swift`

```swift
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
```

## `app/Packages/OrdersFoundationAuth/Sources/OrdersFoundationAuth/CheckedIdentityProvider.swift`

```swift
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
```

## `app/Packages/OrdersFoundationAuth/Sources/OrdersFoundationAuth/FakeIdentityProvider.swift`

```swift
import Foundation
import os

/// An `IdentityProvider` for tests and previews: `authorize` and `refresh` answer from their scripts in order (with a
/// script used up, `URLError(.resourceUnavailable)`); refreshes and revocations are recorded. With `holdRefresh`, each
/// refresh waits for `releaseRefresh()` after `refreshStarted()` returns.
public final class FakeIdentityProvider: IdentityProvider {
    private struct State {
        var authorize: [Result<SessionTokens, any Error>]
        var refresh: [Result<SessionTokens, any Error>]
        var authorizeCount = 0
        var refreshes: [String] = []
        var revoked: [String] = []
    }

    private let state: OSAllocatedUnfairLock<State>
    private let holdRefresh: Bool
    private let started = AsyncStream.makeStream(of: Void.self)
    private let released = AsyncStream.makeStream(of: Void.self)

    public init(
        authorize: [Result<SessionTokens, any Error>] = [],
        refresh: [Result<SessionTokens, any Error>] = [],
        holdRefresh: Bool = false
    ) {
        state = OSAllocatedUnfairLock(uncheckedState: State(authorize: authorize, refresh: refresh))
        self.holdRefresh = holdRefresh
    }

    /// How many times the hosted page was asked for.
    public var authorizeCount: Int {
        state.withLock { $0.authorizeCount }
    }

    /// The refresh tokens sent, in order.
    public var refreshes: [String] {
        state.withLock { $0.refreshes }
    }

    /// The refresh tokens revoked, in order.
    public var revoked: [String] {
        state.withLock { $0.revoked }
    }

    /// Returns once a held refresh has started.
    public func refreshStarted() async {
        for await _ in started.stream {
            break
        }
    }

    /// Lets a held refresh finish.
    public func releaseRefresh() {
        released.continuation.yield()
    }

    public func authorize() async throws -> SessionTokens {
        try state.withLockUnchecked { state in
            state.authorizeCount += 1
            return Self.next(&state.authorize)
        }.get()
    }

    public func refresh(refreshToken: String) async throws -> SessionTokens {
        let result = state.withLockUnchecked { state in
            state.refreshes.append(refreshToken)
            return Self.next(&state.refresh)
        }
        if holdRefresh {
            started.continuation.yield()
            for await _ in released.stream {
                break
            }
        }
        return try result.get()
    }

    public func revoke(refreshToken: String) {
        state.withLock { $0.revoked.append(refreshToken) }
    }

    private static func next(_ script: inout [Result<SessionTokens, any Error>]) -> Result<SessionTokens, any Error> {
        script.isEmpty ? .failure(URLError(.resourceUnavailable)) : script.removeFirst()
    }
}
```

## `app/Packages/OrdersFoundationAuth/Sources/OrdersFoundationAuth/KeychainTokenStore.swift`

```swift
import Foundation
import OrdersFoundationStorage

/// What the identity server issued for the signed-in user. Held only in the Keychain and in memory; never logged.
public struct SessionTokens: Codable, Equatable, Sendable {
    public let accessToken: String
    public let expiresAt: Date
    /// Keycloak rotates it on every refresh (each works once); nil when a response carried none.
    public let refreshToken: String?

    public init(accessToken: String, expiresAt: Date, refreshToken: String?) {
        self.accessToken = accessToken
        self.expiresAt = expiresAt
        self.refreshToken = refreshToken
    }

    var access: AccessToken {
        AccessToken(value: accessToken, expiresAt: expiresAt)
    }
}

/// The session in the Keychain (`KeychainKeyStorage` in the app: this device only, after first unlock), one item
/// under `auth.session`. Never `UserDefaults`, a plist or view state (guide §9.4, §16.1).
public struct KeychainTokenStore: Sendable {
    static let key = "auth.session"
    private let storage: any KeyStorage

    public init(storage: any KeyStorage) {
        self.storage = storage
    }

    public func load() throws -> SessionTokens? {
        guard let data = try storage.get(key: Self.key) else { return nil }
        return try JSONDecoder().decode(SessionTokens.self, from: data)
    }

    public func save(_ tokens: SessionTokens) throws {
        try storage.set(try JSONEncoder().encode(tokens), key: Self.key)
    }

    public func clear() throws {
        try storage.delete(key: Self.key)
    }

    /// The `UserDefaults` key that marks this install as launched. UserDefaults goes with a deleted app; the Keychain
    /// does not, so without it a reinstall would come back signed in as whoever used the app before.
    public static let installedMarker = "auth.installed"

    /// On an install's first launch, forgets any session a previous install left in the Keychain, then marks the
    /// install; later launches keep the session. A refused delete throws and leaves the marker unset, so the next
    /// launch tries again.
    public func forgetPreviousInstall(defaults: UserDefaults) throws {
        guard !defaults.bool(forKey: Self.installedMarker) else { return }
        try clear()
        defaults.set(true, forKey: Self.installedMarker)
    }
}
```

## `app/Packages/OrdersFoundationAuth/Sources/OrdersFoundationAuth/SessionAuthService.swift`

```swift
import Foundation
import OrdersFoundationDiagnostics
import OrdersFoundationUtilities

/// The identity server's side of sign-in. The app's is AppAuth against Keycloak (`AppAuthService.swift`).
public protocol IdentityProvider: Sendable {
    /// Authorization Code + PKCE on the server's hosted page. Throws `AuthError.cancelled` when the user closes it.
    func authorize() async throws -> SessionTokens
    /// New tokens for `refreshToken`. Throws `AuthError.signedOut` when the server rejects it (the session ended) and
    /// the transport's error (a `URLError`) when it could not be reached.
    func refresh(refreshToken: String) async throws -> SessionTokens
    /// Revokes `refreshToken` at the server, best effort, without waiting.
    func revoke(refreshToken: String)
}

/// The session (guide §9): signed out → signing in on the hosted page → signed in, refreshed in the background
/// (single-flight, through `TokenCache`) → signed out. Tokens live in `KeychainTokenStore`; signing out (or the server
/// ending the session) wipes them, then runs `onSignOut`, where the app wipes the user's local data (§6.6).
public actor SessionAuthService: AuthService, BearerTokenSource {
    private let provider: any IdentityProvider
    private let store: KeychainTokenStore
    private let cache: TokenCache
    private let onSignOut: @Sendable () async -> Void
    private let log = Log.logger(category: "auth")
    /// Bumped on sign-out: a refresh that finishes in a later generation is not saved.
    private var generation = 0

    public init(
        provider: any IdentityProvider,
        store: KeychainTokenStore,
        clock: any OrdersFoundationUtilities.Clock = SystemClock(),
        onSignOut: @escaping @Sendable () async -> Void
    ) {
        self.provider = provider
        self.store = store
        self.onSignOut = onSignOut
        cache = TokenCache(clock: clock, token: (try? store.load())?.access)
    }

    public var isSignedIn: Bool {
        session() != nil
    }

    public func accessToken() async throws -> String {
        guard session() != nil else { throw AuthError.signedOut }
        return try await cache.validToken { try await self.refreshed() }.value
    }

    public func accessToken(replacing rejected: String) async throws -> String {
        await cache.invalidate(rejected)
        return try await accessToken()
    }

    public func signIn() async throws {
        let tokens = try await provider.authorize()
        generation += 1
        try store.save(tokens)
        await cache.store(tokens.access)
    }

    public func signOut() async {
        generation += 1
        let refreshToken = session()?.refreshToken
        await cache.clear()
        do {
            try store.clear()
        } catch {
            log.error("session delete failed: \(String(describing: type(of: error)), privacy: .public)")
        }
        await onSignOut()
        if let refreshToken {
            provider.revoke(refreshToken: refreshToken)
        }
    }

    /// One refresh (`TokenCache` runs at most one at a time). A rejected refresh token ends the session.
    private func refreshed() async throws -> AccessToken {
        let generation = generation
        guard let refreshToken = session()?.refreshToken else { throw AuthError.signedOut }
        let tokens: SessionTokens
        do {
            tokens = try await provider.refresh(refreshToken: refreshToken)
        } catch AuthError.signedOut {
            if generation == self.generation {
                log.info("session ended by the identity server")
                await signOut()
            }
            throw AuthError.signedOut
        }
        guard generation == self.generation else { throw AuthError.signedOut }
        let saved = SessionTokens(
            accessToken: tokens.accessToken,
            expiresAt: tokens.expiresAt,
            refreshToken: tokens.refreshToken ?? refreshToken
        )
        try store.save(saved)
        return saved.access
    }

    /// The stored session; an unreadable one counts as signed out (logged, never its content).
    private func session() -> SessionTokens? {
        do {
            return try store.load()
        } catch {
            log.error("session read failed: \(String(describing: type(of: error)), privacy: .public)")
            return nil
        }
    }
}
```

## `app/Packages/OrdersFoundationAuth/Tests/OrdersFoundationAuthTests/AuthorizedTransportTests.swift`

```swift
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
```

## `app/Packages/OrdersFoundationAuth/Tests/OrdersFoundationAuthTests/CheckedIdentityProviderTests.swift`

```swift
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
```

## `app/Packages/OrdersFoundationAuth/Tests/OrdersFoundationAuthTests/KeychainTokenStoreTests.swift`

```swift
import Foundation
import OrdersFoundationStorage
import Testing
@testable import OrdersFoundationAuth

struct DeleteRefused: Error {}

/// Key storage whose deletes always fail, as a locked or broken Keychain might.
struct UndeletableStorage: KeyStorage {
    let inner = InMemoryKeyStorage()
    func get(key: String) throws -> Data? { try inner.get(key: key) }
    func set(_ value: Data, key: String) throws { try inner.set(value, key: key) }
    func delete(key: String) throws { throw DeleteRefused() }
}

struct KeychainTokenStoreTests {
    static let tokens = SessionTokens(
        accessToken: "access", expiresAt: Date(timeIntervalSince1970: 1_000), refreshToken: "refresh"
    )

    @Test func saved_load_roundTripsUnderOneKey() throws {
        let storage = InMemoryKeyStorage()
        let store = KeychainTokenStore(storage: storage)

        try store.save(Self.tokens)

        #expect(try store.load() == Self.tokens)
        #expect(try storage.get(key: "auth.session") != nil)
    }

    @Test func cleared_load_isNil() throws {
        let store = KeychainTokenStore(storage: InMemoryKeyStorage())
        try store.save(Self.tokens)

        try store.clear()

        #expect(try store.load() == nil)
        try store.clear()   // already empty: fine
    }

    @Test func corruptItem_load_throws() {
        let store = KeychainTokenStore(storage: InMemoryKeyStorage(["auth.session": Data("{".utf8)]))

        #expect(throws: DecodingError.self) { try store.load() }
    }

    /// A throwaway `UserDefaults` suite: a fresh install has none of the app's keys.
    static func freshDefaults() -> UserDefaults {
        let name = "test.\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: name) ?? .standard
        defaults.removePersistentDomain(forName: name)
        return defaults
    }

    /// The Keychain outlives a deleted app; UserDefaults does not. A reinstall starts signed out.
    @Test func firstLaunch_forgetPreviousInstall_clearsTheSessionAndMarksTheInstall() throws {
        let store = KeychainTokenStore(storage: InMemoryKeyStorage())
        try store.save(Self.tokens)
        let defaults = Self.freshDefaults()

        try store.forgetPreviousInstall(defaults: defaults)

        #expect(try store.load() == nil)
        #expect(defaults.bool(forKey: KeychainTokenStore.installedMarker))
    }

    @Test func laterLaunch_forgetPreviousInstall_keepsTheSession() throws {
        let store = KeychainTokenStore(storage: InMemoryKeyStorage())
        let defaults = Self.freshDefaults()
        try store.forgetPreviousInstall(defaults: defaults)
        try store.save(Self.tokens)

        try store.forgetPreviousInstall(defaults: defaults)

        #expect(try store.load() == Self.tokens)
    }

    @Test func refusedDelete_forgetPreviousInstall_throwsAndTriesAgainNextLaunch() throws {
        let store = KeychainTokenStore(storage: UndeletableStorage())
        let defaults = Self.freshDefaults()

        #expect(throws: DeleteRefused.self) { try store.forgetPreviousInstall(defaults: defaults) }

        #expect(!defaults.bool(forKey: KeychainTokenStore.installedMarker))
    }

    @Test func tokens_access_isTheAccessTokenAndExpiry() {
        #expect(Self.tokens.access == AccessToken(value: "access", expiresAt: Date(timeIntervalSince1970: 1_000)))
    }
}
```

## `app/Packages/OrdersFoundationAuth/Tests/OrdersFoundationAuthTests/SessionAuthServiceTests.swift`

```swift
import Foundation
import OrdersFoundationStorage
import OrdersFoundationUtilities
import Testing
@testable import OrdersFoundationAuth

struct SessionAuthServiceTests {
    struct Broken: Error {}

    /// Counts the sign-out hook's calls (the app wipes user data there).
    actor Wipes {
        private(set) var count = 0

        func record() {
            count += 1
        }
    }

    static let now = Date(timeIntervalSince1970: 2_000_000)
    static let fresh = SessionTokens(accessToken: "access-1", expiresAt: now.addingTimeInterval(300), refreshToken: "refresh-1")
    static let expiring = SessionTokens(accessToken: "access-old", expiresAt: now.addingTimeInterval(5), refreshToken: "refresh-old")
    static let renewed = SessionTokens(accessToken: "access-2", expiresAt: now.addingTimeInterval(300), refreshToken: "refresh-2")

    struct Subject {
        let auth: SessionAuthService
        let provider: FakeIdentityProvider
        let store: KeychainTokenStore
        let wipes: Wipes
    }

    func make(stored: SessionTokens? = nil, provider: FakeIdentityProvider = FakeIdentityProvider()) throws -> Subject {
        let store = KeychainTokenStore(storage: InMemoryKeyStorage())
        if let stored {
            try store.save(stored)
        }
        let wipes = Wipes()
        let auth = SessionAuthService(provider: provider, store: store, clock: FixedClock(Self.now)) {
            await wipes.record()
        }
        return Subject(auth: auth, provider: provider, store: store, wipes: wipes)
    }

    @Test func nothingStored_isSignedOutAndHasNoToken() async throws {
        let subject = try make()

        #expect(await !subject.auth.isSignedIn)
        await #expect(throws: AuthError.signedOut) { try await subject.auth.accessToken() }
        #expect(subject.provider.refreshes == [])
    }

    @Test func signIn_savesTheSessionInTheStore() async throws {
        let subject = try make(provider: FakeIdentityProvider(authorize: [.success(Self.fresh)]))

        try await subject.auth.signIn()

        #expect(await subject.auth.isSignedIn)
        #expect(try subject.store.load() == Self.fresh)
        #expect(try await subject.auth.accessToken() == "access-1")
        #expect(subject.provider.refreshes == [])
    }

    @Test func pageClosed_signIn_staysSignedOut() async throws {
        let subject = try make(provider: FakeIdentityProvider(authorize: [.failure(AuthError.cancelled)]))

        await #expect(throws: AuthError.cancelled) { try await subject.auth.signIn() }

        #expect(await !subject.auth.isSignedIn)
        #expect(try subject.store.load() == nil)
    }

    @Test func storedSession_afterRelaunch_isSignedInWithoutRefreshing() async throws {
        let subject = try make(stored: Self.fresh)

        #expect(await subject.auth.isSignedIn)
        #expect(try await subject.auth.accessToken() == "access-1")
        #expect(subject.provider.refreshes == [])
    }

    @Test func expiringToken_concurrentCallers_refreshOnceAndSaveTheRotatedToken() async throws {
        let subject = try make(stored: Self.expiring, provider: FakeIdentityProvider(refresh: [.success(Self.renewed)]))

        let tokens = try await withThrowingTaskGroup(of: String.self) { group in
            for _ in 0..<8 {
                group.addTask { try await subject.auth.accessToken() }
            }
            return try await group.reduce(into: []) { $0.append($1) }
        }

        #expect(Set(tokens) == ["access-2"])
        #expect(subject.provider.refreshes == ["refresh-old"])
        #expect(try subject.store.load() == Self.renewed)
    }

    @Test func refreshWithoutANewRefreshToken_keepsTheOldOne() async throws {
        let rotatedAccessOnly = SessionTokens(accessToken: "access-2", expiresAt: Self.now.addingTimeInterval(300), refreshToken: nil)
        let subject = try make(stored: Self.expiring, provider: FakeIdentityProvider(refresh: [.success(rotatedAccessOnly)]))

        #expect(try await subject.auth.accessToken() == "access-2")

        #expect(try subject.store.load()?.refreshToken == "refresh-old")
    }

    @Test func rejectedRefresh_endsTheSession() async throws {
        let subject = try make(stored: Self.expiring, provider: FakeIdentityProvider(refresh: [.failure(AuthError.signedOut)]))

        await #expect(throws: AuthError.signedOut) { try await subject.auth.accessToken() }

        #expect(await !subject.auth.isSignedIn)
        #expect(try subject.store.load() == nil)
        #expect(await subject.wipes.count == 1)
    }

    @Test func offlineRefresh_keepsTheSessionAndRetriesNextTime() async throws {
        let provider = FakeIdentityProvider(refresh: [.failure(URLError(.notConnectedToInternet)), .success(Self.renewed)])
        let subject = try make(stored: Self.expiring, provider: provider)

        await #expect(throws: URLError.self) { try await subject.auth.accessToken() }
        #expect(await subject.auth.isSignedIn)
        #expect(try await subject.auth.accessToken() == "access-2")
        #expect(await subject.wipes.count == 0)
    }

    @Test func rejectedToken_accessTokenReplacing_refreshesOnce() async throws {
        let subject = try make(stored: Self.fresh, provider: FakeIdentityProvider(refresh: [.success(Self.renewed)]))

        let first = try await subject.auth.accessToken(replacing: "access-1")
        let second = try await subject.auth.accessToken(replacing: "access-1")   // a late 401 for the same token

        #expect([first, second] == ["access-2", "access-2"])
        #expect(subject.provider.refreshes == ["refresh-1"])
    }

    @Test func signOut_wipesTokensAndUserDataAndRevokes() async throws {
        let subject = try make(stored: Self.fresh)

        await subject.auth.signOut()

        #expect(await !subject.auth.isSignedIn)
        #expect(try subject.store.load() == nil)
        #expect(await subject.wipes.count == 1)
        #expect(subject.provider.revoked == ["refresh-1"])
        await #expect(throws: AuthError.signedOut) { try await subject.auth.accessToken() }
    }

    @Test func signOutDuringRefresh_neitherKeepsNorSavesTheLateToken() async throws {
        let provider = FakeIdentityProvider(refresh: [.success(Self.renewed)], holdRefresh: true)
        let subject = try make(stored: Self.expiring, provider: provider)

        let pending = Task { try await subject.auth.accessToken() }
        await provider.refreshStarted()
        await subject.auth.signOut()
        provider.releaseRefresh()

        await #expect(throws: AuthError.signedOut) { try await pending.value }
        #expect(try subject.store.load() == nil)
        #expect(await !subject.auth.isSignedIn)
    }

    @Test func unreadableStore_isSignedOut() async throws {
        let storage = InMemoryKeyStorage([KeychainTokenStore.key: Data("not json".utf8)])
        let auth = SessionAuthService(provider: FakeIdentityProvider(), store: KeychainTokenStore(storage: storage)) {}

        #expect(await !auth.isSignedIn)
    }

    @Test func unsavableSession_signIn_throws() async throws {
        let store = KeychainTokenStore(storage: FailingKeyStorage())
        let auth = SessionAuthService(provider: FakeIdentityProvider(authorize: [.success(Self.fresh)]), store: store) {}

        await #expect(throws: FailingKeyStorage.Failure.self) { try await auth.signIn() }
        await auth.signOut()   // a failing delete is logged, never thrown
        #expect(await !auth.isSignedIn)
    }
}

/// A `KeyStorage` whose every call fails, like a locked Keychain.
struct FailingKeyStorage: KeyStorage {
    struct Failure: Error {}

    func get(key: String) throws -> Data? {
        throw Failure()
    }

    func set(_ value: Data, key: String) throws {
        throw Failure()
    }

    func delete(key: String) throws {
        throw Failure()
    }
}
```

## A later Data client with calls that need sign-in

Not part of the wiring: the skeleton's only call, `GET /v1/ping`, needs no sign-in, so the wired composition root gives
`URLSessionHomeClient` the plain transport. When a Data client later gains a call that needs sign-in, say Home adds
`GET /v1/orders`, the method goes on the client's protocol (`HomeClient`), with its wire type (`OrdersResponse`) and a
contract fixture in `docs/contracts/fixtures/`, as for ping. The concrete client then takes both transports and picks
one per call; a call that needs no sign-in never goes out on the authorized one, so an identity-server outage cannot
hide it. `get` is the old `ping()` body (retried GET, envelope decode, failure logged) with the transport and the log
label passed in.

```swift
public struct URLSessionHomeClient: HomeClient {
    private let baseURL: URL
    private let plainTransport: any HTTPTransport
    private let authorizedTransport: any HTTPTransport
    private let clock: any OrdersFoundationUtilities.Clock
    private let retry: RetryPolicy
    private let log = Log.logger(category: "home.client")

    /// `plainTransport` sends no token; `authorizedTransport` sends the signed-in user's.
    public init(
        baseURL: URL,
        plainTransport: any HTTPTransport,
        authorizedTransport: any HTTPTransport,
        clock: any OrdersFoundationUtilities.Clock,
        retry: RetryPolicy = RetryPolicy()
    ) {
        self.baseURL = baseURL
        self.plainTransport = plainTransport
        self.authorizedTransport = authorizedTransport
        self.clock = clock
        self.retry = retry
    }

    public func ping() async throws(APIError) -> ServerStatus {
        let (response, traceId) = try await get(
            "v1/ping", as: PingResponse.self, over: plainTransport, failureLabel: "ping failed"
        )
        return StatusMapper.status(from: response, traceId: traceId, checkedAt: clock.now())
    }

    public func orders() async throws(APIError) -> OrdersResponse {
        try await get("v1/orders", as: OrdersResponse.self, over: authorizedTransport, failureLabel: "orders failed").value
    }

    /// A retried GET decoded from the envelope. A failure other than a cancel is logged as `failureLabel` with the
    /// error and the server's `traceId`.
    private func get<T: Decodable & Sendable>(
        _ path: String,
        as type: T.Type,
        over transport: any HTTPTransport,
        failureLabel: StaticString
    ) async throws(APIError) -> (value: T, traceId: String?) {
        var request = URLRequest(url: baseURL.appending(path: path))
        request.httpMethod = "GET"
        do {
            return try await retry.run(method: "GET") { () async throws(APIError) in
                try await transport.fetchTraced(request, as: type)
            }
        } catch {
            if error != .cancelled {
                let reason = String(describing: error)
                let traceId = error.traceId ?? "-"
                log.error("\(failureLabel, privacy: .public): \(reason, privacy: .public) traceId=\(traceId, privacy: .public)")
            }
            throw error
        }
    }
}
```

In `AppEnvironment.swift`:

```swift
            homeClient: URLSessionHomeClient(
                baseURL: config.apiBaseURL,
                plainTransport: transport,
                authorizedTransport: AuthorizedTransport(base: transport, tokens: auth),
                clock: SystemClock()
            ),
```

And in `URLSessionHomeClientTests`: the `client` helper takes `plain:` and `authorized:` transports, each defaulting to
`FakeHTTPTransport()` (no replies, so a call sent on the wrong one fails), and each existing test passes its transport
as `plain:` (ping) or `authorized:` (orders). `okBody` is the file's ping body; `ordersBody` is the orders fixture's
JSON, a `static let` beside it:

```swift
    @Test func bothCalls_eachUseTheirOwnTransport() async throws {
        let plain = FakeHTTPTransport([.json(Self.okBody)])
        let authorized = FakeHTTPTransport([.json(Self.ordersBody)])
        let client = try client(plain: plain, authorized: authorized)

        _ = try await client.ping()
        _ = try await client.orders()

        #expect(plain.requests.map { $0.url?.path() } == ["/v1/ping"])
        #expect(authorized.requests.map { $0.url?.path() } == ["/v1/orders"])
    }
```
