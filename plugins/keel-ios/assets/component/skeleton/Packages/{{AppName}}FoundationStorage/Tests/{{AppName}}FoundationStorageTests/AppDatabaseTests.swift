import Foundation
import Testing
@testable import {{AppName}}FoundationStorage

struct AppDatabaseTests {
    static let migrations: [AppDatabase.Migration] = [
        ("v1.note", { db in
            try db.create(table: "note") { t in
                t.column("id", .text).primaryKey()
                t.column("body", .text).notNull()
            }
        }),
        ("v2.note-createdAt", { db in
            try db.alter(table: "note") { t in t.add(column: "createdAt", .datetime) }
        }),
    ]

    @Test func inMemory_register_appliesMigrationsInOrder() throws {
        let database = try AppDatabase.inMemory()

        try database.register(Self.migrations)

        #expect(try database.appliedMigrations() == ["v1.note", "v2.note-createdAt"])
        let columns = try database.writer.read { db in try db.columns(in: "note").map(\.name) }
        #expect(columns == ["id", "body", "createdAt"])
    }

    @Test func migrated_registerAgain_isANoOp() throws {
        let database = try AppDatabase.inMemory()
        try database.register(Self.migrations)
        try database.writer.write { db in try db.execute(sql: "INSERT INTO note (id, body) VALUES ('a', 'kept')") }

        try database.register(Self.migrations)

        #expect(try database.writer.read { db in try String.fetchOne(db, sql: "SELECT body FROM note") } == "kept")
    }

    @Test func appendedMigration_register_appliesOnlyTheNewOne() throws {
        let database = try AppDatabase.inMemory()
        try database.register(Array(Self.migrations.prefix(1)))

        try database.register(Self.migrations)

        #expect(try database.appliedMigrations() == ["v1.note", "v2.note-createdAt"])
    }

    @Test func file_initPath_persistsAcrossOpens() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let path = folder.appendingPathComponent("app.sqlite").path

        try AppDatabase(path: path).register(Self.migrations)
        let reopened = try AppDatabase(path: path)

        #expect(try reopened.appliedMigrations() == ["v1.note", "v2.note-createdAt"])
    }
}
