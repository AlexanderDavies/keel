import Foundation

/// The envelope's `data` for a 2xx response; otherwise the matching `APIError`, carrying the server's `traceId` and
/// first error code when the body is an envelope. Dates in `data` are ISO 8601, with or without fractional seconds.
public func decodeEnvelope<T: Decodable & Sendable>(_ data: Data, response: HTTPURLResponse) throws(APIError) -> T {
    let decoder = JSONDecoder()
    decoder.dateDecodingStrategy = .custom(decodeISO8601)
    // The head alone (errors, traceId) decodes from any envelope, whatever its data; nil when the body isn't one.
    let head = try? decoder.decode(EnvelopeHead.self, from: data)
    switch response.statusCode {
    case 401:
        throw .unauthorized
    case 426:
        throw .upgradeRequired
    case 200..<300:
        let envelope: WrappedResponse<T>
        do {
            envelope = try decoder.decode(WrappedResponse<T>.self, from: data)
        } catch {
            throw .decoding(traceId: head?.traceId)
        }
        if let value = envelope.data {
            return value
        }
        if let first = envelope.errors?.first {
            throw .server(status: response.statusCode, code: first.code, traceId: envelope.traceId)
        }
        throw .decoding(traceId: envelope.traceId)
    default:
        throw .server(status: response.statusCode, code: head?.errors?.first?.code, traceId: head?.traceId)
    }
}

private struct EnvelopeHead: Decodable {
    let errors: [APIErrorItem]?
    let traceId: String?
}

@Sendable
private func decodeISO8601(_ decoder: any Decoder) throws -> Date {
    let container = try decoder.singleValueContainer()
    let text = try container.decode(String.self)
    if let date = try? Date.ISO8601FormatStyle(includingFractionalSeconds: true).parse(text) {
        return date
    }
    if let date = try? Date.ISO8601FormatStyle().parse(text) {
        return date
    }
    throw DecodingError.dataCorruptedError(in: container, debugDescription: "not an ISO 8601 date: \(text)")
}
