import SwiftUI
import {{AppName}}DataHome
import {{AppName}}UI

/// The Home screen: the server's status from the local store, refreshed from the server; an offline banner, and a
/// recoverable error state. Logic lives in `HomeViewModel`; this view only renders its state.
@MainActor
public struct HomeView: View {
    @State private var model: HomeViewModel

    public init(model: HomeViewModel) {
        _model = State(initialValue: model)
    }

    public var body: some View {
        content
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
            .background(ColorToken.background)
            .navigationTitle(Text("home.title", bundle: .module))
            .task { await model.load() }
            .refreshable { await model.load() }
    }

    private static let errorTitle = LocalizedStringResource("home.error.title", bundle: .atURL(Bundle.module.bundleURL))

    private func reload() {
        Task { await model.load() }
    }

    @ViewBuilder private var content: some View {
        switch model.state {
        case .loading:
            ProgressView {
                Text("home.loading", bundle: .module)
            }
            .padding(Spacing.xLarge)
            .accessibilityIdentifier("home.loading")
        case let .loaded(display, offline):
            ScrollView {
                VStack(spacing: 0) {
                    if offline {
                        OfflineBanner()
                    }
                    StatusCard(display: display)
                        .padding(Spacing.medium)
                }
            }
        case let .failed(message, retry):
            ScrollView {
                ErrorState(title: Self.errorTitle, message: message, retry: retry ? reload : nil)
                    .accessibilityIdentifier("home.error")
            }
        }
    }
}

/// The status, as one accessibility element.
@MainActor
private struct StatusCard: View {
    let display: StatusDisplay

    var body: some View {
        HStack(alignment: .top, spacing: Spacing.medium) {
            Image(systemName: display.isHealthy ? "checkmark.circle.fill" : "exclamationmark.circle.fill")
                .font(.title)
                .foregroundStyle(display.isHealthy ? ColorToken.success : ColorToken.danger)
            VStack(alignment: .leading, spacing: Spacing.xSmall) {
                Text(display.title)
                    .font(TypeToken.title)
                    .foregroundStyle(ColorToken.textPrimary)
                Text(display.detail)
                    .font(TypeToken.body)
                    .foregroundStyle(ColorToken.textSecondary)
            }
            Spacer(minLength: 0)
        }
        .padding(Spacing.medium)
        .background(ColorToken.surface, in: RoundedRectangle(cornerRadius: Spacing.cornerRadius))
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(display.accessibilityLabel)
        .accessibilityIdentifier("home.status")
    }
}

// Previews from the same fakes the tests use (guide §5.5).
@MainActor
private func homePreview(_ replies: [FakeHomeClient.Reply], stored: ServerStatus? = nil) -> some View {
    NavigationStack {
        HomeView(model: HomeViewModel(
            client: FakeHomeClient(replies),
            repository: FakeStatusRepository(stored: stored),
            mapper: StatusDisplayMapper()
        ))
    }
}

#Preview("Loading") {
    homePreview([.never])
}

#Preview("Populated") {
    homePreview([.status(.sample)])
}

#Preview("Offline") {
    homePreview([.offline], stored: .sample)
}

#Preview("Error") {
    homePreview([.serverError(traceId: "4bf92f3577b34da6a3ce929d0e0e4736")])
}

#Preview("Large text") {
    homePreview([.status(.sample)])
        .environment(\.dynamicTypeSize, .accessibility3)
}

#Preview("Dark") {
    homePreview([.offline], stored: .sample)
        .preferredColorScheme(.dark)
}
