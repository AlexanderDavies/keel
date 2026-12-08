# iOS app — presentation examples

The guide's §5 code in full, with each subsection's text.

## 5. Presentation

SwiftUI + Observation. No `ObservableObject`/Combine for new code. One view model per screen.

### 5.1 Views are dumb

```swift
struct OrderListView: View {
    @State private var model: OrderListViewModel

    init(model: OrderListViewModel) { _model = State(initialValue: model) }

    var body: some View {
        List(model.orders) { OrderRow(order: $0) }
            .overlay { if model.orders.isEmpty { EmptyState(.noOrders) } }
            .safeAreaInset(edge: .top) { if model.isOffline { OfflineBanner() } }
            .refreshable { await model.refresh() }
            .task { await model.onAppear() }
            .onDisappear { model.stop() }
    }
}
```

### 5.2 `@MainActor @Observable` view models

```swift
@MainActor @Observable
final class OrderListViewModel {
    private(set) var orders: [OrderDisplayModel] = []
    private(set) var isOffline = false
    private(set) var error: UserFacingError?

    private let repository: OrderRepository
    private let mapper: OrderDisplayMapper
    private var updatesTask: Task<Void, Never>?

    init(repository: OrderRepository, mapper: OrderDisplayMapper) {
        self.repository = repository
        self.mapper = mapper
    }

    func onAppear() async {
        orders = mapper.list(await repository.localOrders())    // local first (§6.5)
        if updatesTask == nil {                                  // appear can fire more than once
            updatesTask = Task { [weak self] in
                guard let stream = await self?.repository.updates() else { return }
                for await snapshot in stream { self?.apply(snapshot) }
            }
        }
        await refresh()
    }

    func refresh() async {
        do { try await repository.sync(); isOffline = false }
        catch SyncError.offline { isOffline = true }
        catch { self.error = UserFacingError(error) }           // surfaced, never swallowed (§14)
    }

    func stop() {
        updatesTask?.cancel()
        updatesTask = nil
    }

    private func apply(_ snapshot: [Order]) { orders = mapper.list(snapshot) }
}
```

### 5.3 Display models
Map domain → `*DisplayModel` (formatted dates, localized status, resolved styling) in a mapper outside the view
and view model. Relative dates come from one formatter with an injected clock, calendar, and locale.

```swift
struct OrderDisplayModel: Identifiable, Equatable {
    let id: OrderId
    let title: String
    let placedAt: String
    let status: OrderStatus
    let accessibilityLabel: String     // §12.1
}
```

### 5.4 Navigation — `NavigationStack` + enum routes

```swift
enum OrdersRoute: Hashable {
    case detail(OrderId)
    case edit(OrderId)
}

@MainActor @Observable
final class OrdersRouter {
    var path: [OrdersRoute] = []
    func open(_ route: OrdersRoute) { path.append(route) }
    func popToRoot() { path.removeAll() }
}
```

```swift
NavigationStack(path: $router.path) {
    OrderListView(model: factory.orderList())
        .navigationDestination(for: OrdersRoute.self) { route in
            switch route {
            case .detail(let id): OrderDetailView(model: factory.orderDetail(id))
            case .edit(let id):   EditOrderView(model: factory.editOrder(id))
            }
        }
}
```

Routes are also the deep-link target (§11.4).

### 5.5 Previews with fakes
Every screen has `#Preview`s built from fakes for the key states — loading, empty, populated, offline, error,
large Dynamic Type, dark mode. The same fakes the tests use; never live services.

```swift
#Preview("Offline") {
    OrderListView(model: .preview(repository: FakeOrderRepository(local: [.sample], syncResult: .offline)))
}
```
