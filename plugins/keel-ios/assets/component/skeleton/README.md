# {{AppName}} — iOS app

The `{{component}}` component: a Swift 6 / SwiftUI app for iOS 17+, generated with XcodeGen from `project.yml` and
split into local SwiftPM packages, one per layer and concern (`App → Feature → Data → Foundation`). The Xcode project
is generated, never committed. Rules for working on it: `CLAUDE.md`.

## Tools

| Tool | Version | Install |
|------|---------|---------|
| Xcode | 26.6 | App Store or developer.apple.com |
| iOS simulator runtime | the `runtime=` in `.test-simulator` | `xcodebuild -downloadPlatform iOS -buildVersion <x.y>` |
| XcodeGen | 2.45.4 | release zip from github.com/yonaskolb/XcodeGen (Homebrew installs only the latest) |
| SwiftLint | 0.63.3 | `portable_swiftlint.zip` from github.com/realm/SwiftLint (Homebrew installs only the latest) |

CI installs the same XcodeGen and SwiftLint release zips, checked against their SHA-256 (`.github/workflows/keel.yml`).

## How do I…

| Task | Command |
|------|---------|
| Open it in Xcode | `xcodegen generate && open {{AppName}}.xcodeproj` |
| Run it against the local stack | `../dev.sh up`, then run the `{{AppName}}` scheme (Debug-Local) on a simulator |
| Run the gate (before "done") | `./scripts/coverage.sh` — lint, layers, generate, build, test, coverage ≥ 90% |
| Lint | `swiftlint --strict` |
| Check the package layering | `scripts/check-layers` |
| Run the sign-in UI test too | `KEEL_IOS_SIGNIN_TESTS=1 ./scripts/coverage.sh` (needs `iam` running) |

`coverage.sh` creates a dedicated simulator, `{{AppName}}-Tests`, from `.test-simulator` (device and runtime, the same
pair CI uses) and writes its output under `build/`. Coverage counts `{{AppName}}/` and `Packages/*/Sources/`, except
views (`*View.swift`), the `@main` file, generated code and the thin platform adapters (`URLSessionHTTPTransport`,
`URLSession*Client`, `AppAuth*`, `Keychain*`), which manual acceptance checks.

## Configuration

`Config/Debug-Local.xcconfig`, `Staging.xcconfig` and `Release.xcconfig` hold `API_BASE_URL`, `OIDC_ISSUER` and
`OIDC_CLIENT_ID`, read into `AppConfig` at launch. They are not secret and are committed. URLs are written
`http:/$()/host` because an xcconfig line ends at a double slash. Only Debug-Local allows plain HTTP, to `localhost`.
Staging and Release start empty: until their hosts are set, those builds stop at the startup-error screen instead of
calling a placeholder host.

## Dependencies

Pinned exactly in the package that owns them:

| Package | Version | Owner |
|---------|---------|-------|
| GRDB.swift | 7.12.1 | `{{AppName}}FoundationStorage` |
| swift-snapshot-testing | 1.19.7 | `{{AppName}}UI` (tests only) |

Snapshot references live in `Packages/{{AppName}}UI/Tests/{{AppName}}UITests/__Snapshots__/`, recorded on the
`.test-simulator` pair. A missing reference is recorded by the next test run, which fails once; delete a reference
to re-record it after a deliberate design change, and commit the new image.

CocoaPods only when an SDK can't be consumed through SwiftPM: with a `Podfile`, `coverage.sh` runs `pod install` and
builds the `.xcworkspace`.
