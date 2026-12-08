---
paths: ["{{component}}/**"]
---

<!-- keel:begin ios-rules -->
# iOS app rules digest

- Layers are compiled: App → Feature → Data → Foundation, with `<App>UI` at Foundation level; no feature imports
  another feature or a Foundation package other than `<App>UI`. `scripts/check-layers` fails a wrong-way dependency.
- Packages are named `<App><Layer><Feature>`; a type's suffix (`View`, `ViewModel`, `Route`, `Router`, `Repository`,
  `Client`, `Transport`, `Sync`, `Store`, `Mapper`, `DisplayModel`) names its file; fakes are `Fake…`.
- Swift 6, complete concurrency checking: actors own stateful infrastructure; UI types are `@MainActor`, written
  explicitly; one serial path per stateful SDK; no `@unchecked Sendable` without a comment naming the invariant.
- Constructor injection from one composition root; no singletons, `.shared`, `@Environment` DI or `try!` at startup.
- Dumb views; `@MainActor @Observable` view models (never `ObservableObject`); display mappers; `NavigationStack` with
  enum routes; previews from fakes.
- One `Client` per API with timeouts; the `{data, errors, traceId}` envelope decoded once in Foundation; tolerant
  decoding; retries only for idempotent calls; idempotency keys on writes; `X-App-Version` on every request.
- Labels, Dynamic Type and contrast from the first screen; String Catalogs; `performAccessibilityAudit` in UI tests.
- `os.Logger` with privacy: ids only, the server `traceId` on failures; never `print()`.
- Swift Testing on fakes, no backend; in-memory GRDB; contract fixtures; XCUITest for flows; coverage ≥ 90%; tests
  proving a scenario carry `spec:<capability>/<scenario-slug>`.
- Run `./scripts/coverage.sh` in `{{component}}/` before reporting done.

Load before editing (Skill tool, `keel-ios:<skill>`):

- Layers, packages, naming, injection, the composition root, checklists: `keel-ios:architecture`
- Actors, `@MainActor`, structured concurrency, stateful SDKs: `keel-ios:concurrency`
- Views, view models, display models, navigation, previews, the design system: `keel-ios:screens-and-design-system`
- Accessibility and localization: `keel-ios:accessibility-and-localization`
- Repositories, GRDB, migrations, retention, the outbox and sync: `keel-ios:data-and-sync`
- Clients, the envelope, retries, contract fixtures, typed errors: `keel-ios:api-and-errors`
- Sign-in, tokens, Keychain, encryption at rest, hardening: `keel-ios:auth-and-security`
- Third-party SDKs, lifecycle, background work, push, deep links: `keel-ios:sdks-and-lifecycle`
- Logging, signposts, crash diagnostics, performance: `keel-ios:observability`
- Swift Testing, fakes, fixtures, snapshots, coverage, scenario tags: `keel-ios:testing`
- XcodeGen, SwiftLint, configuration, CI, toolchain, release: `keel-ios:tooling-and-release`

Full rules: the keel-ios skills (listed in {{component}}/CLAUDE.md).
<!-- keel:end ios-rules -->
