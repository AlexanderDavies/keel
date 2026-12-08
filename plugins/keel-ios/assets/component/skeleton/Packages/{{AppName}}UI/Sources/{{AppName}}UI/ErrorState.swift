import SwiftUI

/// A recoverable failure (guide §14.2): what went wrong in user copy, and "Try again" when retrying can help.
@MainActor
public struct ErrorState: View {
    private let title: LocalizedStringResource
    private let message: LocalizedStringResource
    private let retry: (@MainActor () -> Void)?

    public init(title: LocalizedStringResource, message: LocalizedStringResource, retry: (@MainActor () -> Void)?) {
        self.title = title
        self.message = message
        self.retry = retry
    }

    public var body: some View {
        VStack(spacing: Spacing.medium) {
            VStack(spacing: Spacing.small) {
                Image(systemName: "exclamationmark.triangle")
                    .font(.largeTitle)
                    .foregroundStyle(ColorToken.danger)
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
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("ui.errorState")
            if let retry {
                Button(action: retry) {
                    Text("errorState.retry", bundle: .module)
                        .font(TypeToken.headline)
                        .fixedSize(horizontal: false, vertical: true)
                        .foregroundStyle(ColorToken.onAccent)
                        .padding(.horizontal, Spacing.large)
                        .padding(.vertical, Spacing.small)
                        .frame(minWidth: Spacing.minimumHitTarget, minHeight: Spacing.minimumHitTarget)
                        .background(ColorToken.accent, in: RoundedRectangle(cornerRadius: Spacing.cornerRadius))
                }
                .accessibilityIdentifier("ui.errorState.retry")
            }
        }
        .multilineTextAlignment(.center)
        .frame(maxWidth: .infinity)
        .padding(Spacing.large)
    }
}
