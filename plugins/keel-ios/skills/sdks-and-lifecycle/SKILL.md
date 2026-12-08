---
name: sdks-and-lifecycle
description: Use when adding or wrapping a third-party SDK or swappable capability in the iOS app, or working on its lifecycle, such as scene phase, background tasks, push notifications, deep or universal links, or CocoaPods.
paths: ["app/**"]
---

Carries guide §10, §11.

# iOS app — SDKs & lifecycle

> § numbers are sections of the iOS architecture guide, carried here whole; the plugin README maps each section
> to its skill. `<App>` is the app's name.

## 10. Third-party SDKs & capability boundaries

### 10.1 Spike, confine, wrap
- **Spike before planning around an SDK**: real signatures, sync vs async, required inputs, value vs
  reference types, and distribution. Some SDKs aren't SwiftPM-consumable (CocoaPods or XCFramework only);
  some download prebuilt binaries that need explicit approval and checksums.
- **Confine** awkward dependencies to one Foundation package.
- **Wrap** them: no SDK type appears above its boundary.
- Record verified API facts in the living plan.

### 10.2 Stateful SDKs
Serialise every operation (§3.3); persist their state in your store, never SDK globals.

### 10.3 Pluggable capabilities

```swift
protocol LocalAssistant: Sendable {
    func respond(to prompt: AssistantPrompt) -> AsyncThrowingStream<String, Error>
}
```

Heavy or swappable capabilities (on-device ML, media processing, a third-party engine) sit behind a narrow
Foundation protocol. Fix the boundary early; choose the engine in the slice that ships it. The runtime is an
actor with load/unload, a memory budget, and cancellable work, never on the main actor.

### 10.4 Refuse
SDK types leaking past their wrapper; planning around unverified APIs; concurrent access to stateful SDKs.

> **Keel note (not guide text):** CocoaPods is allowed only for an SDK that can't be consumed through SwiftPM (§10.1).
> Add a `Podfile` in the app folder: `scripts/coverage.sh` then runs `pod install` after `xcodegen generate` and
> builds the `.xcworkspace`, and CI runs the same script. Pin the pod's exact version and record it in the app README
> (§16.6, §19.5). Spike, confine and wrap hold as for any SDK: no pod type appears above its wrapper.

## 11. App lifecycle, background work, push & deep links

### 11.1 Scene phase

```swift
.onChange(of: scenePhase) { _, phase in
    switch phase {
    case .active:     Task { await lifecycle.didBecomeActive() }    // reconnect, flush outbox, sync
    case .background: Task { await lifecycle.didEnterBackground() } // disconnect, schedule refresh
    default: break
    }
}
```

A `LifecycleCoordinator` in the App layer owns this; features don't observe scene phase directly.

### 11.2 Background work
`BGTaskScheduler` app-refresh for catch-up sync and outbox flush; work is short, idempotent, cancellable on
expiry, and resumes from the cursor (§8.3). Decide file-protection level so background tasks can open the
store (§16.2).

### 11.3 Push notifications
- Register for APNs after login; upload the device token as an idempotent device registration; re-upload when
  it changes; delete on logout.
- **Payloads carry ids only** — never content. Visible text is either generic or produced on device by a
  Notification Service Extension that fetches/decodes it.
- Silent pushes trigger sync; they're a hint, not a delivery guarantee — sync must work without them.
- Tapping a notification routes through the deep-link handler (§11.4).

### 11.4 Deep & universal links
One `DeepLinkHandler` in the App layer parses URLs into feature `Route`s and hands them to routers. Links
received while logged out are held and replayed after login. Every supported link has a test.

### 11.5 Refuse
Features observing scene phase; content in push payloads; relying on push for correctness; deep links that
bypass routers.

> **In this project:** `LifecycleCoordinator` (App target) gets scene phase from `RootView` and refreshes the
> screen when the app comes back from the background; `DeepLinkHandler` (App target) parses `<bundle_id>://home` into
> `HomeRoute` and never treats the sign-in redirect `<bundle_id>:/oauth2redirect` as a route; `DeepLinkHandlerTests`
> covers each link. Background tasks and push are not in the skeleton: the change that needs them adds them.
