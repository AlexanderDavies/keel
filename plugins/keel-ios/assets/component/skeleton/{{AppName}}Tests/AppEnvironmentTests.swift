import Foundation
import Testing
import {{AppName}}DataHome
import {{AppName}}FeatureHome
import {{AppName}}FoundationStorage
@testable import {{AppName}}

@MainActor
struct AppEnvironmentTests {
    struct Broken: Error {}

    static let config = AppConfig(apiBaseURL: URL(fileURLWithPath: "/"), oidcIssuer: nil, oidcClientID: nil, appVersion: "1")

    func temporaryFolder() throws -> URL {
        let folder = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        return folder
    }

    @Test func appBundle_live_isReadyWithTheMigratedStore() async throws {
        let folder = try temporaryFolder()
        defer { try? FileManager.default.removeItem(at: folder) }

        let startup = AppStartup.live(bundle: .main, databaseFolder: folder)

        guard case let .ready(environment) = startup else {
            Issue.record("expected ready, got \(startup)")
            return
        }
        #expect(environment.config.apiBaseURL.absoluteString.hasPrefix("http://localhost:"))
        #expect(environment.deepLinks.scheme == "{{bundle_id}}")
        #expect(FileManager.default.fileExists(atPath: folder.appending(path: AppStartup.databaseName).path))
        #expect(try await environment.statusRepository.latest() == nil)
    }

    @Test func missingConfig_start_failsWithTheConfigError() {
        let startup = AppStartup.start(
            loadConfig: { () throws(AppConfig.LoadError) -> AppConfig in throw .missing(key: "API_BASE_URL") },
            openDatabase: { try AppDatabase.inMemory() },
            scheme: "{{bundle_id}}"
        )

        #expect(startup.failure == .config(.missing(key: "API_BASE_URL")))
    }

    @Test func unopenableStore_start_failsWithStorage() {
        let startup = AppStartup.start(
            loadConfig: { Self.config },
            openDatabase: { throw Broken() },
            scheme: "{{bundle_id}}"
        )

        #expect(startup.failure == .storage)
    }

    @Test func databaseFolderIsAFile_live_failsWithStorage() throws {
        let folder = try temporaryFolder()
        defer { try? FileManager.default.removeItem(at: folder) }
        let file = folder.appending(path: "not-a-folder")
        try Data().write(to: file)

        #expect(AppStartup.live(bundle: .main, databaseFolder: file).failure == .storage)
    }

    @Test func failure_message_isUserCopy() {
        #expect(String(localized: StartupError.storage.message) == "The app couldn't open its local data. Restart it to try again.")
        #expect(String(localized: StartupError.config(.missing(key: "API_BASE_URL")).message)
                == "The app is misconfigured (API_BASE_URL). Install a corrected build.")
        #expect(String(localized: StartupError.config(.invalidURL(key: "OIDC_ISSUER", value: "x")).message)
                == "The app is misconfigured (OIDC_ISSUER). Install a corrected build.")
    }

    @Test func ready_failure_isNil() throws {
        let startup = AppStartup.start(loadConfig: { Self.config }, openDatabase: { try AppDatabase.inMemory() }, scheme: "s")

        #expect(startup.failure == nil)
    }

    @Test func factory_home_startsLoadingAndLoadsFromTheEnvironment() async throws {
        let environment = AppEnvironment(
            config: Self.config,
            homeClient: FakeHomeClient([.status(.sample)]),
            statusRepository: FakeStatusRepository(),
            deepLinks: DeepLinkHandler(scheme: "{{bundle_id}}")
        )
        let model = ViewModelFactory(environment: environment).home()

        #expect(model.state == .loading)
        await model.load()
        guard case .loaded(_, offline: false) = model.state else {
            Issue.record("expected loaded, got \(model.state)")
            return
        }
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
