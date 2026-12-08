import Foundation

/// Small secrets (tokens, keys) by name. The app uses `KeychainKeyStorage`; tests use `InMemoryKeyStorage`.
public protocol KeyStorage: Sendable {
    func get(key: String) throws -> Data?
    func set(_ value: Data, key: String) throws
    func delete(key: String) throws
}
