---
name: testing
description: Use when writing or reviewing tests in the iOS app, such as Swift Testing on fakes, in-memory GRDB, contract fixtures, XCUITest flows, snapshots, the coverage gate or spec scenario tags.
paths: ["app/**"]
---

Carries guide §18.

# iOS app — testing

> § numbers are sections of the iOS architecture guide, carried here whole; the plugin README maps each section
> to its skill. `<App>` is the app's name.

## 18. Testing

### 18.1 Swift Testing is the inner loop

```swift
import Testing
@testable import <App>FeatureOrders

@MainActor
struct OrderListViewModelTests {
    @Test func localOrdersExist_onAppear_rendersBeforeSync() async throws {
        let repo = FakeOrderRepository(local: [.sample], syncResult: .offline)
        let model = OrderListViewModel(repository: repo, mapper: OrderDisplayMapper())

        await model.onAppear()

        #expect(model.orders.map(\.id) == [Order.sample.id])
        #expect(model.isOffline)
    }
}
```

### 18.2 Test matrix

| Type | Tool | Scope |
|------|------|-------|
| Logic | Swift Testing | view models, repositories, sync, mappers — vs fakes |
| Data | Swift Testing | real GRDB on an in-memory (encrypted if applicable) database |
| Contract | Swift Testing | decode `docs/contracts/` fixtures; fakes serve fixture data |
| SDK behaviour | Swift Testing | real SDK in-process where it needs no network (e.g. reproduce races) |
| UI flow | XCUITest | navigation + interaction; accessibility audit |
| Snapshot | snapshot library | every `<App>UI` component and key screen states |

### 18.3 Fakes
In-memory fakes per protocol with controls (`deliver(_:)`, `failNext(with:)`). Prefer fakes to mocks; assert
behaviour, not call counts, unless the call *is* the behaviour.

### 18.4 Contract fixtures
A fixture-decode test fails when the wire shape drifts. Refresh fixtures with each contract change.

### 18.5 Coverage gate
≥ 90% on the app's own sources. Excluded: `*View.swift`, app entry, generated code, and **thin platform-edge
adapters** (real `URLSession` transport, AppAuth, Keychain) verified by manual E2E. Extract any logic they
contain into tested types.

### 18.6 Naming & scenario tags
`state_action_outcome` (project `CLAUDE.md` §6). Every test that proves a spec scenario carries its tag in `@Test(…)`
so `keel-specs coverage` can find it: as the display name when it proves one scenario. A comment is not a tag
(coverage skips comments, so a commented-out test never counts).

```swift
@Test("spec:order-placement/replayed-request-returns-the-same-order")
func sameIdempotencyKey_twice_oneOrderExists() async throws { ... }
```

A test that proves several scenarios carries one `.spec(…)` trait each. Define the trait once in the test target:

```swift
struct SpecTrait: TestTrait { let scenario: String }
extension Trait where Self == SpecTrait {
    static func spec(_ scenario: String) -> Self { SpecTrait(scenario: scenario) }
}

@Test(.spec("order-placement/order-is-placed"), .spec("order-placement/total-includes-tax"))
func validBasket_place_orderStoredWithTaxedTotal() async throws { ... }
```

### 18.7 Pitfalls — refuse them
`Task.sleep` to wait; real network or files outside temp/in-memory; business assertions in UI tests; unstable
snapshot inputs; force-unwraps in tests (use `try #require`).

> **In this project:** `scripts/coverage.sh` is the gate (§19.3): SwiftLint, `scripts/check-layers`,
> `xcodegen generate`, the dedicated simulator `<App>-Tests` built from `.test-simulator`, `xcodebuild test
> -test-timeouts-enabled YES` with coverage, then ≥ 90% over `<App>/` and `Packages/*/Sources/`, excluding
> `*View.swift`, the `@main` file, generated code and the thin platform adapters `URLSessionHTTPTransport`,
> `URLSession*Client`, `AppAuth*` and `Keychain*`. Fakes sit beside their protocol (`FakeAuthService`,
> `FakeHTTPTransport`, `FakeHomeClient`, `FakeStatusRepository`, `InMemoryKeyStorage`); `AppDatabase.inMemory()`
> backs data tests. Snapshots use Point-Free `swift-snapshot-testing` at `perceptualPrecision: 0.98`: every `<App>UI`
> component in light, dark and an accessibility size, references in `__Snapshots__/` recorded on the pinned
> simulator; a missing reference is recorded and the test fails once. The UI-test target is `<App>AppUITests`;
> the sign-in UI test (added by `keel-ios:wire-keycloak`) runs only with `KEEL_IOS_SIGNIN_TESTS=1`, against a
> running identity server. Contract fixtures are the project's `docs/contracts/fixtures/`. Run the gate as a
> background task: it takes minutes.
