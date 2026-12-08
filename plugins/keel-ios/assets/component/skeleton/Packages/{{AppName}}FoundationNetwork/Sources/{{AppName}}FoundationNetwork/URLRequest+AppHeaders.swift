import Foundation

extension URLRequest {
    public static let appVersionHeader = "X-App-Version"
    /// Seconds a request may wait for data before it times out.
    public static let requestTimeout: TimeInterval = 15

    /// This request as the app sends it: `X-App-Version` set, JSON accepted, the timeout at most `requestTimeout`.
    public func prepared(appVersion: String) -> URLRequest {
        var request = self
        request.setValue(appVersion, forHTTPHeaderField: Self.appVersionHeader)
        if request.value(forHTTPHeaderField: "Accept") == nil {
            request.setValue("application/json", forHTTPHeaderField: "Accept")
        }
        request.timeoutInterval = min(request.timeoutInterval, Self.requestTimeout)
        return request
    }
}
