# keel-ios

Keel stack plugin for an iOS app: an XcodeGen + local SwiftPM app (iOS 17, Swift 6, complete concurrency checking)
with the full layered package graph from the first commit, a gate (`scripts/coverage.sh`: SwiftLint → layering check
→ build → test → coverage ≥ 90%) that is green on a fresh scaffold, and wiring to a project's server and identity
server. Default folder `app`, kind `ios`. It depends on `keel-core`.

## What it provides

| Kind | Name | Purpose |
|------|------|---------|
| Skills (path-scoped to the app's folder) | see the section map | The user's iOS architecture guide, carried word for word, loaded when Claude works on files in the app's folder, through `.claude/rules/<folder>/` |
| Skill (user-run) | `/keel-ios:scaffold` | Asks for the bundle id (default `<base_pkg>.<folder>`), creates the app's folder (default `app/`) via `keel add-component` and runs its gate |
| Skill (model-invoked) | `keel-ios:wire-server` | Loaded by `/keel-core:add-component` once the app calls a Spring Boot server: points Debug-Local at the server's recorded port and notes the server and its contracts in `docs/contracts/` in the app's `CLAUDE.md` (§7.6) |
| Skill (model-invoked) | `keel-ios:wire-keycloak` | Loaded by `/keel-core:add-component` once the app signs in with a keel-keycloak component: adds AppAuth sign-in (Authorization Code + PKCE, §9) and the app's public client with the redirect `<bundle_id>:/oauth2redirect` to the realm |
| Skill | `/keel-ios:refresh` | Refreshes each app's `CLAUDE.md`, `.claude/rules/<folder>/` blocks and `scripts/check-layers` after a Keel release |
| Agent | `keel-ios:implementer` | Implements plan tasks touching the app's folder, test-first on fakes, preloading architecture, screens-and-design-system and testing and loading the other skills when relevant; reports DONE / DONE_WITH_CONCERNS / BLOCKED / NEEDS_CONTEXT |
| Agent | `keel-ios:reviewer` | Reviews app diffs against the guide, the §21 anti-pattern index and the 22 practices, per task or at Definition of Done |
| Hook | rules digest | A short digest of the app rules, once per session, on the first edit in the app's folder |
| Assets | `assets/component/` | What `scaffold` writes: the app skeleton, `CLAUDE.md`, rules, CI job, `dev.sh` entry, the ping contract |

Projects enable it through `/keel-core:add-component`. To install it by hand:

```
/plugin install keel-ios --marketplace AlexanderDavies/keel
```

## Pinned versions

| What | Pin |
|------|-----|
| Xcode | 26.6 |
| Test simulator | `iPhone 17`, `iOS 26.5` (the app's `.test-simulator`) |
| XcodeGen | 2.45.4 (release zip, SHA-256 checked in CI) |
| SwiftLint | 0.63.3 (`portable_swiftlint.zip`, SHA-256 checked in CI) |
| GRDB | `https://github.com/groue/GRDB.swift`, `exact: "7.12.1"` |
| AppAuth-iOS | `https://github.com/openid/AppAuth-iOS`, `exact: "3.1.0"` |
| swift-snapshot-testing | `https://github.com/pointfreeco/swift-snapshot-testing`, `exact: "1.19.7"` |
| CI runner | `macos-26` (arm64, Xcode 26.6 default) |

Packages are exact-version SwiftPM pins in the package that owns them (AppAuth-iOS arrives with
`keel-ios:wire-keycloak`).

## CI

The app's CI job runs on GitHub's `macos-26` runner, which costs about ten times a Linux runner per minute on private
repositories (free on public ones). It installs the pinned XcodeGen and SwiftLint release zips, checks their SHA-256
and runs `./scripts/coverage.sh`, the same gate as on a Mac. Those install lines are proven only by the first CI run
of a real project: if that run fails before the gate, look at the install step first.

## CocoaPods

CocoaPods is supported when a `Podfile` exists in the app's folder, for SDKs not consumable via SwiftPM (some ship
only as pods or XCFrameworks). The scaffold has none. With a `Podfile`, `coverage.sh` runs `pod install` after
`xcodegen generate` and builds the `.xcworkspace`; `keel-ios:sdks-and-lifecycle` teaches when it is allowed
(guide §10.1).

## Section map

Each section of the iOS architecture guide lives in exactly one skill (the file is relative to the skill's folder):

| § | Section | File | Skill |
|---|---------|------|-------|
| §0 | Operating principles, applied to the app | references/operating-principles.md | `architecture` |
| §0.1 | Ask, never assume — app examples | references/operating-principles.md | `architecture` |
| §0.2 | Validate every assumption — app smell list | references/operating-principles.md | `architecture` |
| §0.3 | README — what it must answer | references/operating-principles.md | `architecture` |
| §0.4 | DRY · KISS · SOLID — Swift-idiomatically | references/operating-principles.md | `architecture` |
| §0.5 | Testable locally — no backend | references/operating-principles.md | `architecture` |
| §0.6 | Applying this guide to <App> | references/operating-principles.md | `architecture` |
| §1 | Architectural principles | SKILL.md | `architecture` |
| §1.1 | Layered modules — the dependency rule | SKILL.md | `architecture` |
| §1.2 | Protocol-defined seams | SKILL.md | `architecture` |
| §1.3 | TDD is the inner loop | SKILL.md | `architecture` |
| §1.4 | Make the safe thing the only easy thing | SKILL.md | `architecture` |
| §1.5 | Offline-first and loss-free | SKILL.md | `architecture` |
| §2 | Project layout & naming | SKILL.md | `architecture` |
| §2.1 | The package graph compile-enforces the layering | SKILL.md | `architecture` |
| §2.2 | Package naming — `<App><Layer><Feature>` | SKILL.md | `architecture` |
| §2.3 | File-suffix conventions — **enforce these** | SKILL.md | `architecture` |
| §2.4 | What lives in each layer | SKILL.md | `architecture` |
| §3 | Concurrency | SKILL.md | `concurrency` |
| §3.1 | Strict concurrency | SKILL.md | `concurrency` |
| §3.2 | Actors for stateful infrastructure | SKILL.md | `concurrency` |
| §3.3 | Serialise every operation on a stateful SDK | SKILL.md | `concurrency` |
| §3.4 | `@MainActor` for UI | SKILL.md | `concurrency` |
| §3.5 | Structured concurrency | SKILL.md | `concurrency` |
| §3.6 | Refuse | SKILL.md | `concurrency` |
| §4 | Dependency injection & composition | SKILL.md | `architecture` |
| §4.1 | Constructor injection only | SKILL.md | `architecture` |
| §4.2 | Protocol per boundary | SKILL.md | `architecture` |
| §4.3 | The composition root | SKILL.md | `architecture` |
| §4.4 | View-model factory | SKILL.md | `architecture` |
| §4.5 | SwiftUI wiring | SKILL.md | `architecture` |
| §4.6 | Refuse | SKILL.md | `architecture` |
| §5 | Presentation | SKILL.md | `screens-and-design-system` |
| §5.1 | Views are dumb | SKILL.md | `screens-and-design-system` |
| §5.2 | `@MainActor @Observable` view models | SKILL.md | `screens-and-design-system` |
| §5.3 | Display models | SKILL.md | `screens-and-design-system` |
| §5.4 | Navigation — `NavigationStack` + enum routes | SKILL.md | `screens-and-design-system` |
| §5.5 | Previews with fakes | SKILL.md | `screens-and-design-system` |
| §5.6 | Refuse | SKILL.md | `screens-and-design-system` |
| §6 | Data layer | SKILL.md | `data-and-sync` |
| §6.1 | Repository protocols | SKILL.md | `data-and-sync` |
| §6.2 | Local store — GRDB | SKILL.md | `data-and-sync` |
| §6.3 | Schema & migrations | SKILL.md | `data-and-sync` |
| §6.4 | Queries | SKILL.md | `data-and-sync` |
| §6.5 | Offline-first | SKILL.md | `data-and-sync` |
| §6.6 | Local retention & deletion | SKILL.md | `data-and-sync` |
| §6.7 | Refuse | SKILL.md | `data-and-sync` |
| §7 | Networking | SKILL.md | `api-and-errors` |
| §7.1 | `*Client` — the HTTP seam | SKILL.md | `api-and-errors` |
| §7.2 | The server envelope | SKILL.md | `api-and-errors` |
| §7.3 | Tolerant decoding & versioning | SKILL.md | `api-and-errors` |
| §7.4 | Retries | SKILL.md | `api-and-errors` |
| §7.5 | Real-time transport (when needed) | SKILL.md | `api-and-errors` |
| §7.6 | Contract fixtures | SKILL.md | `api-and-errors` |
| §7.7 | Refuse | SKILL.md | `api-and-errors` |
| §8 | Offline & sync | SKILL.md | `data-and-sync` |
| §8.1 | Persisted outbox — never lose a write | SKILL.md | `data-and-sync` |
| §8.2 | Persist before publish | SKILL.md | `data-and-sync` |
| §8.3 | Backlog sync & high-water mark | SKILL.md | `data-and-sync` |
| §8.4 | One-shot operations | SKILL.md | `data-and-sync` |
| §8.5 | Refuse | SKILL.md | `data-and-sync` |
| §9 | Auth | SKILL.md | `auth-and-security` |
| §9.1 | `AuthService` | SKILL.md | `auth-and-security` |
| §9.2 | Tokens & refresh | SKILL.md | `auth-and-security` |
| §9.3 | Session lifecycle | SKILL.md | `auth-and-security` |
| §9.4 | Refuse | SKILL.md | `auth-and-security` |
| §10 | Third-party SDKs & capability boundaries | SKILL.md | `sdks-and-lifecycle` |
| §10.1 | Spike, confine, wrap | SKILL.md | `sdks-and-lifecycle` |
| §10.2 | Stateful SDKs | SKILL.md | `sdks-and-lifecycle` |
| §10.3 | Pluggable capabilities | SKILL.md | `sdks-and-lifecycle` |
| §10.4 | Refuse | SKILL.md | `sdks-and-lifecycle` |
| §11 | App lifecycle, background work, push & deep links | SKILL.md | `sdks-and-lifecycle` |
| §11.1 | Scene phase | SKILL.md | `sdks-and-lifecycle` |
| §11.2 | Background work | SKILL.md | `sdks-and-lifecycle` |
| §11.3 | Push notifications | SKILL.md | `sdks-and-lifecycle` |
| §11.4 | Deep & universal links | SKILL.md | `sdks-and-lifecycle` |
| §11.5 | Refuse | SKILL.md | `sdks-and-lifecycle` |
| §12 | Accessibility & localization | SKILL.md | `accessibility-and-localization` |
| §12.1 | Accessibility | SKILL.md | `accessibility-and-localization` |
| §12.2 | Localization | SKILL.md | `accessibility-and-localization` |
| §12.3 | Testing | SKILL.md | `accessibility-and-localization` |
| §12.4 | Refuse | SKILL.md | `accessibility-and-localization` |
| §13 | Design system (`<App>UI`) | SKILL.md | `screens-and-design-system` |
| §13.1 | The package | SKILL.md | `screens-and-design-system` |
| §13.2 | Tokens | SKILL.md | `screens-and-design-system` |
| §13.3 | Snapshot tests | SKILL.md | `screens-and-design-system` |
| §13.4 | Refuse | SKILL.md | `screens-and-design-system` |
| §14 | Error handling | SKILL.md | `api-and-errors` |
| §14.1 | Typed errors per boundary | SKILL.md | `api-and-errors` |
| §14.2 | Surfacing | SKILL.md | `api-and-errors` |
| §14.3 | Operation status lifecycle | SKILL.md | `api-and-errors` |
| §14.4 | Retry vs fail fast | SKILL.md | `api-and-errors` |
| §14.5 | Refuse | SKILL.md | `api-and-errors` |
| §15 | Observability & performance | SKILL.md | `observability` |
| §15.1 | Logging | SKILL.md | `observability` |
| §15.2 | Signposts | SKILL.md | `observability` |
| §15.3 | Crash diagnostics | SKILL.md | `observability` |
| §15.4 | Correlation | SKILL.md | `observability` |
| §15.5 | Performance | SKILL.md | `observability` |
| §15.6 | Refuse | SKILL.md | `observability` |
| §16 | Security | SKILL.md | `auth-and-security` |
| §16.1 | Keychain | SKILL.md | `auth-and-security` |
| §16.2 | Encryption at rest (when data is sensitive) | SKILL.md | `auth-and-security` |
| §16.3 | Sensitive-data boundary | SKILL.md | `auth-and-security` |
| §16.4 | Transport security | SKILL.md | `auth-and-security` |
| §16.5 | Hardening | SKILL.md | `auth-and-security` |
| §16.6 | Supply chain | SKILL.md | `auth-and-security` |
| §17 | Configuration & feature flags | SKILL.md | `tooling-and-release` |
| §17.1 | Build configuration | SKILL.md | `tooling-and-release` |
| §17.2 | Feature flags | SKILL.md | `tooling-and-release` |
| §17.3 | Minimum supported version | SKILL.md | `tooling-and-release` |
| §18 | Testing | SKILL.md | `testing` |
| §18.1 | Swift Testing is the inner loop | SKILL.md | `testing` |
| §18.2 | Test matrix | SKILL.md | `testing` |
| §18.3 | Fakes | SKILL.md | `testing` |
| §18.4 | Contract fixtures | SKILL.md | `testing` |
| §18.5 | Coverage gate | SKILL.md | `testing` |
| §18.6 | Naming & scenario tags | SKILL.md | `testing` |
| §18.7 | Pitfalls — refuse them | SKILL.md | `testing` |
| §19 | Tooling, CI & quality gates | SKILL.md | `tooling-and-release` |
| §19.1 | XcodeGen + SwiftPM | SKILL.md | `tooling-and-release` |
| §19.2 | SwiftLint | SKILL.md | `tooling-and-release` |
| §19.3 | Coverage script | SKILL.md | `tooling-and-release` |
| §19.4 | CI | SKILL.md | `tooling-and-release` |
| §19.5 | Toolchain gotchas | SKILL.md | `tooling-and-release` |
| §20 | Release & deployment | SKILL.md | `tooling-and-release` |
| §20.1 | Versioning | SKILL.md | `tooling-and-release` |
| §20.2 | Signing & pipeline | SKILL.md | `tooling-and-release` |
| §20.3 | Server compatibility | SKILL.md | `tooling-and-release` |
| §20.4 | App Store requirements | SKILL.md | `tooling-and-release` |
| §20.5 | After release | SKILL.md | `tooling-and-release` |
| §21 | Anti-pattern index | references/anti-patterns.md | `architecture` |
| §22 | New-app bootstrap checklist (walking skeleton) | references/checklists.md | `architecture` |
| §23 | New-feature checklist | references/checklists.md | `architecture` |
| §24 | When in doubt | references/checklists.md | `architecture` |
