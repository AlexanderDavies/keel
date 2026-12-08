import CoreGraphics

/// The spacing grid (4 pt steps), the corner radius and the minimum hit target (guide §12.1, §13.2).
public enum Spacing {
    public static let xSmall: CGFloat = 4
    public static let small: CGFloat = 8
    public static let medium: CGFloat = 16
    public static let large: CGFloat = 24
    public static let xLarge: CGFloat = 32
    public static let cornerRadius: CGFloat = 12
    /// Every tappable element is at least this tall and wide.
    public static let minimumHitTarget: CGFloat = 44
}
