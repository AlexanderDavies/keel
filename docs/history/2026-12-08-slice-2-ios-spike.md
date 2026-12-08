# Slice 2 spike — keel-ios (2026-12-08)

Checks the "Spike first" items of the iOS design ([2026-12-08-slice-2-ios-design.md](../design/2026-12-08-slice-2-ios-design.md))
on this Mac: Apple M5, Xcode 26.6 (17F113), Swift 6.3.3, iOS 26.5 runtime (23F77), XcodeGen 2.45.4, SwiftLint 0.63.3,
Docker Desktop. The throwaway app `Spike` had an app target, `SpikeTests`, `SpikeAppUITests` and the eight design
packages (`SpikeFoundationUtilities` … `SpikeFeatureHome`), each `swift-tools-version: 6.0` (Swift 6 mode, complete
checking), `.iOS(.v17)`, `defaultLocalization: "en"`, one library and one Swift Testing test target. App targets used
`SWIFT_VERSION: "6.0"`, `SWIFT_STRICT_CONCURRENCY: complete`. None of the files were kept; the Keycloak container and
the test simulator were removed.

| Item | What was run | Result | Decision |
|------|--------------|--------|----------|
| 0. Simulator pair | `simctl list` here; the `macos-26` arm64 image readme (image 20261130.0538.1) | Both have Xcode 26.6 (default on the runner) with iOS 26.5 and `iPhone 17` | Pin `iPhone 17` / `iOS 26.5` |
| 0. `#filePath` fixture | `SpikeDataHomeTests` reads `<root>/docs/contracts/fixtures/home-ping-response-ok.json`, 5 folders above the test file's folder, on the simulator | Passes: the simulator reads the host path | Read fixtures in place; no copy fallback |
| 1. XcodeGen + 8 packages | `xcodegen generate`, `xcodebuild test` with coverage; package test targets listed in the scheme as `package: <Pkg>/<Pkg>Tests` | Generate, build and all 12 test targets pass | As designed, with the two findings below |
| 1. `xccov` | `xcrun xccov view --report --json` | Package targets are reported, **but not one target per package**: a package's sources appear under its test target (`SpikeDataHomeTests`), and only packages the app links directly also appear as a target (`SpikeFeatureHome`). Test files are listed too | Named fallback, refined: merge **per file** across all targets (max covered lines per path), keep `<App>/` and `Packages/*/Sources/`, drop the exclusions; snippet below |
| 1. Exclusions | `fnmatch` on file name: `*View.swift`, `*App.swift`, `URLSession*Client.swift`, `AppAuth*.swift`, `Keychain*.swift` | `HomeView`, `BadgeView`, `SpikeApp`, `AppAuthService` dropped; total 96.8% (60/62, 9 files); threshold 99 → exit 1 | Works |
| 2. Dependencies | Exact pins in the owning package; built for the simulator in Swift 6 packages | GRDB and swift-snapshot-testing: no warnings, no workarounds. AppAuth: builds clean, but its non-`Sendable` callbacks need care in our code (below) | Pin the three versions in **Pins** |
| 2. Snapshot | `assertSnapshot(of:as: .image(perceptualPrecision: 0.98, layout: .fixed(...)))` in `SpikeUITests` | First run records `__Snapshots__/BadgeViewSnapshotTests/badgeLight.1.png` and **fails** ("No reference was found on disk"); next run passes | Library kept; recording is a deliberate failing run |
| 3. AppAuth sign-in | Keycloak 26.8.2, scratch realm `spike` rendered from the skeleton + `api-api` client/scope (the `wire-keycloak` fixture) + public `app-ios`; `realm-check.py` → `realm ok: 2 clients`; `OIDAuthState.authState(byPresenting:…)` from the app | Redirect returns to the app; access token `aud` = `api-api`, `azp` = `app-ios`, `resource_access.api-api.roles` = `[api-user]`; events `LOGIN` (redirect `com.example.spike.app:/oauth2redirect`) + `CODE_TO_TOKEN` | AppAuth works; no `ASWebAuthenticationSession` fallback |
| 3. XCUITest login | UI test taps Sign in, types `dev-user`/`dev-local-only` into `app.webViews` fields, taps "Sign In", waits for `aud` ∋ `api-api` | Default (shared-cookie) session: run 1 passed, then 0/3 (Keycloak's SSO cookie skips the form). **Ephemeral session: 5/5** (11–12 s each) | Task 8's proof is **automated**, with an ephemeral session (below) |
| 4. Accessibility audit | `try app.performAccessibilityAudit()` on iOS 26.5 | Runs. It failed "Contrast nearly passed" on a default-tint `.borderedProminent` button (white on system blue); passed with a darker tint (`Color(red: 0, green: 0.3, blue: 0.7)`) | Works; the skeleton's tokens need an accent that passes contrast |
| 5. CI runner | runner-images README and macOS 26 arm64 readme; Actions billing docs | `macos-26` (= `macos-latest`, arm64) has Xcode 26.6 default, runtimes iOS 26.2/26.4.1/26.5, `iPhone 17`; Homebrew 7.0.17; no XcodeGen or SwiftLint preinstalled | `runs-on: macos-26` |
| 5. Pinned tools | `brew info`: formulae are `xcodegen` 2.49.0 and `swiftlint` 0.65.1 only — **brew can't install a pinned version** | Release zips of XcodeGen 2.45.4 and SwiftLint 0.63.3 downloaded, checksummed, and ran (`generate`, `--strict`) | Fallback: download pinned GitHub release zips, check SHA-256 |
| 6. Timing | `scripts/coverage.sh` (lint → generate → create + boot sim → test with coverage → xccov) after deleting `build/`, the project and the simulator, `-disablePackageRepositoryCache` | **89 s** clean; 18 s warm | e2e timeout 3 × 89 s ≈ **270 s** |

## Findings the plan must absorb

- **Target name clash.** The package `<App>UI`'s test target `<App>UITests` and the app's XCUITest target
  `<App>UITests` (design tree) produce the same `.swiftmodule`: "Multiple commands produce …/SpikeUITests.swiftmodule".
  Decision: the app's UI-test target and folder are **`<App>AppUITests`**; every package keeps `<Package>Tests`.
- **SwiftLint defaults vs the guide's code.** `--strict` with defaults fails the §2.1 `Package.swift` (trailing
  commas), GRDB idiom `db`/`t` (identifier_name) and long `.product(...)` lines. Working config: `trailing_comma:
  mandatory_comma: true`, `identifier_name: excluded: [db, id, t]`, `line_length: 140`, `opt_in_rules:
  [force_unwrapping]`, `excluded: [Packages/*/.build]`. `force_unwrapping` does not flag `URL(string: "literal")!`, so a
  `swiftlint:disable:this` there is itself a `superfluous_disable_command` error. The pre-build lint phase needs
  `ENABLE_USER_SCRIPT_SANDBOXING: NO`; it fails the build on a violation (seen).
- **AppAuth under Swift 6.** `withCheckedThrowingContinuation` cannot resume with `OIDServiceConfiguration` ("sending
  'configuration' risks causing data races"), and a `@MainActor` closure can't be passed to its callbacks. Working
  shape: one continuation over the whole flow, resuming with the `String` token; in the discovery callback
  `nonisolated(unsafe) let configuration = configuration` (commented: AppAuth calls back on the main queue) then
  `MainActor.assumeIsolated { … }`. `resumeExternalUserAgentFlow(with:)` is deprecated: use the throwing
  `resumeExternalUserAgentFlow(_:)`.
- **Ephemeral session.** `OIDExternalUserAgentIOS(presenting: vc, prefersEphemeralSession: true)` (failable) +
  `OIDAuthState.authState(byPresenting: request, externalUserAgent: agent)`: no SSO cookie carry-over, and the system
  "“App” Wants to Use “localhost” to Sign In" alert is not shown. With a shared session the alert's button is
  `springboard.buttons["Continue"]`.
- **Swift Testing in `xcodebuild`** logs `Executed 0 tests` for each package's XCTest wrapper; the `✔`/`✘` lines are
  the real results.
- Newer tools exist (XcodeGen 2.49.0, SwiftLint 0.65.1); the pins stay at the versions proven here.

## Pins

| What | Pin |
|------|-----|
| Test simulator | `device=iPhone 17`, `runtime=iOS 26.5` (here and on `macos-26`) |
| GRDB | `https://github.com/groue/GRDB.swift`, `exact: "7.12.1"` (product `GRDB`) |
| AppAuth-iOS | `https://github.com/openid/AppAuth-iOS`, `exact: "3.1.0"` (product `AppAuth`) |
| swift-snapshot-testing | `https://github.com/pointfreeco/swift-snapshot-testing`, `exact: "1.19.7"` (product `SnapshotTesting`) |
| XcodeGen | 2.45.4 — CI: release zip (brew can't pin), SHA-256 `090ec29491aad50aec10631bf6e62253fed733c50f3aab0f5ffc86bc170bdbef` |
| SwiftLint | 0.63.3 — CI: `portable_swiftlint.zip` (brew can't pin), SHA-256 `fb045e85e7cb3374f42a4840b6b85a0106302afa69035c0c6f29af4a44c810b6` |
| CI runner | `macos-26` (arm64, Xcode 26.6 default). Price: $0.062/min (Linux 2-core $0.006/min); free on public repositories |
| Coverage | `xcrun xccov view --report --json <xcresult>`, merged per file (below) |
| Clean `coverage.sh` | 89 s on an M5 → e2e timeout 270 s |

## Snippets

`.test-simulator` and the simulator commands (`runtime` matched against `simctl list runtimes -j` `name`):

```
device=iPhone 17
runtime=iOS 26.5
```

```bash
runtime_id=$(xcrun simctl list runtimes -j | python3 -c "import json,sys; print(next((r['identifier'] for r in json.load(sys.stdin)['runtimes'] if r['name']==sys.argv[1] and r['isAvailable']), ''))" "$runtime")
[ -n "$runtime_id" ] || { echo "Runtime $runtime missing: xcodebuild -downloadPlatform iOS -buildVersion ${runtime#iOS }"; exit 1; }
udid=$(xcrun simctl list devices -j | python3 -c "import json,sys; d=json.load(sys.stdin)['devices'].get(sys.argv[2],[]); print(next((x['udid'] for x in d if x['name']==sys.argv[1]), ''))" "$APP-Tests" "$runtime_id")
[ -n "$udid" ] || udid=$(xcrun simctl create "$APP-Tests" "$device" "$runtime_id")   # runtime_id: com.apple.CoreSimulator.SimRuntime.iOS-26-5
xcrun simctl bootstatus "$udid" -b >/dev/null
xcodebuild test -project "$APP.xcodeproj" -scheme "$APP" -destination "id=$udid" -enableCodeCoverage YES \
  -test-timeouts-enabled YES -resultBundlePath build/Test.xcresult -derivedDataPath build/DD -quiet
```

`xccov` total over the app's own sources (paths through `realpath`: `/tmp` is a symlink to `/private/tmp`):

```bash
xcrun xccov view --report --json build/Test.xcresult | python3 -c '
import fnmatch, json, os, sys
root, threshold = os.path.realpath(os.getcwd()), float(sys.argv[1])
EXCLUDE = ["*View.swift", "*App.swift", "URLSession*Client.swift", "AppAuth*.swift", "Keychain*.swift"]
best = {}
for target in json.load(sys.stdin)["targets"]:
    for f in target["files"]:
        rel = os.path.relpath(os.path.realpath(f["path"]), root)
        own = rel.startswith("Spike/") or (rel.startswith("Packages/") and "/Sources/" in rel)
        if own and not any(fnmatch.fnmatch(os.path.basename(rel), p) for p in EXCLUDE):
            best[rel] = max(best.get(rel, (0, 0)), (f["coveredLines"], f["executableLines"]))
covered = sum(c for c, _ in best.values()); lines = sum(n for _, n in best.values())
pct = 100.0 * covered / lines if lines else 100.0
print("total %.1f%% (%d/%d lines, %d files)" % (pct, covered, lines, len(best)))
sys.exit(0 if pct >= threshold else 1)' 90
```

`project.yml` (app target and scheme; `Spike/` is `<App>/`):

```yaml
settings:
  base: {SWIFT_VERSION: "6.0", SWIFT_STRICT_CONCURRENCY: complete, ENABLE_USER_SCRIPT_SANDBOXING: NO}
targets:
  Spike:
    settings: {base: {PRODUCT_BUNDLE_IDENTIFIER: com.example.spike.app, GENERATE_INFOPLIST_FILE: NO}}
    info:
      path: Spike/Info.plist
      properties:
        CFBundleURLTypes:
          - CFBundleURLName: com.example.spike.app
            CFBundleURLSchemes: [com.example.spike.app]     # redirect com.example.spike.app:/oauth2redirect
        NSAppTransportSecurity:                              # Debug-Local only in the real app
          NSExceptionDomains: {localhost: {NSExceptionAllowsInsecureHTTPLoads: true}}
schemes:
  Spike:
    test:
      gatherCoverageData: true
      targets: [SpikeTests, SpikeAppUITests, {package: SpikeUI/SpikeUITests}]   # one package entry per package
```

Realm client (passes `realm-check.py`; with the `api-api` client and scope from `tests/fixtures/wire-keycloak`):

```json
{"clientId": "app-ios", "enabled": true, "protocol": "openid-connect", "publicClient": true,
 "standardFlowEnabled": true, "implicitFlowEnabled": false, "directAccessGrantsEnabled": false,
 "serviceAccountsEnabled": false, "fullScopeAllowed": false,
 "redirectUris": ["com.example.spike.app:/oauth2redirect"], "webOrigins": [],
 "attributes": {"pkce.code.challenge.method": "S256", "post.logout.redirect.uris": "com.example.spike.app:/oauth2redirect"},
 "defaultClientScopes": ["basic", "roles", "api-api"], "optionalClientScopes": []}
```

CI install lines (`macos-26`):

```bash
curl -fsSL -o /tmp/xcodegen.zip https://github.com/yonaskolb/XcodeGen/releases/download/2.45.4/xcodegen.zip
echo "090ec29491aad50aec10631bf6e62253fed733c50f3aab0f5ffc86bc170bdbef  /tmp/xcodegen.zip" | shasum -a 256 -c
unzip -q /tmp/xcodegen.zip -d "$HOME/tools" && echo "$HOME/tools/xcodegen/bin" >> "$GITHUB_PATH"   # keep share/ beside bin/
curl -fsSL -o /tmp/swiftlint.zip https://github.com/realm/SwiftLint/releases/download/0.63.3/portable_swiftlint.zip
echo "fb045e85e7cb3374f42a4840b6b85a0106302afa69035c0c6f29af4a44c810b6  /tmp/swiftlint.zip" | shasum -a 256 -c
unzip -q /tmp/swiftlint.zip -d "$HOME/tools/swiftlint" && echo "$HOME/tools/swiftlint" >> "$GITHUB_PATH"
```
