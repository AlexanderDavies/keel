import SwiftUI

/// Shown above content rendered from the local store while the server can't be reached.
@MainActor
public struct OfflineBanner: View {
    public init() {}

    public var body: some View {
        Label {
            Text("offline.banner", bundle: .module)
                .font(TypeToken.footnote)
                .fixedSize(horizontal: false, vertical: true)
        } icon: {
            Image(systemName: "wifi.slash")
                .accessibilityHidden(true)
        }
        .foregroundStyle(ColorToken.warningText)
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, Spacing.medium)
        .padding(.vertical, Spacing.small)
        .background(ColorToken.warningBackground)
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("ui.offlineBanner")
    }
}
