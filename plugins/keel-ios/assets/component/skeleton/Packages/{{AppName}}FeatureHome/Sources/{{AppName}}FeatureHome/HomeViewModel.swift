import Foundation
import Observation
import {{AppName}}DataHome

/// Home's state: the saved server status first (offline-first, guide §6.5), then a fresh `ping()`, saved and shown.
@MainActor
@Observable
public final class HomeViewModel {
    public enum State: Equatable {
        case loading
        case loaded(StatusDisplay, offline: Bool)
        case failed(message: LocalizedStringResource, retry: Bool)
    }

    public private(set) var state: State = .loading

    private let client: any HomeClient
    private let repository: any StatusRepository
    private let mapper: StatusDisplayMapper
    private var isLoading = false

    public init(client: any HomeClient, repository: any StatusRepository, mapper: StatusDisplayMapper) {
        self.client = client
        self.repository = repository
        self.mapper = mapper
    }

    /// Shows the saved status, then asks the server. A load already running makes this a no-op; a cancelled load
    /// leaves the screen as it was.
    public func load() async {
        guard !isLoading else { return }
        isLoading = true
        defer { isLoading = false }

        // An unreadable store shows nothing saved; the server's answer still arrives (and is saved again).
        let stored = try? await repository.latest()
        if let stored {
            state = .loaded(mapper.display(stored), offline: false)
        } else if case .failed = state {
            state = .loading
        }

        let fresh: ServerStatus
        do {
            fresh = try await client.ping()
        } catch {
            show(HomeFailure(error), stored: stored)
            return
        }
        // A failed save still shows the fresh status: it is correct now, and the next load saves it.
        try? await repository.save(fresh)
        state = .loaded(mapper.display(fresh), offline: false)
    }

    private func show(_ failure: HomeFailure, stored: ServerStatus?) {
        switch failure {
        case .cancelled:
            return
        case .offline:
            if let stored {
                state = .loaded(mapper.display(stored), offline: true)
            } else {
                state = .failed(message: Self.text("home.error.offline"), retry: true)
            }
        case .upgradeRequired:
            state = .failed(message: Self.text("home.error.upgrade"), retry: false)
        case let .unavailable(traceId?):
            state = .failed(message: LocalizedStringResource("home.error.server.reference \(traceId)", bundle: Self.bundle),
                            retry: true)
        case .unavailable(traceId: nil):
            state = .failed(message: Self.text("home.error.server"), retry: true)
        }
    }

    private static let bundle = LocalizedStringResource.BundleDescription.atURL(Bundle.module.bundleURL)

    private static func text(_ key: String.LocalizationValue) -> LocalizedStringResource {
        LocalizedStringResource(key, bundle: bundle)
    }
}
