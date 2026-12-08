import Foundation
import {{AppName}}FoundationDiagnostics
import {{AppName}}FoundationStorage

/// `StatusRepository` on the app's GRDB database (`HomeMigrations` registered). GRDB types and errors stay in this
/// file: a failure is logged here and thrown as `StatusStoreError`.
public struct GRDBStatusRepository: StatusRepository {
    private let database: AppDatabase
    private let log = Log.logger(category: "home.store")

    public init(database: AppDatabase) {
        self.database = database
    }

    public func latest() async throws -> ServerStatus? {
        do {
            return try await database.writer.read { db in
                try StatusRecord.fetchOne(db, key: StatusRecord.onlyRow)?.serverStatus
            }
        } catch {
            log.error("status read failed: \(Self.describe(error), privacy: .public)")
            throw StatusStoreError.readFailed
        }
    }

    public func save(_ status: ServerStatus) async throws {
        do {
            try await database.writer.write { db in
                try StatusRecord(status).save(db)
            }
        } catch {
            log.error("status write failed: \(Self.describe(error), privacy: .public)")
            throw StatusStoreError.writeFailed
        }
    }

    public func wipeUserData() async throws {
        do {
            _ = try await database.writer.write { db in
                try StatusRecord.deleteAll(db)
            }
        } catch {
            log.error("status wipe failed: \(Self.describe(error), privacy: .public)")
            throw StatusStoreError.wipeFailed
        }
    }

    /// The error's kind and SQLite code only, never row content.
    private static func describe(_ error: any Error) -> String {
        if let error = error as? DatabaseError {
            return "SQLite \(error.resultCode.rawValue)/\(error.extendedResultCode.rawValue)"
        }
        return String(describing: type(of: error))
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
