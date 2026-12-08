import Foundation
import Testing
import {{AppName}}FoundationStorage

struct InMemoryKeyStorageTests {
    @Test func storedValue_get_returnsIt() throws {
        let storage = InMemoryKeyStorage()

        try storage.set(Data("token".utf8), key: "access")

        #expect(try storage.get(key: "access") == Data("token".utf8))
        #expect(try storage.get(key: "refresh") == nil)
    }

    @Test func deletedValue_get_isNil() throws {
        let storage = InMemoryKeyStorage(["access": Data("token".utf8)])

        try storage.delete(key: "access")

        #expect(try storage.get(key: "access") == nil)
    }

    @Test func concurrentWrites_set_keepEveryValue() async throws {
        let storage = InMemoryKeyStorage()

        await withTaskGroup(of: Void.self) { group in
            for index in 0..<50 {
                group.addTask { try? storage.set(Data([UInt8(index)]), key: "k\(index)") }
            }
        }

        for index in 0..<50 {
            #expect(try storage.get(key: "k\(index)") == Data([UInt8(index)]))
        }
    }
}
