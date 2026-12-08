import Foundation
@_exported import GRDB

/// The app's one local database (GRDB). Opened once by the composition root; repositories in Data packages use
/// `writer` and keep GRDB types below their repository protocol.
public final class AppDatabase: Sendable {
    /// A migration: an append-only identifier such as `"v1.status"` and the schema change it makes.
    public typealias Migration = (String, @Sendable (Database) throws -> Void)

    public let writer: any DatabaseWriter

    /// Opens (or creates) the database file at `path`.
    public convenience init(path: String) throws {
        try self.init(writer: DatabasePool(path: path))
    }

    init(writer: any DatabaseWriter) {
        self.writer = writer
    }

    /// An empty in-memory database, for tests and previews.
    public static func inMemory() throws -> AppDatabase {
        AppDatabase(writer: try DatabaseQueue())
    }

    /// Registers `migrations` in order and applies those not yet applied. Every Data package's migrations are
    /// registered together, once, at launch; a shipped migration is never edited, only followed by a new one.
    public func register(_ migrations: [Migration]) throws {
        var migrator = DatabaseMigrator()
        for (identifier, migrate) in migrations {
            migrator.registerMigration(identifier, migrate: migrate)
        }
        try migrator.migrate(writer)
    }

    /// The identifiers of the migrations applied so far, sorted.
    public func appliedMigrations() throws -> [String] {
        try writer.read { db in
            try DatabaseMigrator().appliedIdentifiers(db).sorted()
        }
    }
}
