---
name: observability
description: Use when adding logging, signposts, crash diagnostics, traceId correlation or performance budgets and profiling to the iOS app.
paths: ["app/**"]
---

Carries guide §15.

# iOS app — observability & performance

> § numbers are sections of the iOS architecture guide, carried here whole; the plugin README maps each section
> to its skill. `<App>` is the app's name.

## 15. Observability & performance

### 15.1 Logging

```swift
let log = Logger(subsystem: "com.<company>.<app>", category: "orders.sync")
log.info("synced page count=\(count, privacy: .public) cursorAdvanced=\(advanced, privacy: .public)")
log.error("place failed code=\(error.code, privacy: .public) traceId=\(error.traceId, privacy: .public)")
```

Redaction by default; only non-sensitive values are `.public`. No `print()`.

### 15.2 Signposts
`OSSignposter` around launch, sync, and heavy work.

### 15.3 Crash diagnostics
`<App>FoundationDiagnostics` owns crash capture; reports are scrubbed of content and PII.

### 15.4 Correlation
Log the server `traceId` with every failed request so a user report resolves to one server trace.

### 15.5 Performance
- Budgets in the spec: cold launch, main-screen render, memory ceiling.
- MetricKit for launch time, hangs, and memory in the field.
- Profile with Instruments (Time Profiler, Allocations, Leaks) before each release; no hangs > 250 ms on the
  main actor.

### 15.6 Refuse
`print()`; logging bodies, tokens, or PII; `.public` on sensitive values; content in analytics.

> **In this project:** `<App>FoundationDiagnostics` provides `Log.logger(category:)` (an `os.Logger` whose
> subsystem is the bundle id) and `Signposts` (`OSSignposter` intervals, `Signposts.interval(_:)`); SwiftLint's
> `no_print` rule fails any `print(`. Crash capture (§15.3) and MetricKit (§15.5) are added by the change that needs
> them. Project-wide rules (no secrets, PII or user content in any signal) are in the project `CLAUDE.md` §6.
