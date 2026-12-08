import Foundation
import {{AppName}}DataHome

/// `ServerStatus` → `StatusDisplay`, with an injected locale and time zone so tests and previews are stable.
public struct StatusDisplayMapper: Sendable {
    private let locale: Locale
    private let timeZone: TimeZone

    public init(locale: Locale = .current, timeZone: TimeZone = .current) {
        self.locale = locale
        self.timeZone = timeZone
    }

    public func display(_ status: ServerStatus) -> StatusDisplay {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = timeZone
        let time = status.checkedAt.formatted(
            Date.FormatStyle(date: .omitted, time: .shortened, locale: locale, calendar: calendar, timeZone: timeZone)
        )
        let title = status.isOK
            ? String(localized: "home.status.ok", bundle: .module, locale: locale)
            : String(localized: "home.status.other \(status.status)", bundle: .module, locale: locale)
        let detail = String(localized: "home.status.checkedAt \(time)", bundle: .module, locale: locale)
        return StatusDisplay(
            title: title,
            detail: detail,
            accessibilityLabel: String(localized: "home.status.accessibility \(title) \(detail)", bundle: .module, locale: locale),
            isHealthy: status.isOK
        )
    }
}
