import Foundation

/// Maps the wire type to the domain type, so nothing above the client sees `PingResponse`.
enum StatusMapper {
    static func status(from response: PingResponse, traceId: String?, checkedAt: Date) -> ServerStatus {
        ServerStatus(status: response.status, checkedAt: checkedAt, traceId: traceId)
    }
}
