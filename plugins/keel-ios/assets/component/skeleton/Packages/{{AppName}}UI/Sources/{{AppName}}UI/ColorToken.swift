import SwiftUI
import UIKit

/// The colour tokens (guide §13.2): each has a light and a dark value, and every text/background pair meets WCAG AA
/// (4.5:1) in both. Components and features use these, never ad-hoc colours.
public enum ColorToken {
    /// The screen background.
    public static let background = dynamic(light: 0xFFFFFF, dark: 0x000000)
    /// Cards and grouped content on `background`.
    public static let surface = dynamic(light: 0xF2F2F7, dark: 0x1C1C1E)
    /// Body text and titles.
    public static let textPrimary = dynamic(light: 0x1C1C1E, dark: 0xFFFFFF)
    /// Supporting text: 7:1 on `surface` in light mode, 9:1 in dark.
    public static let textSecondary = dynamic(light: 0x48484D, dark: 0xC7C7CC)
    /// Fills for primary actions, with `onAccent` text (the app's AccentColor).
    public static let accent = dynamic(light: 0x004DB3, dark: 0x004DB3)
    /// Text and icons on `accent`.
    public static let onAccent = dynamic(light: 0xFFFFFF, dark: 0xFFFFFF)
    /// The offline banner's background, with `warningText`.
    public static let warningBackground = dynamic(light: 0xFFF4CE, dark: 0x4D3B00)
    public static let warningText = dynamic(light: 0x5C4400, dark: 0xFFE69C)
    /// A healthy status glyph.
    public static let success = dynamic(light: 0x1B6E2E, dark: 0x7EE2A0)
    /// An error glyph.
    public static let danger = dynamic(light: 0xB3261E, dark: 0xFF8A80)

    static func dynamic(light: UInt32, dark: UInt32) -> Color {
        Color(uiColor: UIColor { traits in
            rgb(traits.userInterfaceStyle == .dark ? dark : light)
        })
    }

    static func rgb(_ hex: UInt32) -> UIColor {
        UIColor(
            red: CGFloat((hex >> 16) & 0xFF) / 255,
            green: CGFloat((hex >> 8) & 0xFF) / 255,
            blue: CGFloat(hex & 0xFF) / 255,
            alpha: 1
        )
    }
}
