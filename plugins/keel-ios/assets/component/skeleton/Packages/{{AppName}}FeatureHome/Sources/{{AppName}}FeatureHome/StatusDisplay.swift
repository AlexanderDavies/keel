/// What Home shows for a server status: formatted, localized and with its accessibility label (guide §5.3, §12.1).
public struct StatusDisplay: Equatable, Sendable {
    public let title: String
    public let detail: String
    public let accessibilityLabel: String
    public let isHealthy: Bool
}
