import os

/// `OSSignposter` intervals around launch, sync and heavy work, visible in Instruments.
public enum Signposts {
    public static func signposter(category: String) -> OSSignposter {
        OSSignposter(subsystem: Log.subsystem, category: category)
    }

    /// Runs `work` inside a signposted interval named `name`, on the caller's actor.
    public static func interval<T>(
        _ name: StaticString,
        category: String = "performance",
        isolation: isolated (any Actor)? = #isolation,
        _ work: () async throws -> T
    ) async rethrows -> T {
        let signposter = signposter(category: category)
        let state = signposter.beginInterval(name, id: signposter.makeSignpostID())
        defer { signposter.endInterval(name, state) }
        return try await work()
    }
}
