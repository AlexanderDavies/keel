import Foundation
import {{AppName}}FoundationStorage

/// `StatusRepository` on the app's GRDB database (`HomeMigrations` registered). GRDB types stay in this file.
public struct GRDBStatusRepository: StatusRepository {
    private let database: AppDatabase

    public init(database: AppDatabase) {
        self.database = database
    }

    public func latest() async throws -> ServerStatus? {
        try await database.writer.read { db in
            try StatusRecord.fetchOne(db, key: StatusRecord.onlyRow)?.serverStatus
        }
    }

    public func save(_ status: ServerStatus) async throws {
        try await database.writer.write { db in
            try StatusRecord(status).save(db)
        }
    }
}

/// The `status` table's one row.
private struct StatusRecord: Codable, FetchableRecord, PersistableRecord {
    static let databaseTableName = "status"
    static let onlyRow: Int64 = 1

    var id: Int64
    var status: String
    var checkedAt: Date
    var traceId: String?

    init(_ value: ServerStatus) {
        id = Self.onlyRow
        status = value.status
        checkedAt = value.checkedAt
        traceId = value.traceId
    }

    var serverStatus: ServerStatus {
        ServerStatus(status: status, checkedAt: checkedAt, traceId: traceId)
    }
}
