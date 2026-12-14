---
name: auth-and-security
description: Use when working on sign-in, tokens or session state in the iOS app, or on its security, such as the Keychain, encryption at rest, the sensitive-data boundary, TLS pinning, hardening or the SDK supply chain.
paths: ["app/**"]
---

Carries guide §9, §16.

# iOS app — auth & security

> § numbers are sections of the iOS architecture guide, carried here whole; the plugin README maps each section
> to its skill. `<App>` is the app's name.

## 9. Auth

OIDC Authorization Code + **PKCE** against Keycloak via **AppAuth**, behind `AuthService`.

### 9.1 `AuthService`

```swift
protocol AuthService: Sendable {
    func login() async throws -> Session
    func validAccessToken() async throws -> String    // single-flight refresh (§3.2)
    func logout() async                               // wipes Keychain + local data (§6.6), tears down transport
}
```

Public client, no secret. The hosted (branded) IdP page collects credentials; the app never does. Native
username/password (ROPC) is not an option — a fully native sign-in means passwordless (passkeys/OTP) and a
backend spike first.

### 9.2 Tokens & refresh
Tokens in the Keychain; transparent refresh; on 401 refresh once and retry once, a second 401 → logged out.
Never logged.

### 9.3 Session lifecycle
unauthenticated → authenticating → authenticated (silent refresh) → logged out. The UI never blocks on refresh.
User identity is the token `sub`.

### 9.4 Refuse
Tokens in `UserDefaults`/plists/view state; logging tokens or codes; blocking UI on refresh; ROPC.

> **In this project:** `<App>FoundationAuth` holds the `AuthService` protocol (`signIn()`, `accessToken()`,
> `signOut()` and `isSignedIn`: the guide's `login()`, `validAccessToken()` and `logout()`), the `TokenCache` actor
> whose `validToken(refresh:)` refreshes single-flight, and `FakeAuthService` for tests and previews. AppAuth, the
> sign-in flow, the redirect `<bundle_id>:/oauth2redirect` and the `OIDC_ISSUER` / `OIDC_CLIENT_ID` settings arrive
> when the app is wired to the identity server (`keel-ios:wire-keycloak`); until then those settings are empty and
> `AppConfig` reads them as `nil`. Once wired, a call that needs no sign-in goes out on the plain transport, never
> `AuthorizedTransport`, so an identity-server outage cannot hide it; sign-in checks the identity server answers
> before opening the hosted page. Project-wide identity rules (the IdP owns identity, the user key is `sub`) are in
> the project `CLAUDE.md` §6.

## 16. Security

### 16.1 Keychain
Tokens, keys, and the database key in the Keychain with `kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`
(Secure Enclave where the key type allows). Never in source, `UserDefaults`, plists, or view state.

### 16.2 Encryption at rest (when data is sensitive)

```swift
struct AppDatabase {
    let pool: DatabasePool

    static func openDefault(keyStore: KeyStorage = KeychainKeyStorage()) throws -> AppDatabase {
        var config = Configuration()
        config.prepareDatabase { db in try db.usePassphrase(try keyStore.databaseKey()) }
        let url = try storeURL(excludedFromBackup: true)
        return AppDatabase(pool: try DatabasePool(path: url.path, configuration: config))
    }
}
```

Random 256-bit key generated on first launch; store excluded from backups; file protection chosen explicitly
(`Complete` vs `CompleteUntilFirstUserAuthentication` if background work needs it). Write the threat model in
the spec: theft, extraction, backup leakage — not a compromised unlocked device.

### 16.3 Sensitive-data boundary
A type holding sensitive data holds no network or logging collaborator. Only what the contract needs crosses
the wire. Tests prove secrets are absent from upload bodies.

### 16.4 Transport security
TLS pinning for API, real-time, and token endpoints via a pinned `URLSession` delegate, with a rotation plan
(pin the intermediate/public key, ship backup pins).

### 16.5 Hardening
Sensitive-screen hygiene (app-switcher redaction, pasteboard/screenshot limits where it matters); jailbreak
awareness where it earns its keep; hosted login only; audited crypto libraries only.

### 16.6 Supply chain
SDK versions pinned (tags + checksums); CI dependency and secret scanning; review SDK privacy manifests (§20.4).

> **In this project:** `<App>FoundationStorage` defines `KeyStorage`, with `KeychainKeyStorage` (generic
> passwords, `kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`) for the app and `InMemoryKeyStorage` for tests.
> `AppDatabase` opens the GRDB store unencrypted: the change that first stores sensitive data adds SQLCipher, the
> Keychain-held key and the backup exclusion (§16.2), with the threat model in its spec. Only Debug-Local allows plain
> HTTP, and only to `localhost`. `PrivacyInfo.xcprivacy` is in the app target (§20.4). Third-party packages are
> exact-version SwiftPM pins in the package that owns them, listed in the app README (§16.6).
> The app's CI job does not yet scan dependencies or secrets (§19.4).
