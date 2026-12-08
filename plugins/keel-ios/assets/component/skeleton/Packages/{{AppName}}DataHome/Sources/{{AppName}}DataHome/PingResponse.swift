/// The wire shape of ping's `data` (docs/contracts/ping.md). Tolerant: unknown fields are ignored.
struct PingResponse: Decodable, Equatable, Sendable {
    let status: String
}
