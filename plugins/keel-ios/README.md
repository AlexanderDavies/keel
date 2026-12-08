# keel-ios

Keel stack plugin for an iOS app: an XcodeGen + local SwiftPM app (iOS 17, Swift 6, complete concurrency checking)
with the full layered package graph from the first commit, a gate (`scripts/coverage.sh`: SwiftLint → layering check
→ build → test → coverage ≥ 90%) that is green on a fresh scaffold, and wiring to a project's server and identity
server. Default folder `app`, kind `ios`.

> Work in progress: the skills, agents and the guide § map arrive in the following tasks of Slice 2.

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

## CI cost

The app's CI job runs on GitHub's `macos-26` runner, which costs about ten times a Linux runner per minute on private
repositories (free on public ones).
