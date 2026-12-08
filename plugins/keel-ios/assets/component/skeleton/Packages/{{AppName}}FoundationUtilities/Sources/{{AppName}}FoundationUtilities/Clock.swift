import Foundation

/// The current time, injected so tests control it. (Shadows the standard library's `Clock` protocol in modules that
/// import this package; write `Swift.Clock` for that one.)
public protocol Clock: Sendable {
    func now() -> Date
}

/// The device clock.
public struct SystemClock: Clock {
    public init() {}

    public func now() -> Date {
        Date()
    }
}

/// A clock that returns a fixed instant, for tests and previews.
public struct FixedClock: Clock {
    public let instant: Date

    public init(_ instant: Date) {
        self.instant = instant
    }

    public func now() -> Date {
        instant
    }
}
