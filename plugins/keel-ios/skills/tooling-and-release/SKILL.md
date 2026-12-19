---
name: tooling-and-release
description: Use when working on the iOS app's configuration, feature flags or minimum version, its tooling (XcodeGen, SwiftLint, the coverage script, CI, toolchain problems) or its release, signing and App Store requirements.
paths: ["app/**"]
---

Carries guide §17, §19, §20.

# iOS app — tooling, configuration & release

> § numbers are sections of the iOS architecture guide, carried here whole; the plugin README maps each section
> to its skill. `<App>` is the app's name.

## 17. Configuration & feature flags

### 17.1 Build configuration
Per-environment endpoints and issuer in `.xcconfig` files selected by scheme (Debug-Local, Staging, Release),
read into a typed `AppConfig` at launch. Non-secret, checked in.

### 17.2 Feature flags

```swift
protocol FeatureFlags: Sendable {
    func isEnabled(_ flag: Flag) -> Bool
}
```

Remote flags behind a protocol with **bundled defaults**: fetched at launch, cached, and falling back to
defaults on any failure. Flags are added for real rollouts and removed afterwards.

### 17.3 Minimum supported version
The app reads the minimum supported version (from config/flags, or a `426` response — §7.3) and shows a
blocking upgrade screen that links to the App Store. Tested with a fake.

> **In this project:** `Config/Debug-Local.xcconfig`, `Staging.xcconfig` and `Release.xcconfig` hold
> `API_BASE_URL`, `OIDC_ISSUER` and `OIDC_CLIENT_ID`, read through Info.plist into `AppConfig` at launch; a missing or
> invalid value is a `StartupError` shown on a startup-error screen, never a crash. Staging and Release ship with an
> empty `API_BASE_URL` until those environments exist, never a placeholder host, which would receive signed-in
> requests. URLs are written `http:/$()/host` because an xcconfig line ends at a double slash. Wiring the app to the server (`keel-ios:wire-server`) points
> Debug-Local at the server's recorded port. Feature flags and the minimum-version screen are added by the change
> that needs them.

## 19. Tooling, CI & quality gates

### 19.1 XcodeGen + SwiftPM
`project.yml` generates the project (git-ignored); local packages are SwiftPM dependencies. With CocoaPods:
`xcodegen generate && pod install`, then the `.xcworkspace`.

### 19.2 SwiftLint
Strict, as a build phase and in CI. Custom rules enforce suffixes and ban `print(`, `.shared`,
`ObservableObject`, force-unwraps, and `String(decoding:as:)` (use `String(bytes:encoding:)`).

### 19.3 Coverage script
Pre-boots the simulator, runs tests with `-test-timeouts-enabled YES`, checks `xccov` against the threshold
with the §18.5 exclusions.

### 19.4 CI
lint → build → test → coverage → dependency/secret scan; green before review.

### 19.5 Toolchain gotchas
- `xcode-select` pointing at CommandLineTools breaks `xcodebuild` — set `DEVELOPER_DIR`.
- New Xcode versions may ship without a simulator runtime — install one.
- Pre-boot simulators and wait for the home screen before tests or Run.
- Regenerating the project while Xcode is open can switch the run destination — warn first; keep automated
  tests off the manual-acceptance simulators.
- C-module SDKs may need `SWIFT_INCLUDE_PATHS` in `project.yml`.
- Pin SDK versions; record them in the README.

> **In this project:** XcodeGen 2.45.4 and SwiftLint 0.63.3 are pinned (app README); CI installs their release
> zips, SHA-256 checked. `project.yml` runs `swiftlint --strict` as a pre-build phase; `.swiftlint.yml` bans `print(`,
> `.shared`, `ObservableObject`, force-unwraps and `String(decoding:` and ties each role suffix to its file name;
> `scripts/check-layers` fails a wrong-way package dependency. `scripts/coverage.sh` is the §19.3 script and the whole
> gate; `.test-simulator` pins the test device and runtime for it, CI and snapshots. The project's CI runs the app's
> job on `macos-26` with `./scripts/coverage.sh`; it does not yet scan dependencies or secrets. With a `Podfile`,
> `coverage.sh` runs `pod install` and builds the `.xcworkspace`.

## 20. Release & deployment

> **Keel note (not guide text):** this skill belongs to the plugin, so the project records its
> pipeline specifics (signing, the CI service, TestFlight groups) in the app `CLAUDE.md` Project notes; the rules below
> stand. Keel builds no release pipeline: `project.yml` starts `MARKETING_VERSION` at `0.1.0` and
> `CURRENT_PROJECT_VERSION` at `1`.

### 20.1 Versioning
Marketing version is semver (`MAJOR.MINOR.PATCH`), bumped deliberately; the build number comes from CI and
always increases. The version is sent as `X-App-Version` (§7.1).

### 20.2 Signing & pipeline
<Automatic signing / fastlane match>. CI (<Xcode Cloud / GitHub Actions + fastlane>) builds the Release
configuration, runs the full gate, and uploads to TestFlight. Internal → external TestFlight → phased App
Store release.

### 20.3 Server compatibility
Every release works against the current server; the server keeps supporting it until the minimum supported
version moves past it (project `CLAUDE.md` §7). Raising the minimum is coordinated with the forced-upgrade flow (§17.3).

### 20.4 App Store requirements
- **Privacy manifest** (`PrivacyInfo.xcprivacy`) declaring collected data and required-reason APIs; include
  SDK manifests.
- App Store privacy labels match actual data use.
- **In-app account deletion** if accounts can be created in the app (wipes local data too — §6.6).
- Export compliance (`ITSAppUsesNonExemptEncryption`) set correctly.
- Purpose strings for every permission requested.

### 20.5 After release
Watch crash-free rate and MetricKit; halt the phased release on regressions.

> **In this project:** `PrivacyInfo.xcprivacy` is in the app target, declaring no tracking, no collected data
> and no required-reason APIs: update it with each change that collects data or uses such an API.
