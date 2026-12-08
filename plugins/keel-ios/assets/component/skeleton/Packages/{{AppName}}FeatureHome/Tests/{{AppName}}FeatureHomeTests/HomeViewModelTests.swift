import Foundation
import Testing
import {{AppName}}DataHome
@testable import {{AppName}}FeatureHome

@MainActor
struct HomeViewModelTests {
    struct Broken: Error {}

    static let stored = ServerStatus(status: "ok", checkedAt: Date(timeIntervalSince1970: 1_796_724_000), traceId: "t-0")
    static let fresh = ServerStatus(status: "ok", checkedAt: Date(timeIntervalSince1970: 1_796_727_600), traceId: "t-1")
    static let mapper = StatusDisplayMapper(locale: Locale(identifier: "en_GB"), timeZone: .gmt)

    func makeModel(_ client: FakeHomeClient, _ repository: FakeStatusRepository) -> HomeViewModel {
        HomeViewModel(client: client, repository: repository, mapper: Self.mapper)
    }

    /// The text of a failed state's message, in English.
    func failedState(_ state: HomeViewModel.State) -> (message: String, retry: Bool)? {
        guard case let .failed(message, retry) = state else { return nil }
        return (String(localized: message), retry)
    }

    @Test func new_state_isLoading() {
        let model = makeModel(FakeHomeClient(), FakeStatusRepository())

        #expect(model.state == .loading)
    }

    @Test func storedThenFresh_load_showsStoredFirstThenSavesFresh() async throws {
        let client = FakeHomeClient([.gated(Self.fresh)])
        let repository = FakeStatusRepository(stored: Self.stored)
        let model = makeModel(client, repository)

        let loading = Task { await model.load() }
        await client.waitUntilPinged()

        #expect(model.state == .loaded(Self.mapper.display(Self.stored), offline: false))
        client.openGate()
        await loading.value
        #expect(model.state == .loaded(Self.mapper.display(Self.fresh), offline: false))
        #expect(await repository.saved == [Self.fresh])
    }

    @Test func offlineWithStored_load_showsStoredOffline() async {
        let model = makeModel(FakeHomeClient([.offline]), FakeStatusRepository(stored: Self.stored))

        await model.load()

        #expect(model.state == .loaded(Self.mapper.display(Self.stored), offline: true))
    }

    @Test func offlineEmpty_load_failsWithRetry() async throws {
        let model = makeModel(FakeHomeClient([.offline]), FakeStatusRepository())

        await model.load()

        let failure = try #require(failedState(model.state))
        #expect(failure.retry)
        #expect(failure.message == "You're offline and there's no saved status yet.")
    }

    @Test func serverError_load_failsWithTheTraceIdAsReference() async throws {
        let model = makeModel(FakeHomeClient([.serverError(traceId: "4bf92f3577b34da6a3ce929d0e0e4736")]),
                          FakeStatusRepository(stored: Self.stored))

        await model.load()

        let failure = try #require(failedState(model.state))
        #expect(failure.retry)
        #expect(failure.message.contains("4bf92f3577b34da6a3ce929d0e0e4736"))
    }

    @Test func serverErrorWithoutTrace_load_failsWithoutReference() async throws {
        let client = FakeHomeClient([.failure(.decoding(traceId: nil))])
        let model = makeModel(client, FakeStatusRepository())

        await model.load()

        let failure = try #require(failedState(model.state))
        #expect(failure.retry)
        #expect(failure.message == "The server couldn't answer. Try again in a moment.")
    }

    @Test func upgradeRequired_load_failsWithoutRetry() async throws {
        let model = makeModel(FakeHomeClient([.upgradeRequired]), FakeStatusRepository())

        await model.load()

        let failure = try #require(failedState(model.state))
        #expect(!failure.retry)
        #expect(failure.message == "This version of the app is no longer supported. Update it to continue.")
    }

    @Test func failedThenRetried_load_showsLoadingThenFresh() async throws {
        let client = FakeHomeClient([.offline, .gated(Self.fresh)])
        let model = makeModel(client, FakeStatusRepository())
        await model.load()

        let retry = Task { await model.load() }
        await client.waitUntilPinged(times: 2)

        #expect(model.state == .loading)
        client.openGate()
        await retry.value
        #expect(model.state == .loaded(Self.mapper.display(Self.fresh), offline: false))
    }

    @Test func cancelled_load_isNeitherShownNorAFailure() async {
        let client = FakeHomeClient([.never])
        let model = makeModel(client, FakeStatusRepository(stored: Self.stored))

        let loading = Task { await model.load() }
        await client.waitUntilPinged()
        loading.cancel()
        await loading.value

        #expect(model.state == .loaded(Self.mapper.display(Self.stored), offline: false))
    }

    @Test func loadInFlight_loadAgain_isIgnored() async {
        let client = FakeHomeClient([.gated(Self.fresh)])
        let model = makeModel(client, FakeStatusRepository())

        let first = Task { await model.load() }
        await client.waitUntilPinged()
        await model.load()
        client.openGate()
        await first.value

        #expect(client.pings == 1)
        #expect(model.state == .loaded(Self.mapper.display(Self.fresh), offline: false))
    }

    @Test func unreadableStore_load_stillShowsFresh() async {
        let repository = FakeStatusRepository()
        await repository.failNext(with: Broken())
        let model = makeModel(FakeHomeClient([.status(Self.fresh)]), repository)

        await model.load()

        #expect(model.state == .loaded(Self.mapper.display(Self.fresh), offline: false))
    }

    @Test func unsavableStatus_load_stillShowsFresh() async {
        let repository = FakeStatusRepository()
        let client = FakeHomeClient([.gated(Self.fresh)])
        let model = makeModel(client, repository)

        let loading = Task { await model.load() }
        await client.waitUntilPinged()
        await repository.failNext(with: Broken())
        client.openGate()
        await loading.value

        #expect(model.state == .loaded(Self.mapper.display(Self.fresh), offline: false))
        #expect(await repository.saved.isEmpty)
    }
}
