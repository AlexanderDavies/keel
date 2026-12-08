# iOS app — operating principles

The guide's preamble, then its §0.

**Purpose:** the engineering source of truth for a Swift 6 / SwiftUI iOS client. It is deliberately
opinionated and **mechanically enforced**: the module graph compiles the layering, lint and coverage gates
fail the build, and the patterns below are the canonical ones — not a menu.

**Stack assumptions:** Swift 6 language mode (complete concurrency checking), SwiftUI + Observation, iOS 17+,
XcodeGen + local SwiftPM packages, Swift Testing + XCUITest + snapshot tests, SwiftLint strict, GRDB (+
SQLCipher when data is sensitive), AppAuth for OIDC-PKCE, `OSLog`, String Catalogs.

**How to read it:** scaffolding → end-to-end, then §22. Feature work → §0, the skills the app's `CLAUDE.md`
table names, §21, then §23. Sections §0–§4 and §14–§24 share numbering with the server guide.

> Examples use a generic **`Order`** domain. Map them onto your domain with §0.6.

## 0. Operating principles, applied to the app

The project `CLAUDE.md` §6 states the five principles and its §9 lists known AI failure modes. This section is how
they apply here. The project invariants in §0.6 rank above everything else.

### 0.1 Ask, never assume — app examples

Ask rather than guess:
- The wire shape of an endpoint or real-time frame, and what `nil` / a missing field means
- The navigation flow — which screen owns a route, what "back" and deep links do
- Which **layer** owns a responsibility (Foundation capability, Data repository, or feature logic?)
- Every error state and how it surfaces to the user
- Offline behaviour — what works, what queues, what's blocked
- Token / key formats, scopes, refresh semantics
- Retention and deletion of anything stored on device

### 0.2 Validate every assumption — app smell list

If you think any of these, stop and check:
- "The envelope is probably the same as the other endpoint."
- "It probably handles `nil`."
- "`@MainActor` is probably fine here." (Check the isolation.)
- "The SDK works like its README example." (Spike it — §10.1.)
- "The test will catch it." (Only if it asserts on it.)

Verification means: run `./scripts/coverage.sh`, launch the simulator and drive the path, and trigger the
failure case (airplane mode, killed mid-operation, server error).

### 0.3 README — what it must answer

What the app is; how to generate, build, and run it (including CocoaPods if used); how to run the gate; which
simulators to use; required Xcode/iOS versions; pinned SDK versions and how they're integrated; architecture
links. Update it with every new package, tool, SDK, command, version, or architecture deviation.

### 0.4 DRY · KISS · SOLID — Swift-idiomatically

- **DRY:** one model per concept; one mapper per boundary; one config value in one place; **rule of three**.
- **KISS / YAGNI:** a plain `struct` beats protocol + generic inside a layer; protocols exist at layer
  boundaries because they're the test seam (§1.2).
- **SOLID:**
  - **S** — View renders; ViewModel holds state + intents; Repository persists; Client calls the API;
    Mapper translates.
  - **O** — add types (a new repository, a new runtime behind a protocol), don't edit existing ones.
  - **L** — every concrete fully honours its protocol, including fakes.
  - **I** — per-concern protocols; a screen depends only on what it uses.
  - **D** — depend on protocols, inject through `init` (§4).

Follow the [Swift API Design Guidelines](https://www.swift.org/documentation/api-design-guidelines/); prefer
value types and composition.

### 0.5 Testable locally — no backend

The whole suite runs on any Mac or CI with **no server, no Docker, no network** — the deliberate inverse of
the server. The client isolates itself behind protocol seams and fakes its dependencies (§18).

```bash
cd app && xcodegen generate && ./scripts/coverage.sh
```

A change that makes the app untestable without a backend adds the seam (protocol + fake) with it. Manual
end-to-end against `./dev.sh up` is a human-owned acceptance step, never a unit-test dependency.

> **In this project:** `scripts/coverage.sh` is the full gate — SwiftLint strict → `scripts/check-layers` →
> `xcodegen generate` → build → test on the pinned `<App>-Tests` simulator → coverage ≥ 90%.

### 0.6 Applying this guide to <App>

> **Keel note:** this skill is plugin-owned. Write the project's §0.6 — invariants, domain mapping,
> sensitive-data boundary — in the app's `CLAUDE.md` under Project notes.

#### 0.6.1 Project invariants on the client

Translate each project `CLAUDE.md` §1 invariant into client rules. These rank above §0.1–§0.5:

- **<Invariant>** — <what the app must / must never do>.

#### 0.6.2 Generic → domain mapping

| Guide's example | <App> equivalent |
|-----------------|------------------|
| `Order` | `<Model>` |
| `OrderRepository` | `<Model>Repository` |
| `OrdersClient` | `<Resource>Client` |
| `<App>FeatureOrders` | `<App>Feature<Feature>` |
| `OrderStatus` | `<Model>Status` |

#### 0.6.3 Sensitive-data boundary by section

If the client handles sensitive data, state the rule per section. The pattern that worked before:

- **§5 / §14:** views and error copy never carry another user's data or raw payloads.
- **§6 / §16:** sensitive data lives only in the encrypted store; its key lives in the Keychain.
- **§7:** only what the contract requires crosses the wire.
- **§11:** push payloads carry ids only.
- **§15:** logs carry identifiers and status — never content, keys, tokens, or PII.
