import os

/// `os.Logger`s for the app, one subsystem (the bundle id) and a category per concern, e.g. `home.sync`.
///
/// Values are redacted unless marked `privacy: .public`; mark only ids, counts, codes and the server `traceId` public:
/// `log.error("ping failed code=\(code, privacy: .public) traceId=\(traceId, privacy: .public)")`. Never `print()`.
public enum Log {
    public static let subsystem = "{{bundle_id}}"

    public static func logger(category: String) -> Logger {
        Logger(subsystem: subsystem, category: category)
    }
}
