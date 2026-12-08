import Foundation
import Testing
import {{AppName}}FoundationUtilities

struct ClientIDTests {
    @Test func newIDs_init_areDistinctLowercaseUUIDs() {
        let first = ClientID()
        let second = ClientID()

        #expect(first != second)
        #expect(UUID(uuidString: first.rawValue) != nil)
        #expect(first.rawValue == first.rawValue.lowercased())
        #expect(first.description == first.rawValue)
    }

    @Test func uuidString_init_normalisesCase() throws {
        let id = try #require(ClientID("E621E1F8-C36C-495A-93FC-0C247A3E6E5F"))

        #expect(id.rawValue == "e621e1f8-c36c-495a-93fc-0c247a3e6e5f")
        #expect(ClientID("e621e1f8-c36c-495a-93fc-0c247a3e6e5f") == id)
    }

    @Test func notAUUID_init_isNil() {
        #expect(ClientID("order-1") == nil)
    }

    @Test func codable_roundTrip_isASingleString() throws {
        let id = ClientID()
        let data = try JSONEncoder().encode([id])

        #expect(String(bytes: data, encoding: .utf8) == "[\"\(id.rawValue)\"]")
        #expect(try JSONDecoder().decode([ClientID].self, from: data) == [id])
    }

    @Test func invalidString_decode_throws() {
        #expect(throws: DecodingError.self) {
            try JSONDecoder().decode([ClientID].self, from: Data("[\"nope\"]".utf8))
        }
    }
}
