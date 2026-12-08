import Foundation
import os

/// A `KeyStorage` in memory, for tests and previews.
public final class InMemoryKeyStorage: KeyStorage {
    private let values: OSAllocatedUnfairLock<[String: Data]>

    public init(_ values: [String: Data] = [:]) {
        self.values = OSAllocatedUnfairLock(initialState: values)
    }

    public func get(key: String) throws -> Data? {
        values.withLock { $0[key] }
    }

    public func set(_ value: Data, key: String) throws {
        values.withLock { $0[key] = value }
    }

    public func delete(key: String) throws {
        values.withLock { _ = $0.removeValue(forKey: key) }
    }
}
