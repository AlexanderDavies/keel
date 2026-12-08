---
name: concurrency
description: Use when writing or reviewing Swift concurrency in the iOS app, such as actors, MainActor isolation, Sendable, tasks and their lifetimes, async let and task groups, or any access to a stateful SDK.
paths: ["app/**"]
---

Carries guide §3.

# iOS app — concurrency

> § numbers are sections of the iOS architecture guide, carried here whole; the plugin README maps each section
> to its skill. `<App>` is the app's name.

## 3. Concurrency

Swift 6 language mode, complete checking.

### 3.1 Strict concurrency
Data races are compile errors. `@unchecked Sendable` needs a comment pointing at the lock or invariant that
makes the type safe.

### 3.2 Actors for stateful infrastructure

```swift
actor TokenCache {
    private var current: AccessToken?
    private var refreshing: Task<AccessToken, Error>?

    func valid(refresh: @Sendable @escaping () async throws -> AccessToken) async throws -> AccessToken {
        if let current, !current.isExpiring { return current }
        if let refreshing { return try await refreshing.value }       // single-flight
        let task = Task { try await refresh() }
        refreshing = task
        defer { refreshing = nil }
        let token = try await task.value
        current = token
        return token
    }
}
```

### 3.3 Serialise every operation on a stateful SDK
When an SDK mutates persisted state (sessions, cursors, crypto state), every operation on it — foreground
sends, live receive, background sync — goes through **one** actor or lock. Concurrent access overwrites state
and can corrupt it permanently. Reproduce races with the real SDK in a test (§18.2).

### 3.4 `@MainActor` for UI
View models are `@MainActor` and `await` into actors for I/O. Never block the main actor with sync file,
database, crypto, or network work.

### 3.5 Structured concurrency
Prefer `async let` and task groups. Retain a `Task` only for long-lived streams, tied to its owner. A
`@MainActor` class can't touch isolated state in `deinit` — give it an explicit `stop()`.

### 3.6 Refuse
`@unchecked Sendable` to silence warnings; tasks that outlive their owner; blocking the main actor; strong
`self` in retained tasks; shared mutable reference types across isolation.

> **In this project:** `project.yml` sets `SWIFT_VERSION: "6.0"` and `SWIFT_STRICT_CONCURRENCY: complete`;
> `TokenCache` in `<App>FoundationAuth` is the §3.2 actor (single-flight refresh); view models such as
> `HomeViewModel` are `@MainActor @Observable`.
