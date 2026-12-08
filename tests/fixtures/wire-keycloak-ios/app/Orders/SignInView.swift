import OrdersFoundationAuth
import OrdersUI
import SwiftUI

/// The signed-out screen: one button that opens the identity server's hosted sign-in page. The app never asks for a
/// password itself (guide §9.1). Logic lives in `SignInViewModel`.
@MainActor
struct SignInView: View {
    let model: SignInViewModel

    var body: some View {
        ScrollView {
            VStack(spacing: Spacing.large) {
                VStack(spacing: Spacing.small) {
                    Text("signin.title")
                        .font(TypeToken.title)
                        .foregroundStyle(ColorToken.textPrimary)
                    Text("signin.message")
                        .font(TypeToken.body)
                        .foregroundStyle(ColorToken.textSecondary)
                }
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
                if case let .failed(message) = model.state {
                    Text(message)
                        .font(TypeToken.body)
                        .foregroundStyle(ColorToken.danger)
                        .multilineTextAlignment(.center)
                        .fixedSize(horizontal: false, vertical: true)
                        .accessibilityIdentifier("signin.error")
                }
                if model.state == .checking || model.state == .signingIn {
                    ProgressView()
                } else {
                    Button {
                        Task { await model.signIn() }
                    } label: {
                        Text("signin.button")
                            .font(TypeToken.headline)
                            .frame(minHeight: Spacing.minimumHitTarget)
                            .padding(.horizontal, Spacing.large)
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(ColorToken.accent)
                    .accessibilityIdentifier("signin.button")
                }
            }
            .padding(Spacing.xLarge)
            .frame(maxWidth: .infinity)
        }
        .background(ColorToken.background)
    }
}

// Previews from the same fake the tests use (guide §5.5).
#Preview("Signed out") {
    SignInView(model: SignInViewModel(auth: FakeAuthService(signedIn: false)))
}

#Preview("Large text") {
    SignInView(model: SignInViewModel(auth: FakeAuthService(signedIn: false)))
        .environment(\.dynamicTypeSize, .accessibility3)
}
