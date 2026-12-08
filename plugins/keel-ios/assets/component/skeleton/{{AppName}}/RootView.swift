import SwiftUI

/// Placeholder first screen; the Home feature replaces it.
@MainActor
struct RootView: View {
    var body: some View {
        Text("root.placeholder")
            .font(.title2)
            .multilineTextAlignment(.center)
            .padding()
            .accessibilityIdentifier("root.placeholder")
    }
}

#Preview {
    RootView()
}
