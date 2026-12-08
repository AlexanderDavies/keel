import SwiftUI

/// A screen or section with nothing to show yet: an icon, a title and one line saying what will appear.
@MainActor
public struct EmptyState: View {
    private let title: LocalizedStringResource
    private let message: LocalizedStringResource
    private let systemImage: String

    public init(title: LocalizedStringResource, message: LocalizedStringResource, systemImage: String) {
        self.title = title
        self.message = message
        self.systemImage = systemImage
    }

    public var body: some View {
        VStack(spacing: Spacing.small) {
            Image(systemName: systemImage)
                .font(.largeTitle)
                .foregroundStyle(ColorToken.textSecondary)
                .accessibilityHidden(true)
            Text(title)
                .font(TypeToken.headline)
                .fixedSize(horizontal: false, vertical: true)
                .foregroundStyle(ColorToken.textPrimary)
            Text(message)
                .font(TypeToken.body)
                .fixedSize(horizontal: false, vertical: true)
                .foregroundStyle(ColorToken.textSecondary)
        }
        .multilineTextAlignment(.center)
        .frame(maxWidth: .infinity)
        .padding(Spacing.large)
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("ui.emptyState")
    }
}
