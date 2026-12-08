# iOS app — architecture examples

The guide's code for §1.5, §2.1, §4.3 and §4.4, in full.

## 1. Architectural principles

### 1.5 Offline-first and loss-free
The local store is the source of truth; the UI renders from it immediately and reconciles later; user writes
are persisted before they're sent and never lost (§8).

```mermaid
graph TD
    App["<App>App<br/>(composition root + entry)"]
    Feature["<App>Feature*<br/>(screens · routing · view models)"]
    Data["<App>Data*<br/>(repositories · store · clients · sync · mappers)"]
    Foundation["<App>Foundation*<br/>(Network · Storage · Auth · Diagnostics · Utilities)"]
    UI["<App>UI<br/>(design system)"]

    App --> Feature
    Feature --> Data
    Data --> Foundation
    App --> UI
    Feature --> UI

    Tests["Swift Testing / XCUITest / Snapshot<br/>(fakes · no backend)"] -.->|inject fakes at every protocol seam| Feature
```

## 2. Project layout & naming

### 2.1 The package graph compile-enforces the layering

```swift
// Packages/<App>FeatureOrders/Package.swift
let package = Package(
    name: "<App>FeatureOrders",
    defaultLocalization: "en",
    platforms: [.iOS(.v17)],
    products: [.library(name: "<App>FeatureOrders", targets: ["<App>FeatureOrders"])],
    dependencies: [
        .package(path: "../<App>DataOrders"),   // ↓ Data
        .package(path: "../<App>UI"),           // → design system
        // No sibling <App>Feature*, no <App>FoundationNetwork — the graph forbids it.
    ],
    targets: [
        .target(name: "<App>FeatureOrders", dependencies: [
            .product(name: "<App>DataOrders", package: "<App>DataOrders"),
            .product(name: "<App>UI", package: "<App>UI"),
        ]),
        .testTarget(name: "<App>FeatureOrdersTests", dependencies: ["<App>FeatureOrders"]),
    ]
)
```

The walking skeleton may start in one target; split along these seams as features grow. The direction is
enforced from the first split.

## 4. Dependency injection & composition

### 4.3 The composition root

```swift
@main
struct <App>App: App {
    @State private var environment: AppEnvironment

    init() {
        do { _environment = State(initialValue: try AppEnvironment.live()) }
        catch { _environment = State(initialValue: .unavailable(error)) }   // recoverable error screen
    }

    var body: some Scene {
        WindowGroup { RootView(environment: environment) }
    }
}

/// The one place concrete types are chosen and wired.
struct AppEnvironment {
    let orderRepository: OrderRepository
    let auth: AuthService
    let flags: FeatureFlags

    static func live() throws -> AppEnvironment {
        let db = try AppDatabase.openDefault()
        let auth = AppAuthService(config: .current)
        let client = URLSessionOrdersClient(session: .pinned(), tokens: auth, appVersion: .current)
        return AppEnvironment(
            orderRepository: GRDBOrderRepository(db: db, client: client),
            auth: auth,
            flags: RemoteFeatureFlags(defaults: .bundled)
        )
    }
}
```

No `try!` in the composition root — a failed store open becomes a visible, recoverable state. Tests and
previews build `AppEnvironment` from fakes.

### 4.4 View-model factory

```swift
@MainActor
struct ViewModelFactory {
    let environment: AppEnvironment
    func orderList() -> OrderListViewModel {
        OrderListViewModel(repository: environment.orderRepository, mapper: OrderDisplayMapper())
    }
}
```
