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
