## 22. New-app bootstrap checklist (walking skeleton)

1. **Confirm with the user:** audience, offline needs, sensitive data, auth model, minimum iOS. Fill in §0.6
   and the README.
2. **Project:** `project.yml` (Swift 6 mode, strict concurrency), schemes + `.xcconfig` per environment
   (§17.1), String Catalog, `PrivacyInfo.xcprivacy`.
3. **Gates:** SwiftLint strict build phase with custom rules; `scripts/coverage.sh` (pre-boot, ≥ 90%,
   exclusions); CI running lint → build → test → coverage → scans.
4. **Packages:** Foundation (Utilities, Diagnostics, Storage, Network, Auth), `<App>UI` with tokens, one Data
   package, one Feature package — graph enforced.
5. **Composition root** with `AppEnvironment`, view-model factory, recoverable startup error.
6. **Storage:** GRDB (+ SQLCipher if sensitive) with Keychain key, first migration, in-memory test helper.
7. **Networking:** `WrappedResponse` decoding, client with timeouts, `X-App-Version`, fixtures for the contracts
   approved in the skeleton's change spec, from
   `docs/contracts/`.
8. **Auth:** AppAuth PKCE against the local Keycloak; Keychain tokens; single-flight refresh.
9. **First screen** end-to-end: local-first render, sync, offline banner, error state; previews; snapshot and
   accessibility audit.
10. **Outbox** skeleton if the app writes (§8.1).
11. **Lifecycle coordinator** (§11.1) and deep-link handler stub (§11.4).
12. **Logging** with redaction; `traceId` on errors.
13. **README** with generate/run/test commands, simulators, pinned versions.
14. **Manual acceptance** on the dedicated simulators against `./dev.sh up`.

## 23. New-feature checklist

1. **Approved change spec** (design + deltas + contracts) and a plan that pins them (project `CLAUDE.md` §3); fixtures for any
   contract (project `CLAUDE.md` §7).
2. **Layer/package** chosen; no widened responsibilities.
3. **Protocol seam(s)** defined.
4. **Failing Swift Test** against a fake — red; implement — green; refactor.
5. **Failure paths** designed and tested: offline, transient, permanent, killed mid-operation, upgrade required.
6. **Composition root** wiring.
7. **Screen:** dumb view, `@Observable` view model, route/router, display mapper, `<App>UI` components,
   previews for each state.
8. **Accessibility & localization:** labels, Dynamic Type, catalog strings (§12).
9. **UI, snapshot, and accessibility-audit tests.**
10. **Invariants honoured** (§0.6); nothing sensitive logged.
11. **README + plan** updated; `./scripts/coverage.sh` green; `keel-specs coverage <change>` passes and
    `keel-specs archive <change>` has run; project `CLAUDE.md` §4 Definition of Done.
12. **Manual acceptance** on the dedicated simulators.

---

## 24. When in doubt

- **Which layer?** Renders → View. Screen state → ViewModel. Persists or calls the API → Data. Reusable
  capability with no business rules → Foundation.
- **Add a protocol?** At a layer boundary, yes (it's the test seam). Inside a layer, only for a second concrete
  type.
- **What if the network is down?** Render local, queue the write, show offline state.
- **What if the app is killed now?** Make sure nothing is lost and nothing stays stuck on relaunch.
- **What if this arrives twice?** Dedupe on id.
- **Can VoiceOver and large text users do this?** Check before calling it done.
- **Is it verified?** `./scripts/coverage.sh`, the simulator, and the failure path. If you can't verify it,
  ask.

> **In this project:** `scripts/coverage.sh` is the full gate — SwiftLint strict → `scripts/check-layers` →
> `xcodegen generate` → build → test on the pinned `<App>-Tests` simulator → coverage ≥ 90%.
