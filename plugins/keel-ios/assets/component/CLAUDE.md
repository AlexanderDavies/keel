# App (iOS)

<!-- keel:begin ios -->
Swift 6 / SwiftUI iOS client (iOS 17+), built as **layered SwiftPM packages under mandatory TDD**: it renders
offline-first from a local GRDB store, talks to the server through one `Client` per API and the
`{data, errors, traceId}` envelope, and signs in with OIDC + PKCE (AppAuth) once `iam` is wired.
Root `CLAUDE.md` owns the invariants, workflow, Definition of Done and shared principles; this file adds the app.

## Rules — loaded as skills

The `keel-ios` skills load automatically when working on files in `{{component}}/`. Tasks touching `{{component}}/` are
dispatched to the `keel-ios:implementer` agent.

| Need | Skill |
|------|-------|
| Principles applied to the app, layering, package graph, naming, suffixes, injection, composition root, anti-patterns, checklists | `keel-ios:architecture` |
| Swift 6 concurrency, actors, stateful-SDK serialisation | `keel-ios:concurrency` |
| Views, view models, display models, navigation, previews, the design system (`{{AppName}}UI`) | `keel-ios:screens-and-design-system` |
| Accessibility and localization | `keel-ios:accessibility-and-localization` |
| Repositories, local store, migrations, retention, outbox, backlog sync | `keel-ios:data-and-sync` |
| API clients, the envelope, retries, real-time transport, contract fixtures, error handling | `keel-ios:api-and-errors` |
| Sign-in (OIDC + PKCE via AppAuth), Keychain, encryption at rest, pinning, hardening | `keel-ios:auth-and-security` |
| Third-party SDKs, capabilities, lifecycle, background work, push, deep links | `keel-ios:sdks-and-lifecycle` |
| Logging, signposts, crash diagnostics, correlation, performance | `keel-ios:observability` |
| Swift Testing, fakes, fixtures, snapshots, coverage, scenario tags | `keel-ios:testing` |
| XcodeGen, SwiftLint, configuration, flags, CI, toolchain gotchas, release | `keel-ios:tooling-and-release` |

## Non-negotiables

- **Layering is compiled.** `App → Feature → Data → Foundation`; no feature imports another feature or a Foundation
  primitive. `scripts/check-layers` fails a wrong-way dependency in the gate and in CI.
- **TDD against fakes.** Swift Testing at protocol seams, no backend; contract fixtures from `docs/contracts/` keep
  fakes honest; XCUITest for flows; snapshots for every design-system component.
- **Constructor injection only.** No singletons, globals, `.shared` or service locators; one composition root.
- **Swift 6 strict concurrency.** Actors own mutable infrastructure state; UI types are `@MainActor`.
- **Offline-first, never lose user work.** The local store is the source of truth; writes go through a persisted
  outbox with client ids; no silent drops, no stuck "Sending…".
- **Secrets in the Keychain, sensitive data encrypted at rest.** No secrets in `Config/*.xcconfig`.
- **Accessible and localizable from the first screen.**
- **Privacy-redacted logging.** Ids only; log the server `traceId` on errors; no `print()`.
- Tests proving a spec scenario carry it in `@Test("spec:<capability>/<scenario-slug>")`, or one `.spec(…)` trait
  per scenario (`keel-ios:testing` §18.6), so `keel-specs coverage` finds them; a comment is not a tag.

## Commands

| Task | Command |
|------|---------|
| Generate the project | `xcodegen generate` (then `pod install` if a `Podfile` exists → open `.xcworkspace`) |
| **Full gate — before "done"** | `./scripts/coverage.sh` (lint → layers → generate → build → test → coverage ≥ 90%) |
| Lint only | `swiftlint --strict` |
| Layering only | `scripts/check-layers` |
| Run against the local stack | `../dev.sh up`, then run the `{{AppName}}` scheme (Debug-Local) on a simulator |

## Environment notes

- If `xcode-select` points at CommandLineTools, prefix builds with
  `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`.
- Automated tests run on a dedicated simulator, `{{AppName}}-Tests`, created by `coverage.sh` from the device and
  runtime pinned in `.test-simulator`; keep manual acceptance on other simulators. Warn before `xcodegen generate` or
  `pod install` while Xcode is open.
- The UI-test target is `{{AppName}}AppUITests` (the `{{AppName}}UI` package owns `{{AppName}}UITests`).
- Run `coverage.sh` and other long `xcodebuild` commands as background tasks.

## Naming

```
Packages: {{AppName}}<Layer><Feature>   e.g. {{AppName}}FeatureHome, {{AppName}}DataHome, {{AppName}}FoundationNetwork, {{AppName}}UI
Suffixes: …View, …ViewModel, …Route, …Router, …Repository, …Client, …Transport, …Sync, …Store, …Mapper, …DisplayModel, Fake…
```
<!-- keel:end ios -->

## Project notes

<!-- Project-owned: anything specific to this app (screens, simulators for manual acceptance, SDK quirks). -->
