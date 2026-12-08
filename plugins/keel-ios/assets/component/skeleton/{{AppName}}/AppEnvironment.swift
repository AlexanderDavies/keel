import Foundation
import {{AppName}}DataHome
import {{AppName}}FoundationDiagnostics
import {{AppName}}FoundationNetwork
import {{AppName}}FoundationStorage
import {{AppName}}FoundationUtilities

/// The composition root (guide §4.3): the one place concrete types are chosen and wired, once, from `AppConfig`.
/// Tests and previews build it from fakes.
struct AppEnvironment: Sendable {
    let config: AppConfig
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

    static let databaseName = "{{AppName}}.sqlite"

    /// The app as shipped: `AppConfig` from `bundle`, the database in `databaseFolder` (Application Support by
    /// default), the URL scheme from the bundle id.
    static func live(bundle: Bundle = .main, databaseFolder: URL? = nil) -> AppStartup {
        start(
            loadConfig: { () throws(AppConfig.LoadError) -> AppConfig in try AppConfig.load(from: bundle) },
            openDatabase: {
                let folder = try databaseFolder ?? FileManager.default.url(
                    for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true
                )
                try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
                return try AppDatabase(path: folder.appending(path: databaseName).path)
            },
            scheme: bundle.bundleIdentifier ?? ""
        )
    }

    /// Builds every dependency once; a failure becomes `.failed`, logged.
    static func start(
        loadConfig: () throws(AppConfig.LoadError) -> AppConfig,
        openDatabase: () throws -> AppDatabase,
        scheme: String
    ) -> AppStartup {
        let log = Log.logger(category: "startup")
        let config: AppConfig
        do {
            config = try loadConfig()
        } catch {
            log.error("startup failed: config \(String(describing: error), privacy: .public)")
            return .failed(.config(error))
        }
        let database: AppDatabase
        do {
            database = try openDatabase()
            try database.register(HomeMigrations.all)
        } catch {
            log.error("startup failed: storage \(String(describing: error), privacy: .public)")
            return .failed(.storage)
        }
        let transport = URLSessionHTTPTransport(appVersion: config.appVersion)
        return .ready(AppEnvironment(
            config: config,
            homeClient: URLSessionHomeClient(baseURL: config.apiBaseURL, transport: transport, clock: SystemClock()),
            statusRepository: GRDBStatusRepository(database: database),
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
