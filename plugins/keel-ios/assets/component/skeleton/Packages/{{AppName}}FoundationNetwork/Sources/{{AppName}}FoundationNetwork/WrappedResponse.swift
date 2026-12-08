import Foundation

/// The server's envelope, the same on every endpoint: `{"data": T|null, "errors": [...]|null, "traceId": "..."}`.
/// Decoding is tolerant: unknown fields are ignored and missing optional fields are absent.
public struct WrappedResponse<T: Decodable & Sendable>: Decodable, Sendable {
    public let data: T?
    public let errors: [APIErrorItem]?
    public let traceId: String?
}

/// One entry of the envelope's `errors`. `message` is for logs, not for display unless designed as user copy.
public struct APIErrorItem: Decodable, Equatable, Sendable {
    public let code: String
    public let message: String
    public let field: String?

    public init(code: String, message: String, field: String? = nil) {
        self.code = code
        self.message = message
        self.field = field
    }
}
