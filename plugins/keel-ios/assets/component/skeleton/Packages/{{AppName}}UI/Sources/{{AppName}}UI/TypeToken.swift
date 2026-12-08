import SwiftUI

/// The type styles (guide §12.1, §13.2): system text styles only, so every one scales with Dynamic Type.
public enum TypeToken {
    public static let title = Font.title2.weight(.semibold)
    public static let headline = Font.headline
    public static let body = Font.body
    public static let footnote = Font.footnote
}
