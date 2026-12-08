---
name: architecture
description: Use when deciding where iOS app code belongs or changing its structure, such as layers, the SwiftPM package graph, package and file naming, protocol seams, dependency injection, the composition root or the view-model factory.
paths: ["app/**"]
---

Carries guide §1, §2, §4.

# iOS app — architecture

> § numbers are sections of the iOS architecture guide, carried here whole; the plugin README maps each section
> to its skill. `<App>` is the app's name.

Read before feature work: [references/operating-principles.md](references/operating-principles.md) (the guide's
purpose, stack and §0, with §0.6), [references/anti-patterns.md](references/anti-patterns.md) (§21) and
[references/checklists.md](references/checklists.md) (§22 new app, §23 new feature, §24 when in doubt). Full code
for §1.5, §2.1, §4.3 and §4.4: [references/examples.md](references/examples.md). Project-wide principles
(reliability, observability, security & privacy, contracts, AI failure modes): the project `CLAUDE.md` §6, §7, §9.

## 1. Architectural principles

### 1.1 Layered modules — the dependency rule

```
App  →  Feature  →  Data  →  Foundation        (<App>UI is Foundation-level, used by Feature + App)
```

- **App** — composition root + entry. The only layer that knows every other.
- **Feature** — one vertical slice (screens, routing, view models). Never imports another feature.
- **Data** — repositories, persistence, API clients, sync, mappers. Hides GRDB and `URLSession`.
- **Foundation** — capabilities with **no business logic**: networking, storage, Keychain, auth,
  diagnostics, utilities, design system.

A lower layer cannot import a higher one — the package graph (§2.1) makes it a compile error.

### 1.2 Protocol-defined seams
Every cross-layer boundary is a protocol owned by the consuming side, implemented in the outer layer, and
injected at the composition root (§4.3). It is both the abstraction and the test seam.

### 1.3 TDD is the inner loop
Swift Testing against fakes; XCUITest for flows; snapshots for design-system components (§18).

### 1.4 Make the safe thing the only easy thing
Rules are enforced by where types live and what they can import: a feature can't reach `URLSession`; a type
holding sensitive data doesn't hold a network or logging collaborator.

### 1.5 Offline-first and loss-free
The local store is the source of truth; the UI renders from it immediately and reconciles later; user writes
are persisted before they're sent and never lost (§8).

> **In this project:** `scripts/check-layers` (run by `scripts/coverage.sh` and in CI) fails a wrong-way
> dependency, a feature importing a feature, a Feature importing a Foundation package other than `<App>UI`,
> and a misnamed package.

## 2. Project layout & naming

### 2.1 The package graph compile-enforces the layering

```
app/
├── project.yml                     # XcodeGen — generates <App>.xcodeproj (git-ignored)
├── Podfile                         # only if an SDK isn't SwiftPM-consumable (§10.1)
├── scripts/coverage.sh             # lint → build → test → coverage gate
├── <App>/                          # @main entry + composition root, Info.plist, PrivacyInfo.xcprivacy
├── <App>Tests/  <App>UITests/
└── Packages/
    ├── <App>FoundationUtilities/
    ├── <App>FoundationDiagnostics/ # Logger wrappers, signposts, crash scrubbing
    ├── <App>FoundationStorage/     # GRDB provider, Keychain
    ├── <App>FoundationNetwork/     # URLSession / WebSocket primitives, envelope decoding
    ├── <App>FoundationAuth/        # AppAuth OIDC-PKCE
    ├── <App>UI/                    # design system
    ├── <App>DataOrders/            # OrderRepository, OrdersClient, OrderSync, mappers
    └── <App>FeatureOrders/         # screens + view models
```

Each manifest lists only what its layer may import: `Package.swift` in [references/examples.md](references/examples.md).

The walking skeleton may start in one target; split along these seams as features grow. The direction is
enforced from the first split.

### 2.2 Package naming — `<App><Layer><Feature>`
The name states layer and concern, so an import line reveals a violation at a glance.

### 2.3 File-suffix conventions — **enforce these**

| Role | Suffix | Example |
|------|--------|---------|
| SwiftUI view (dumb) | `View` | `OrderListView` |
| Screen state + intents | `ViewModel` | `OrderListViewModel` |
| Navigation route | `Route` | `OrdersRoute` |
| Feature navigation owner | `Router` | `OrdersRouter` |
| Repository protocol + impl | `Repository` | `OrderRepository`, `GRDBOrderRepository` |
| HTTP API boundary | `Client` | `OrdersClient`, `URLSessionOrdersClient` |
| Real-time boundary | `Transport` | `UpdatesTransport` |
| Background reconciliation | `Sync` | `OrderBacklogSync` |
| Persisted SDK state | `Store` | `SessionStore` |
| Boundary translation | `Mapper` | `OrderMapper` |
| View-ready value | `DisplayModel` | `OrderDisplayModel` |
| Domain / wire model | none / `Envelope` | `Order`, `OrderEnvelope` |
| Test fake | `Fake` prefix | `FakeOrderRepository` |
| Swift Testing suite | `Tests` | `OrderListViewModelTests` |

If an app type would shadow an SDK type, rename it or fully qualify at use sites.

### 2.4 What lives in each layer
- **App** — `@main`, composition root (§4.3), lifecycle wiring (§11), top-level router, deep-link entry.
- **Feature** — views, view models, routes/routers, display mapping.
- **Data** — repository protocols + implementations, clients, sync, mappers.
- **Foundation** — network, storage, auth, diagnostics, utilities.
- **`<App>UI`** — tokens + components.

> **In this project:** the scaffold ships every Foundation package, `<App>UI`, `<App>DataHome` and
> `<App>FeatureHome`; SwiftLint's custom rules check the §2.3 suffixes against file names.

## 4. Dependency injection & composition

### 4.1 Constructor injection only

```swift
init(repository: OrderRepository, mapper: OrderDisplayMapper) { … }   // good
// let repository = OrderRepository.shared                            // refuse
```

No singletons, globals, service locators, or DI frameworks.

### 4.2 Protocol per boundary
Each Data/Foundation capability is a protocol (`OrderRepository`, `OrdersClient`, `AuthService`,
`KeyStorage`, `FeatureFlags`). Inner layers depend only on protocols.

### 4.3 The composition root

The `@main` entry and `AppEnvironment.live()`: [references/examples.md](references/examples.md) (§4.3).

No `try!` in the composition root — a failed store open becomes a visible, recoverable state. Tests and
previews build `AppEnvironment` from fakes.

### 4.4 View-model factory

`ViewModelFactory` is `@MainActor`, holds the `AppEnvironment`, and has one method per screen returning its view
model built from the environment's protocols — code: [references/examples.md](references/examples.md) (§4.4).

### 4.5 SwiftUI wiring
Pass view models via `init`; own them with `@State` at the screen root. `@Environment` only for ambient values
(theme, locale) — never to smuggle services.

### 4.6 Refuse
`.shared`, globals, service locators, DI frameworks, `@Environment` as DI, types constructing their own
collaborators. Wanting to mock a concrete type means a seam is missing.

> **In this project:** `<App>/AppEnvironment.swift` holds `AppEnvironment` and `AppStartup.live()`, which
> returns `.ready(AppEnvironment)` or `.failed(StartupError)` — the startup-error screen, never a crash;
> `<App>/ViewModelFactory.swift` builds each screen's view model (`home()`).
