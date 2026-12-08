import Foundation
import Testing
import {{AppName}}FoundationNetwork
@testable import {{AppName}}DataHome

struct FakesTests {
    struct Broken: Error {}

    @Test func fakeClient_replies_inOrderThenOffline() async throws {
        let client = FakeHomeClient([.status(.sample), .offline, .serverError(traceId: "t-5"), .upgradeRequired])

        #expect(try await client.ping() == .sample)
        await #expect(throws: APIError.offline) { try await client.ping() }
        await #expect(throws: APIError.server(status: 500, code: "INTERNAL", traceId: "t-5")) { try await client.ping() }
        await #expect(throws: APIError.upgradeRequired) { try await client.ping() }
        await #expect(throws: APIError.offline) { try await client.ping() }
        #expect(client.pings == 5)
    }

    @Test func fakeClient_never_isCancelledWithItsTask() async {
        let client = FakeHomeClient([.never])
        let task = Task { () async throws(APIError) -> ServerStatus in try await client.ping() }
        task.cancel()

        let result = await task.result

        #expect(throws: APIError.cancelled) { try result.get() }
    }

    @Test func fakeRepository_savesAndFails() async throws {
        let repository = FakeStatusRepository(stored: .sample)

        #expect(try await repository.latest() == .sample)
        let newer = ServerStatus(status: "ok", checkedAt: .distantFuture, traceId: nil)
        try await repository.save(newer)
        #expect(try await repository.latest() == newer)
        #expect(await repository.saved == [newer])

        await repository.failNext(with: Broken())
        await #expect(throws: Broken.self) { try await repository.latest() }
        await repository.failNext(with: Broken())
        await #expect(throws: Broken.self) { try await repository.save(newer) }
        #expect(try await repository.latest() == newer)
    }

    @Test func fakeRepository_wipeUserData_forgetsTheStatus() async throws {
        let repository = FakeStatusRepository(stored: .sample)

        await repository.failNext(with: Broken())
        await #expect(throws: Broken.self) { try await repository.wipeUserData() }
        #expect(try await repository.latest() == .sample)
        try await repository.wipeUserData()

        #expect(try await repository.latest() == nil)
        #expect(await repository.wipeCount == 1)
    }
}
