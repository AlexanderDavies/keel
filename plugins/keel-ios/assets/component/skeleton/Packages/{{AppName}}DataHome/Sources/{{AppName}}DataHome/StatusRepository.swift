/// Home's local store: the last server status this device saw, kept so Home renders before any network call.
public protocol StatusRepository: Sendable {
    /// The last saved status, or nil before the first successful ping.
    func latest() async throws -> ServerStatus?
    /// Saves `status` as the latest, replacing the previous one.
    func save(_ status: ServerStatus) async throws
}
