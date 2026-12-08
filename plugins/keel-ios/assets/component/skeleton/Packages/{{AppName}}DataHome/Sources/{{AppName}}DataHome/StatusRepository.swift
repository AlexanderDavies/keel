/// Home's local store: the last server status this device saw, kept so Home renders before any network call.
/// Implementations log a failure and throw `StatusStoreError`, never a storage-library error.
public protocol StatusRepository: Sendable {
    /// The last saved status, or nil before the first successful ping.
    func latest() async throws -> ServerStatus?
    /// Saves `status` as the latest, replacing the previous one.
    func save(_ status: ServerStatus) async throws
    /// Deletes everything this store saved for the user: called on sign-out (guide §6.6).
    func wipeUserData() async throws
}
