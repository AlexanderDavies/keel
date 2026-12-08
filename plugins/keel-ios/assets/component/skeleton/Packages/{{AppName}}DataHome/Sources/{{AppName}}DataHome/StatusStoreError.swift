/// Why Home's local store failed, mapped at the repository boundary so no GRDB error reaches the feature (guide §14.1).
/// The underlying error is logged where it happens (`home.store`).
public enum StatusStoreError: Error, Equatable, Sendable {
    case readFailed
    case writeFailed
    case wipeFailed
}
