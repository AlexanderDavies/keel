/// A `StatusRepository` in memory, for tests and previews. `failNext(with:)` makes the next call throw.
public actor FakeStatusRepository: StatusRepository {
    private var stored: ServerStatus?
    private var nextError: (any Error)?
    /// Every status saved, in order.
    public private(set) var saved: [ServerStatus] = []
    /// How many times `wipeUserData()` succeeded.
    public private(set) var wipeCount = 0

    public init(stored: ServerStatus? = nil) {
        self.stored = stored
    }

    public func failNext(with error: any Error) {
        nextError = error
    }

    public func latest() async throws -> ServerStatus? {
        try throwIfFailing()
        return stored
    }

    public func save(_ status: ServerStatus) async throws {
        try throwIfFailing()
        stored = status
        saved.append(status)
    }

    public func wipeUserData() async throws {
        try throwIfFailing()
        stored = nil
        wipeCount += 1
    }

    private func throwIfFailing() throws {
        if let error = nextError {
            nextError = nil
            throw error
        }
    }
}
