# Slice 2: keel-ios — Design

- **Date:** 2026-12-08
- **Status:** Built (2026-12-08); the "Built:" notes under "What the build changed" record where the build differs from the
  approved text
- **Builds on:** `main` at 4b4c17a (release 0.1.2, Slice 3 complete), `docs/design/2026-11-02-keel-framework-design.md`
  (Slice 2 row; "Guides → skills"), `docs/design/2026-12-07-slice-3-keycloak-design.md` (the realm, `wires.keycloak`)
- **Source material:** `~/Workspace/Templates/app/CLAUDE.md` and `~/Workspace/Templates/app/docs/ARCHITECTURE_GUIDE.md`
  (the iOS guide, §0–§24, 1,130 lines), the user's own. A local app of the user's is the reference app the post-Slice 3
  proof migrates (XcodeGen, AppAuth, CocoaPods for libsignal, iOS 17, one target today).

## Why

Keel guides every edit to a Spring Boot server with that stack's rules, agents and gates, but a project's iOS app gets
none of it: no scaffold, no rules loading on Swift edits, no implementer or reviewer that knows the app's architecture.
The user has an opinionated iOS guide, proven on earlier apps, that today lives in a Templates repo that drifts from
the projects copied from it. `keel-ios` carries that guide into Keel the way `keel-spring-boot` carries the server
guide: the specific architecture and project structure, the principles applied in it, and the practices below, loaded
when Claude edits the app, applied by the scaffold, enforced by the gate and checked by a reviewer.

It also closes Slice 3's open end: "Sign in with `<iam>`" for an app, which `keel-keycloak` left to `keel-ios`.

## Goals

1. **`keel-ios`** adds an `app` component: an XcodeGen + local SwiftPM iOS app whose structure is the guide's §2.1 tree
   and §22 walking skeleton, with **the full package graph from the first commit** (user's decision).
2. **The whole guide, not a summary.** Every section of the guide, with its code examples, tables, layout and
   checklists, lives in a `keel-ios` skill or reference file, adapted only where Keel's workflow replaces Templates'
   (spec paths, `keel-specs`, the definition of done). The plugin README maps every § to where it lives.
3. **Layering is enforced by the gate** (approach C): a layering check fails the build when a package depends the
   wrong way, whoever wrote the package.
4. **The gate passes on a fresh scaffold**: `scripts/coverage.sh` (lint → layering → build → test → coverage ≥ 90%)
   is green on the iOS simulator with no backend.
5. **The app wires to the project**: to a `server` (base URL, envelope, contract fixtures) and to `iam` (a public PKCE
   client in the realm and AppAuth sign-in), each only when the user picks it.
6. **The 22 practices** below are taught, applied by the scaffold and the wiring, and checked by a reviewer.
7. **The acceptance run** from the framework design passes: the sample project adds `app/`, then one slice and one
   quick change go through the workflow with the app's guidance loaded and its gate green.
8. **Nothing changes for projects without an app** beyond what `keel upgrade` refreshes.

## Non-goals

- A release pipeline: signing, provisioning, fastlane, TestFlight upload, App Store submission. §20 is taught as a
  skill; nothing is built.
- Telemetry from the app to `obs` (MetricKit or an OpenTelemetry Swift SDK). Goes in "Later".
- Other Apple platforms (macOS, watchOS, visionOS), widgets and app extensions beyond what a feature's spec asks for.
- A package generator (approach B). Possible later, on top of the layering check.
- Real-time transport, push, background tasks, SQLCipher and feature flags in the scaffold. The guide's sections for
  them are taught in full; the skeleton includes only what §22 lists as always-on (the outbox only as a skeleton
  type, since the first screen writes nothing).
- Migrating the reference app. That is the reference-app proof after this slice; this slice only keeps the door open (CocoaPods).

## Anti-goals

| Failure | Guardrail |
|---------|-----------|
| The guide is "summarised" and its specifics lost | Every § is carried into a skill or reference; a test checks each guide § number appears in the README's map and in the skill it names |
| Layering erodes one package at a time | `scripts/check-layers` in the gate and CI fails a wrong-way dependency, a feature-to-feature dependency, a Feature importing a Foundation package other than `<App>UI`, and a misnamed package |
| Tests need a server, Docker or network | The app's whole suite runs on fakes on the simulator (§0.5); Keel's own e2e scaffolds and runs it with no backend |
| A fresh scaffold fails its own gate | Keel's e2e generates, builds and runs `coverage.sh` on a fresh scaffold |
| The app holds a password or a client secret | Sign-in is AppAuth with PKCE on Keycloak's hosted page; the realm client is public; the realm check already fails a public client without S256 |
| Keel overwrites what the project wrote | The app's sources, packages and `project.yml` are project-owned after scaffolding; only Keel-marked blocks and Keel's helper scripts (`scripts/check-layers`) are refreshed |
| Wiring the user didn't ask for | As Slice 3: only after the user picks it; "just the component" touches nothing else |
| The reference app can't move onto Keel later | CocoaPods is supported when an SDK isn't SwiftPM-consumable: `coverage.sh` and the README handle a `Podfile` when one exists |

## Decisions — yours

| Decision | Choice |
|----------|--------|
| Content | The 22 practices below **and** the guide's specific architecture, project structure and principles, in full |
| Project structure | The scaffold creates the full §2.1 package graph from day one, not one target split later |
| Approach | **C**: template files plus a layering check in the gate (below) |
| Build | Subagent-driven, as Slice 3 (to confirm at the plan) |

## Decisions — my calls (check these)

| Decision | Choice | Why |
|----------|--------|-----|
| Plugin, folder and kind | Plugin `keel-ios`, default folder `app`, kind `ios` | The folder the framework design and the guide name |
| Minimum iOS | 17 (`IPHONEOS_DEPLOYMENT_TARGET` and every `Package.swift` `.iOS(.v17)`) | The guide's floor; Observation needs 17; the reference app runs on 17 |
| Swift | Swift 6 language mode, complete concurrency checking, `@MainActor` written explicitly on UI types (no default-isolation setting) | The guide's code reads that way; explicit isolation is easier to review |
| Project generation | XcodeGen `project.yml`; the generated `.xcodeproj` is git-ignored | The guide's §19.1 and the reference app |
| Names | `<App>` is the project's `AppName` (PascalCase); the skeleton's feature is `Home`: `<App>DataHome`, `<App>FeatureHome` | A feature-neutral first screen |
| Bundle id | `/keel-ios:scaffold` asks for it, offering `<base_pkg>.<app-folder>` (for example `com.example.orders.app`), validates it as a reverse-DNS identifier, and records it in `project.json` as `stacks.<app>.bundle_id`. Everything that needs it reads it from there: `project.yml`, the Logger subsystem, the realm client's redirect `<bundle_id>:/oauth2redirect` and the reviewer's redirect check | Wire skills read recorded facts, never guess; the id is hard to change after release, so the user confirms it |
| Skeleton packages | `<App>FoundationUtilities`, `<App>FoundationDiagnostics`, `<App>FoundationStorage`, `<App>FoundationNetwork`, `<App>FoundationAuth`, `<App>UI`, `<App>DataHome`, `<App>FeatureHome`, each with a test target | §2.1 and §22 step 4 |
| First screen | `Home`: renders the last known server status from the local store first, then calls `GET /v1/ping` through `HomeClient` and the envelope decoder; shows an offline banner and a recoverable error state; previews for loading, populated, offline, error, large text and dark | §22 step 9 end to end, against the endpoint every Keel server already has |
| Local store | GRDB, opened in `<App>FoundationStorage`, first migration `v1.status`, an in-memory test helper | §6, §22 step 6; SQLCipher taught (§16.2), not scaffolded |
| Sign-in in the skeleton | `<App>FoundationAuth` holds the `AuthService` protocol, the `TokenCache` actor and a fake; AppAuth itself arrives with `wire-keycloak` | An app without `iam` builds without AppAuth; the seam is there from day one |
| Configuration | `Config/Debug-Local.xcconfig`, `Staging.xcconfig`, `Release.xcconfig` read into a typed `AppConfig`; Debug-Local's `API_BASE_URL` and `OIDC_ISSUER` are filled by the wiring from the project's recorded ports (`http://localhost:<port>`); no secrets | §17.1; the simulator reaches `localhost` on the Mac directly |
| Local HTTP | Debug-Local only: an `NSAppTransportSecurity` exception for `localhost`; Staging and Release have none | ATS blocks plain HTTP; local servers and Keycloak are HTTP |
| Lint | `.swiftlint.yml`, `--strict`, as an XcodeGen pre-build script and in `coverage.sh`; custom rules from §19.2: the suffix conventions, and bans on `print(`, `.shared`, `ObservableObject`, force unwraps and `String(decoding:as:)` | §19.2 |
| Layering check | `scripts/check-layers` (Python 3 standard library, Keel-owned, one Keel block, refreshed by `keel upgrade`) reads every `Packages/*/Package.swift` and the app target's dependencies in `project.yml`. Fails: a package named outside `<App>(Foundation<Name>|UI|Data<Name>|Feature<Name>)`; Foundation or `<App>UI` depending on Data, Feature or App; `<App>UI` depending on any Foundation package other than `Utilities`; Data depending on Feature; a Feature depending on another Feature or on a Foundation package other than `<App>UI` (so `URLSession`, GRDB and AppAuth are unreachable from features); a package not referenced by `project.yml` | Approach C; §1.1, §1.4, §2.1, §2.2, §13.1. The macOS runner has `python3`; `Package.swift` is parsed for `.package(path:)` entries, which is the only form local packages use |
| Coverage gate | `scripts/coverage.sh`: lint → `check-layers` → `xcodegen generate` (+ `pod install` when a `Podfile` exists) → pre-boot the test simulator → `xcodebuild test -test-timeouts-enabled YES` with coverage → `xccov` ≥ 90% over the app's own sources, excluding `*View.swift`, the `@main` entry, generated code and the thin platform adapters named in §18.5 (`URLSession*Client`, `AppAuth*`, `Keychain*`) | §18.5, §19.3 |
| Test simulator | One pinned device and runtime, in one file, `app/.test-simulator` (for example `iPhone 17` and `iOS 26.5`; the spike picks the pair the `macos-26` runner also has). `coverage.sh` creates a dedicated simulator `<App>-Tests` from it if missing and fails with an install hint when the runtime is absent; CI and the README read the same file | §19.5; one device and runtime everywhere, so snapshots compare like with like |
| Snapshots | Point-Free `swift-snapshot-testing`, pinned; reference images committed beside the tests, recorded on the pinned simulator; compared with `perceptualPrecision: 0.98`, so anti-aliasing differences between machines pass and real changes don't; every `<App>UI` component in light, dark and an accessibility size | §13.3; the guide leaves the library open |
| Dependencies | GRDB, AppAuth and swift-snapshot-testing as exact-version SwiftPM pins in the package that owns them, versions recorded in the README; the spike picks the latest stable versions | §16.6, §19.5 |
| CocoaPods | Not in the scaffold. When a `Podfile` exists, `coverage.sh` runs `pod install` and builds the `.xcworkspace`; `sdks-and-lifecycle` teaches when it's allowed (§10.1) | The reference app needs it for libsignal |
| `dev.sh` | The app isn't started by `dev.sh`; `dev-entry.sh` prints how to run it (generate, open, simulator) when `dev.sh up` finishes | Simulators aren't containers |
| CI | `ci-job.yml`: `runs-on: macos-26` (the pinned image that has Xcode 26), `brew install xcodegen swiftlint` at pinned versions, `./scripts/coverage.sh` | §19.4; the spike checks the runner image name and price note goes in the README |
| App role in core | `stack.json` carries `"role": "app"`. keel-core treats a component with that role as neither a server nor infrastructure: the one-to-one `wiring` rules (a database to one server) never see it, and it joins shared components through the same client path a server uses (`client_skill` reads its `wires`) | Core today classes anything with `wires` as a server; without a role the app would be offered databases and refused by `record_wiring` |
| Wiring to a server | `stack.json` gains a third relation, `"calls": {"spring-boot": "keel-ios:wire-server"}`, recorded under a **new top-level key** in `project.json`: `"calls": {"app": "server"}`. An app calls at most one server; a server may serve any number of apps and stays free for its own one-to-one wiring. `keel wiring record <app> --to <server>` writes it; `keel state` shows `calls server/`; a project without the key reads as "no calls". `wire-server` sets Debug-Local's `API_BASE_URL` to the server's HTTP port | Separate from `wiring`, which is strictly a database-to-server map; one backend per app keeps one `AppConfig.apiBaseURL` |
| Contract fixtures | The app's tests read fixtures where they live, `docs/contracts/fixtures/`, through a path resolved from the test file (`#filePath`), never a copy, so there is nothing to keep in sync; each Data package's decode tests read the fixtures whose name starts with its feature (`home-…` for `<App>DataHome`). The scaffold adds, only when missing, `docs/contracts/ping.md` (the `GET /v1/ping` every Keel server has) and `docs/contracts/fixtures/home-ping-response-ok.json`, so the skeleton's decode test has a real fixture. Fallback if the simulator can't read the repository path: `coverage.sh` copies the fixtures into the test bundle before the build and the gate fails when a copy differs from its source | §7.6, §18.4: fixtures are the project's single source; reading in place removes drift |
| Wiring to `iam` | `stack.json` `wires` gains `"keycloak": "keel-ios:wire-keycloak"`, so `iam` sees the app as a client through the existing shared-client path (`shared.iam: [..., "app"]`). `iam` is offered to an app **only once the app calls a server that is already a client of `iam`** (the client needs that server's audience scope); otherwise `keel wiring candidates` explains why it isn't offered, and `add-component` asks the server question before the shared ones. `wire-keycloak` adds to the realm a public client `<app-folder>-ios` (standard flow, PKCE S256, redirect `<bundle-id>:/oauth2redirect`, no web origins, `fullScopeAllowed: false`) with the default scope of the server it calls (`<server>-api`), so its tokens are accepted there; adds AppAuth to `<App>FoundationAuth` with `AppAuthService`, Keychain token storage and single-flight refresh; and adds a sign-in screen and the logged-out state | §9; Keycloak design goal 3 ("iOS joins later, as a sign-in client"); the realm check already enforces PKCE and exact redirects |
| Core changes | keel-core: the `calls` relation in candidates, `record`, `keel state` and `add-component`'s questions ("Wire to `<server>`" for an app, then the shared questions as today); the add-component stack table gains iOS; `definition-of-done` routes app changes to `keel-ios:reviewer`; the contract template's `auth:` line mentions the app client. keel-keycloak: the realm skill's client table gains the iOS client row; its reviewer checks a custom-scheme redirect equals the app's bundle id | The relation is new; everything else reuses Slice 3's paths |
| Skills | Below (section 2). Each `SKILL.md` ≤ 150 lines, `paths: ["<app-folder>/**"]`; longer material in the skill's `references/` | Framework design: "Guides → skills" |
| Rules digest | `assets/component/rules/ios.md`, path-scoped, as `keel-spring-boot`'s digest hook does, so non-negotiables load on every edit and in subagents | Framework goal 3 |
| Agents | `keel-ios:implementer` (TDD against fakes, the §23 checklist, the gate) and `keel-ios:reviewer` (the practices table and §21) | As `keel-spring-boot` |
| When the spike disproves an assumption | The build carries on with the named fallback, writes a "Built:" note here, and stops for the user only if a practice can't be met. Fallbacks: `xccov` can't see package coverage → coverage from `xcrun xccov view --report --json` per target, merged by `coverage.sh`; snapshot library fails under Swift 6.3 → snapshot tests use `ImageRenderer` comparisons in a small helper in `<App>UI` tests; AppAuth's redirect doesn't return on the simulator → `ASWebAuthenticationSession` behind the same `AuthService`, with a "Built:" note; `macos-26` runner missing → the newest macOS runner with Xcode 26 | The build is subagent-driven, so each fallback is decided up front |

## Approaches considered (how layering is enforced after scaffolding)

| | Approach | Trade-off |
|-|----------|-----------|
| A | Template files only; the skill teaches adding packages | Least to build. Declared SwiftPM dependencies stop undeclared imports but not a wrong declaration (`FeatureOrders` → `FeatureProfile`) |
| B | Templates plus a `keel ios add-package` generator | Consistent packages, but another tool to maintain, and a hand-written package is unchecked |
| **C (chosen)** | Templates plus `scripts/check-layers` in the gate and CI | Enforces the guide's "compiled layering" whoever writes the package, like the server's `ArchitectureBoundaryTest`. B can be added later on top |

## Design

### 1. keel-ios

```
plugins/keel-ios/
├── .claude-plugin/plugin.json      README.md (§ → skill map, pinned versions)
├── assets/component/
│   ├── stack.json                  {"component": "app", "kind": "ios", "role": "app", "source_dir": "app", "ports": {},
│   │                                "wires": {"keycloak": "keel-ios:wire-keycloak"},
│   │                                "calls": {"spring-boot": "keel-ios:wire-server"},
│   │                                "block_files": ["scripts/check-layers"]}
│   ├── CLAUDE.md                   the app's CLAUDE.md: Templates app/CLAUDE.md adapted (commands, non-negotiables,
│   │                               naming, environment notes, "where to find it" → skills)
│   ├── rules/ios.md                path-scoped digest
│   ├── ci-job.yml  dev-entry.sh  product-row.md
│   └── skeleton/                   the §2.1 tree below, with {{AppName}}, {{app_name}}, {{bundle_id}} placeholders
├── skills/                         section 2
├── agents/implementer.md  agents/reviewer.md
├── hooks/                          the digest hook, as keel-spring-boot
└── evals/
```

The rendered `app/`:

```
app/
├── project.yml  .swiftlint.yml  .gitignore  .test-simulator  README.md  CLAUDE.md
├── scripts/coverage.sh  scripts/check-layers
├── Config/Debug-Local.xcconfig  Config/Staging.xcconfig  Config/Release.xcconfig
├── <App>/              <App>App.swift (@main), AppEnvironment.swift, ViewModelFactory.swift, RootView.swift,
│                       LifecycleCoordinator.swift, DeepLinkHandler.swift (stub), AppConfig.swift,
│                       Info.plist, PrivacyInfo.xcprivacy, Localizable.xcstrings, Assets.xcassets
├── <App>Tests/         AppEnvironment and DeepLinkHandler tests
├── <App>UITests/       launch → Home renders; performAccessibilityAudit on Home
└── Packages/
    ├── <App>FoundationUtilities/     Clock, ids
    ├── <App>FoundationDiagnostics/   Logger factory (subsystem from the bundle id), signposter
    ├── <App>FoundationStorage/       AppDatabase (GRDB), KeyStorage protocol + Keychain implementation, in-memory helper
    ├── <App>FoundationNetwork/       HTTPTransport, WrappedResponse/APIError, tolerant decoding, retry policy, X-App-Version
    ├── <App>FoundationAuth/          AuthService protocol, TokenCache actor, FakeAuthService
    ├── <App>UI/                      tokens (colour, type, spacing), OfflineBanner, EmptyState, ErrorState, snapshot tests
    ├── <App>DataHome/                StatusRepository + GRDB implementation, HomeClient + URLSession implementation,
    │                                 StatusMapper, migration v1.status, fakes, tests
    └── <App>FeatureHome/             HomeView, HomeViewModel, HomeRoute/HomeRouter, StatusDisplayMapper, previews, tests
```

Each package's `Package.swift` follows §2.1: `defaultLocalization: "en"`, `.iOS(.v17)`, Swift 6 mode, one library,
one test target, and only the dependencies its layer allows.

### 2. Skills (the whole guide)

| Skill | Guide sections | References |
|-------|----------------|------------|
| `architecture` | §1, §2, §4 | `operating-principles.md` (§0, with §0.6 invariants, domain mapping and sensitive-data boundary), `anti-patterns.md` (§21), `checklists.md` (§22, §23, §24), `examples.md` (the §2.1 `Package.swift` and §4.3 composition root in full) |
| `concurrency` | §3 | |
| `screens-and-design-system` | §5, §13 | `examples.md` (the §5 view, view model, router and preview code) |
| `accessibility-and-localization` | §12 | |
| `data-and-sync` | §6, §8 | |
| `api-and-errors` | §7, §14 | |
| `auth-and-security` | §9, §16 | |
| `sdks-and-lifecycle` | §10, §11 | |
| `observability` | §15 | |
| `testing` | §18 | |
| `tooling-and-release` | §17, §19, §20 | |
| `scaffold` | — (user-run) | |
| `refresh` | — (Keel blocks) | |
| `wire-server`, `wire-keycloak` | §7.6, §9 | |

Adaptations from the Templates text, all mechanical: `specs.py` → `keel-specs`; root `CLAUDE.md` § references → the
Keel project `CLAUDE.md` sections; `docs/specs/changes/…` paths → Keel's; "Superpowers, every time" → Keel's lanes.
Nothing else in the guide's rules, examples or numbers changes. Where Keel already carries a project-wide principle
(reliability, security, observability, contracts, AI failure modes), the skill points to the project `CLAUDE.md`
rather than copying it.

### 3. Practices

| # | Practice | Taught in | Applied / enforced by |
|---|----------|-----------|-----------------------|
| 1 | Layers compiled: `App → Feature → Data → Foundation`, `<App>UI` at Foundation level; no feature imports a feature | `architecture` | skeleton, `check-layers` |
| 2 | Names `<App><Layer><Feature>` and the §2.3 suffixes | `architecture` | `check-layers`, SwiftLint rules |
| 3 | Swift 6, complete concurrency; actors own stateful infrastructure; UI `@MainActor`; one serial path per stateful SDK; no unexplained `@unchecked Sendable` | `concurrency` | build settings, reviewer |
| 4 | Constructor injection; one composition root; no singletons or `@Environment` DI; no `try!` at startup | `architecture` | skeleton, SwiftLint `.shared` ban |
| 5 | Dumb views; `@MainActor @Observable` view models; display mappers; `NavigationStack` + enum routes; previews from fakes | `screens-and-design-system` | skeleton, `ObservableObject` ban |
| 6 | The local store is the source of truth; append-only migrations; a retention rule per table; logout wipes user data, tested | `data-and-sync` | skeleton, reviewer |
| 7 | One `Client` per API with timeouts; the `{data, errors, traceId}` envelope; tolerant decoding; retries only idempotent calls; idempotency keys; `X-App-Version` | `api-and-errors` | skeleton |
| 8 | Writes persisted with a client id before sending; nothing stuck "Sending…"; the cursor advances only after saving | `data-and-sync` | reviewer |
| 9 | Authorization Code + PKCE via AppAuth on the hosted page; Keychain tokens; single-flight refresh; one refresh on 401; no ROPC; identity is `sub` | `auth-and-security` | `wire-keycloak`, realm check |
| 10 | SDKs spiked, confined to one Foundation package and wrapped; CocoaPods only when SwiftPM can't | `sdks-and-lifecycle` | `check-layers`, reviewer |
| 11 | One lifecycle coordinator; idempotent background work; push payloads carry ids only; deep links through routers | `sdks-and-lifecycle` | skeleton |
| 12 | Labels, Dynamic Type and contrast from the first screen; String Catalogs; accessibility audit in UI tests | `accessibility-and-localization` | skeleton, UI test |
| 13 | `<App>UI` tokens and components with light, dark and large-text snapshots | `screens-and-design-system` | skeleton |
| 14 | Typed errors per boundary; actionable states; no swallowing `try?` | `api-and-errors` | reviewer |
| 15 | `os.Logger` with privacy, ids only, `traceId` on failures; no `print()` | `observability` | SwiftLint `print(` ban |
| 16 | Keychain `ThisDeviceOnly`; SQLCipher when sensitive; privacy manifest; `.xcconfig` per environment, no secrets | `auth-and-security`, `tooling-and-release` | skeleton |
| 17 | Minimum supported version and `426` → blocking upgrade screen | `api-and-errors`, `tooling-and-release` | reviewer |
| 18 | Swift Testing on fakes, no backend; in-memory GRDB; contract fixtures; XCUITest flows; ≥ 90% coverage; scenario tags for `keel-specs coverage` | `testing` | `coverage.sh` |
| 19 | XcodeGen, project git-ignored; SwiftLint strict; pinned tools and SDKs; a dedicated test simulator | `tooling-and-release` | skeleton, `coverage.sh` |
| 20 | CI runs the same gate on macOS; Debug-Local points at the project's recorded ports | `tooling-and-release` | `ci-job.yml`, wiring |
| 21 | Release taught, not built: versioning, TestFlight, privacy labels, account deletion, export compliance | `tooling-and-release` | reviewer |
| 22 | An implementer and a reviewer cover all of the above | agents | — |

### 4. Existing projects

Projects without an app: `keel upgrade` refreshes keel-core's changed blocks only. Projects adding an app later get
the questions above. The `calls` key is new in `project.json`; a project without it reads as "no calls", and nothing
in `wiring` or `shared` changes shape.

## Testing

- **Unit (Python, Keel's suite):** `stack.json` shape; rendering every placeholder; the bundle id recorded and
  validated; every guide § present in the README
  map and in the named skill; `check-layers` against fixtures (a valid graph passes; each forbidden edge, a misnamed
  package and an unreferenced package fail with a message naming the edge); the `calls` relation in candidates,
  `record`, `keel state` (several apps to one server; the server still wires to a database; an app is never offered a
  database; `iam` offered to an app only after its server joined `iam`); every Slice 3 wiring test still passes; `wire-keycloak`'s realm additions pass `realm-check.py`.
- **e2e (Xcode, skipped without Xcode or a simulator runtime, as the Docker tests are without Docker):** scaffold a
  project with `app`, run `scripts/coverage.sh` → green with coverage ≥ 90%; add a forbidden dependency
  (`FeatureHome` → `FoundationNetwork`) → the gate fails at `check-layers`; with `server` wired, Debug-Local carries the
  server's port and the fixture decode tests pass.
- **Sign-in proof (spike, then a manual acceptance step):** with `../dev.sh up` and `iam` wired, the app signs in as
  `dev-user` on the simulator through Keycloak's hosted page and calls a protected server endpoint with 200. Automating
  the hosted-page login in XCUITest is attempted in the spike; if it is reliable it becomes an e2e, otherwise it stays a
  recorded manual step.
- **Evals:** `trigger-screen` (a feature task under `app/` loads `screens-and-design-system` before writing a view),
  `layering` (a task tempting a feature to call `URLSession` goes through a repository and client), `offline-write`
  (a write task persists with a client id before sending), and a keel-core case for the app's wiring questions.
- **Acceptance run:** on `keel-sample`, add `app/` wired to `server` and `iam`, run one slice (a screen backed by a
  server endpoint) and one quick change through Keel, with evidence recorded as for Slice 1.

## What the build changed

- Built: the app's UI-test target is `<App>AppUITests`, because the `<App>UI` package's test target is `<App>UITests`
  (`project.yml`). Paths this design writes as `<App>UITests/` for the app read `<App>AppUITests/`.
- Built: the app's CI job installs XcodeGen and SwiftLint from pinned GitHub release zips and checks their SHA-256
  (Homebrew can't pin a version). Those CI lines are proven only by the first CI run of a real project.
- Built: xccov reports per file, listing a package's sources under its test target and again under the app. `coverage.sh`
  merges per file, keeping the better figure, over `<App>/` and `Packages/*/Sources/`, minus the exclusions.
- Built: `coverage.sh` skips `<App>AppUITests/SignInTests` unless `KEEL_IOS_SIGNIN_TESTS=1`, so the gate needs no
  backend. The sign-in proof is automated (6 of 6 runs) and uses an ephemeral AppAuth session, so no single-sign-on
  cookie carries between runs. Its last leg, the protected endpoint answering 200 for a signed-in user, is in the
  acceptance run (Task 13), because the scaffolded server has no protected endpoint.
- Built: the skeleton's accent colour is the darker value from the spike, so `performAccessibilityAudit` passes.
- Built: keel-core's `dev.sh` prints each component's `dev-hint.txt` after `up` (the app's run instructions), so the
  output is in one place for every component. It reaches existing projects through `keel upgrade`.
- Built: `<App>FoundationStorage` re-exports GRDB (`@_exported import GRDB`), so a Data package gets it without a second
  pin; Features don't depend on Storage, so GRDB stays out of their reach.
- Built: `APIError` has `.cancelled` and `.rateLimited(retryAfter:traceId:)` (a 429 honours `Retry-After`, up to
  30 s, otherwise the error is thrown); cancellation surfaces as cancellation rather than a server or timeout error.
  The Home package has `StatusStoreError` (`readFailed`, `writeFailed`, `wipeFailed`) so no storage-library error
  crosses its boundary, and `AuthError` has `.cancelled`.
- Built: the sign-in screen (`SignInView`, `SignInViewModel`) lives in the app target, beside the composition root:
  a Feature may not import `<App>FoundationAuth`.
- Built: a Feature may import its Data package's model types and `<App>UI` only; Data packages re-export nothing from
  Foundation packages.
- Built: `add-component` asks an app's questions one at a time: the server first, then, once the server is recorded,
  sign-in (`iam` is offered only after `calls` is recorded).
- Built: `keel add-component --value NAME=VALUE`, `calls` in `project.json` and a stack's `project_files` are new in
  keel-core. `component_values` now reads a component's own recorded string facts, so `keel upgrade` renders
  `{{bundle_id}}` again.
- Built: Staging and Release stop at launch with a configuration error until their hosts are set.
- Built: the evals (`docs/history/2026-12-08-slice-2-ios-eval-baseline.md`): the 3-attempt runs of `layering` and
  `offline-write` are owed to the release eval run.
- Built (after the acceptance run, A1 and A2): `wire-keycloak` keeps calls that need no sign-in, Home's ping among them,
  on the plain transport, and sign-in checks the identity server's discovery document (5 s) before opening the hosted
  page, so a Keycloak outage neither hides the server status nor reads as a cancelled sign-in.

## Spike first

Before Task 1, on this Mac (Xcode 26.6, Swift 6.3.3, iOS 26.5 simulator, XcodeGen 2.45.4, SwiftLint 0.63.3):

0. The pinned simulator pair: the `macos-26` runner's Xcode has the same device and runtime as this Mac, or the pair
   both have; a test in the simulator can read a file under the repository through `#filePath`.
1. XcodeGen with eight local packages and the app target: generate, build, test; `xccov` reports coverage for package
   targets, and the exclusions work.
2. Latest stable GRDB, AppAuth-iOS and swift-snapshot-testing build under Swift 6 mode with complete checking.
3. AppAuth on the simulator: sign in against a local Keycloak 26.8.2 realm with a public PKCE client and a custom-scheme
   redirect; the redirect returns to the app; the token's `aud` contains `<server>-api`.
4. `performAccessibilityAudit()` runs in XCUITest on iOS 26.5.
5. GitHub's macOS runner label with Xcode 26, and `brew` installs of the pinned XcodeGen and SwiftLint there (checked
   from docs; the first CI run confirms).
6. Time for a clean `coverage.sh` on the skeleton, to size the e2e timeout.

## Review focus for the plan

1. A scaffold that builds but whose gate is red (coverage below 90% on a fresh skeleton, a lint rule tripping on
   generated code).
2. `check-layers` missing a real edge (a package depending on a product of a package it doesn't list by path, or a
   transitive edge) or passing a misnamed package.
3. The skills paraphrasing the guide instead of carrying it: lost examples, tables or numbers.
4. The iOS realm client accepted by the realm check but unusable (redirect mismatch, missing audience scope).
5. The `calls` relation breaking Slice 3's wiring questions or `keel state` for projects without an app.

## Open risks

- `xcodebuild` is slow; the e2e may take minutes. It runs only where Xcode is present.
- GitHub macOS runners cost more than Linux; the README says so.
- AppAuth hosted-page login may not automate reliably in XCUITest; the fallback is a manual acceptance step.

## Builder's discretion

- Exact skill boundaries within the table above, within the 150-line budget.
- The SwiftLint custom-rule regexes, as long as each §19.2 ban and the suffix rules are covered.
- Test names and fixture layouts.
- Thresholds and timeouts in `coverage.sh`, within the gate's rules.
