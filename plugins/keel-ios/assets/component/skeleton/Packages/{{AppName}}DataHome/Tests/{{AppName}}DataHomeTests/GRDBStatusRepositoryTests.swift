import Foundation
import Testing
import {{AppName}}FoundationStorage
@testable import {{AppName}}DataHome

struct GRDBStatusRepositoryTests {
    func repository() throws -> (GRDBStatusRepository, AppDatabase) {
        let database = try AppDatabase.inMemory()
        try database.register(HomeMigrations.all)
        return (GRDBStatusRepository(database: database), database)
    }

    @Test func migrations_register_createV1Status() throws {
        let (_, database) = try repository()

        #expect(HomeMigrations.all.map(\.0) == ["v1.status"])
        #expect(try database.appliedMigrations() == ["v1.status"])
        let columns = try database.writer.read { db in try db.columns(in: "status").map(\.name) }
        #expect(columns == ["id", "status", "checkedAt", "traceId"])
    }

    @Test func empty_latest_isNil() async throws {
        let (repository, _) = try repository()

        #expect(try await repository.latest() == nil)
    }

    @Test func saved_latest_roundTrips() async throws {
        let (repository, _) = try repository()
        let status = ServerStatus(status: "ok", checkedAt: Date(timeIntervalSince1970: 1_796_724_000), traceId: "t-1")

        try await repository.save(status)

        #expect(try await repository.latest() == status)
    }

    @Test func savedTwice_latest_keepsOnlyTheNewest() async throws {
        let (repository, database) = try repository()
        let first = ServerStatus(status: "ok", checkedAt: Date(timeIntervalSince1970: 1_796_724_000), traceId: nil)
        let second = ServerStatus(status: "degraded", checkedAt: Date(timeIntervalSince1970: 1_796_724_060), traceId: "t-2")

        try await repository.save(first)
        try await repository.save(second)

        #expect(try await repository.latest() == second)
        #expect(try await database.writer.read { db in try Int.fetchOne(db, sql: "SELECT COUNT(*) FROM status") } == 1)
    }

    @Test func saved_wipeUserData_leavesNoRow() async throws {
        let (repository, database) = try repository()
        try await repository.save(.sample)

        try await repository.wipeUserData()

        #expect(try await repository.latest() == nil)
        #expect(try await database.writer.read { db in try Int.fetchOne(db, sql: "SELECT COUNT(*) FROM status") } == 0)
        try await repository.wipeUserData()   // nothing saved: still fine
    }

    @Test func unwritableStore_wipeUserData_throwsWipeFailed() async throws {
        let repository = GRDBStatusRepository(database: try AppDatabase.inMemory())   // no `status` table

        await #expect(throws: StatusStoreError.wipeFailed) {
            try await repository.wipeUserData()
        }
    }

    @Test func unreadableStore_latest_throwsReadFailed() async throws {
        let repository = GRDBStatusRepository(database: try AppDatabase.inMemory())   // no `status` table

        await #expect(throws: StatusStoreError.readFailed) {
            try await repository.latest()
        }
    }

    @Test func unwritableStore_save_throwsWriteFailed() async throws {
        let repository = GRDBStatusRepository(database: try AppDatabase.inMemory())   // no `status` table

        await #expect(throws: StatusStoreError.writeFailed) {
            try await repository.save(.sample)
        }
    }
}
