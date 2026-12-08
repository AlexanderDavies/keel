import Foundation

/// The envelope's `data` for a 2xx response; otherwise the matching `APIError`, carrying the server's `traceId` and
/// first error code when the body is an envelope. Dates in `data` are ISO 8601, with or without fractional seconds.
public func decodeEnvelope<T: Decodable & Sendable>(_ data: Data, response: HTTPURLResponse) throws(APIError) -> T {
    try decodeTracedEnvelope(data, response: response).value
}

/// `decodeEnvelope`, also returning the envelope's `traceId` (to keep with what was fetched).
public func decodeTracedEnvelope<T: Decodable & Sendable>(
    _ data: Data,
    response: HTTPURLResponse
) throws(APIError) -> (value: T, traceId: String?) {
    let decoder = JSONDecoder()
    decoder.dateDecodingStrategy = .custom(decodeISO8601)
    // The head alone (errors, traceId) decodes from any envelope, whatever its data; nil when the body isn't one.
    let head = try? decoder.decode(EnvelopeHead.self, from: data)
    switch response.statusCode {
    case 401:
        throw .unauthorized
    case 426:
        throw .upgradeRequired
    case 429:
        let retryAfter = retryAfterDuration(response.value(forHTTPHeaderField: "Retry-After"), now: Date())
        throw .rateLimited(retryAfter: retryAfter, traceId: head?.traceId)
    case 200..<300:
        let envelope: WrappedResponse<T>
        do {
            envelope = try decoder.decode(WrappedResponse<T>.self, from: data)
        } catch {
            throw .decoding(traceId: head?.traceId)
        }
        if let value = envelope.data {
            return (value, envelope.traceId)
        }
        if let first = envelope.errors?.first {
            throw .server(status: response.statusCode, code: first.code, traceId: envelope.traceId)
        }
        throw .decoding(traceId: envelope.traceId)
    default:
        throw .server(status: response.statusCode, code: head?.errors?.first?.code, traceId: head?.traceId)
    }
}

/// `Retry-After` as a wait: delay-seconds, or an HTTP-date (a past date is no wait). nil when absent or malformed.
func retryAfterDuration(_ header: String?, now: Date) -> Duration? {
    guard let text = header?.trimmingCharacters(in: .whitespaces), !text.isEmpty else { return nil }
    if text.allSatisfy(\.isNumber) {
        return Int(text).map { .seconds($0) }
    }
    let formatter = DateFormatter()
    formatter.locale = Locale(identifier: "en_US_POSIX")
    formatter.timeZone = TimeZone(identifier: "GMT")
    formatter.dateFormat = "EEE, dd MMM yyyy HH:mm:ss zzz"
    guard let date = formatter.date(from: text) else { return nil }
    return .seconds(max(0, date.timeIntervalSince(now)))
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
