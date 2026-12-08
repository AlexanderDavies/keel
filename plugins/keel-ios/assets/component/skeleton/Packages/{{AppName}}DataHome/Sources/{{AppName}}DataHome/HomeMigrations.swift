import {{AppName}}FoundationStorage

/// Home's schema, append-only (guide §6.3): never edit a shipped migration, add the next one after it.
public enum HomeMigrations {
    public static let all: [AppDatabase.Migration] = [
        // Retention: one row, the latest status (GRDBStatusRepository replaces it on every save); wiped on sign-out.
        ("v1.status", { db in
            try db.create(table: "status") { t in
                t.column("id", .integer).primaryKey()
                t.column("status", .text).notNull()
                t.column("checkedAt", .datetime).notNull()
                t.column("traceId", .text)
            }
        }),
    ]
}
