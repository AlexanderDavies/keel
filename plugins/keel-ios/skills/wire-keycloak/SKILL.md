---
name: wire-keycloak
description: Use when an iOS app in a Keel project is recorded as a client of the keel-keycloak component and must sign users in through it, with its own public client in the realm.
---

# Sign the app in with Keycloak

`<app>` is the iOS app folder, `<iam>` the keel-keycloak folder (usually `iam`) and `<server>` the Spring Boot
server the app calls. `keel wiring record <app> --to <iam>` has already run (from `/keel-core:add-component`); this
skill does not record. It is an ordinary reviewed change, test-first, on the current branch. The rules behind it:
`keel-ios:auth-and-security` §9 and §16.1, `keel-ios:data-and-sync` §6.6, `keel-keycloak:realm` §5–6.

A worked example (`app` calling `api`, bundle `com.example.orders.app`, project `orders`, Keycloak on 8180), every
file whole, is `references/examples.md` (Keel tests it against `tests/fixtures/wire-keycloak-ios/`; "the fixture"
below). Substitute its literals: `Orders` (packages, types), `app` (in `app-ios`), `api` (in `api-api`), `orders`
(the realm), `8180` and `com.example.orders.app`.

## 1. Read the facts

From `.keel/project.json`, never guess them:

| Fact | Where | Example |
|------|-------|---------|
| `<server>` | `calls.<app>` | `api` |
| the realm's clients | `shared.<iam>` | `["api", "app"]` |
| `<bundle_id>` | `stacks.<app>.bundle_id` | `com.example.orders.app` |
| `<keycloak port>` | `ports.<iam>.keycloak` | `8180` |
| `<app_name>` | `app_name`: the realm and `<iam>/realm/<app_name>-realm.json` | `orders` |

Stop with a clear message, and change nothing, when:

- there is no `calls.<app>`: "`<app>` calls no server; wire it to one first (`keel-ios:wire-server`): its sign-in
  client needs that server's audience."
- `<server>` is not in `shared.<iam>`: "`<server>` is not a client of `<iam>`; wire it first
  (`keel-spring-boot:wire-keycloak`), so the realm has the `<server>-api` scope the app's tokens need."
- `ports.<iam>.keycloak` or `stacks.<app>.bundle_id` is missing: say which; never invent a port or a bundle id.

## 2. The realm: the app's public client

Append the fixture's `iam/realm-additions.json` client to `clients` in `../<iam>/realm/<app_name>-realm.json`:
`"clientId": "<app>-ios"`, `"publicClient": true` (no secret: a secret in an app is public), `"standardFlowEnabled":
true` and every other flow off (no implicit, no password grant, no service account), `"fullScopeAllowed": false`,
`"redirectUris": ["<bundle_id>:/oauth2redirect"]` (exact; the scheme is the bundle id the app's `Info.plist` already
declares), `"webOrigins": []`, `"attributes"` with `"pkce.code.challenge.method": "S256"` and the same redirect as
`post.logout.redirect.uris`, `"defaultClientScopes": ["basic", "roles", "<server>-api"]` (the `<server>-api` scope
puts the server's audience and its `<server>-user` role in the token), `"optionalClientScopes": []`.

Then, in `../<iam>`: `python3 lib/realm-check.py realm <app_name>` → `realm ok: <n> clients`; read the client back
and check the redirect is exactly `<bundle_id>:/oauth2redirect` and the default scopes hold `<server>-api` (the check
does not know either). Add a row to `../<iam>/CLAUDE.md`'s Clients table: `<app>-ios` | app | Authorization Code +
PKCE (S256) | `<server>-api`. The users file stays as it is: `dev-user` holds `<server>-user` through
`default-roles-<app_name>`. Then ask how long a sign-in lasts (30 minutes idle, or stay signed in with offline
access): `references/session-length.md` has the question and, for staying signed in, the realm and app changes.

## 3. Red: the tests

Copy the fixture's tests: `Packages/<App>FoundationAuth/Tests/<App>FoundationAuthTests/` (`SessionAuthServiceTests`,
`AuthorizedTransportTests`, `KeychainTokenStoreTests`, `CheckedIdentityProviderTests`), `<App>Tests/`
`SignInViewModelTests`, `PendingDeepLinkTests` and the wired `AppEnvironmentTests`, `<App>AppUITests/SignInTests.swift`
and the wired `HomeUITests.swift`. Together they prove: sign-in saves the session in the Keychain store and a relaunch
reuses it, but a reinstall's first launch forgets it; a link opened signed out opens after sign-in; concurrent callers
refresh once and the rotated refresh token is saved; a refused refresh ends the session, an offline one keeps it; a 401
refreshes once and retries once, a second 401 signs out, signed out nothing is sent (`APIError.unauthorized`); sign-out
wipes the tokens, runs `wipeUserData()` and revokes the refresh token, and a refresh racing it is neither kept nor
saved; closing the hosted page is not an error; with the identity server down, sign-in fails with the app's error (not
`AuthError.cancelled`) without opening the page and can be retried, and Home's ping still loads, sent with no token. Run
`./scripts/coverage.sh`: it fails to compile. Keep the output.

## 4. Green: `<App>FoundationAuth`

Take from the fixture, unchanged but for the names:

- `Package.swift`: AppAuth-iOS pinned `exact: "3.1.0"` (product `AppAuth`), plus the Diagnostics, Storage and Network
  packages. AppAuth is pinned here only and imported only in `AppAuthService.swift`; `scripts/check-layers` still
  passes (Foundation may depend on Foundation).
- `KeychainTokenStore.swift`: `SessionTokens` (access token, expiry, refresh token) as one Keychain item through
  `KeyStorage`; never `UserDefaults`, a plist or view state. `forgetPreviousInstall(defaults:)` clears it on an
  install's first launch (the Keychain outlives a deleted app; the `auth.installed` marker in UserDefaults does not).
- `SessionAuthService.swift`: the `IdentityProvider` seam and the session actor (`TokenCache` refreshes single-flight;
  sign-out clears the cache and the store, runs `onSignOut`, then revokes); `FakeIdentityProvider.swift` beside it.
- `AuthorizedTransport.swift`: the `HTTPTransport` decorator that sends `Authorization: Bearer`, refreshes once on a
  401 and retries once, and signs out on a second 401.
- `CheckedIdentityProvider.swift`: GETs the issuer's `.well-known/openid-configuration` (plain transport, 5 s) before
  the page opens; no answer or not a 2xx throws the app's retryable error, never `AuthError.cancelled`.
- `AppAuthService.swift`: the app's `AuthService`; it takes the plain `transport` for that check. AppAuth runs
  Authorization Code + PKCE S256 on the hosted page with `OIDExternalUserAgentIOS(presenting:prefersEphemeralSession:
  true)`: no cookie is shared or kept (the next sign-in always shows the form, the UI test is reliable) and iOS shows
  no "wants to use … to sign in" prompt.
  Refresh and RFC 7009 revocation go to Keycloak's `protocol/openid-connect/*` endpoints under the issuer. Build
  `OIDServiceConfiguration` with `issuer:` (`OIDC_ISSUER`): without it AppAuth skips the ID token's `iss` check. AppAuth's
  callbacks are not `Sendable`: resume one continuation with the `Sendable` result, as the file does.

The skeleton's `AuthService`, `TokenCache` and `FakeAuthService` stay as they are. No password field or password
grant anywhere: the hosted page collects credentials.

## 5. Green: the app target

- `Config/Debug-Local.xcconfig`, replacing the two empty lines (an xcconfig line ends at `//`):
  ```
  OIDC_ISSUER = http:/$()/localhost:<keycloak port>/realms/<app_name>
  OIDC_CLIENT_ID = <app>-ios
  ```

  Staging and Release keep empty values until their hosts exist: a wired app then stops at launch with the startup
  configuration error naming `OIDC_ISSUER`, never a silent unsigned build. No secret goes in any xcconfig.
- `Info.plist` already declares the URL scheme `$(PRODUCT_BUNDLE_IDENTIFIER)` and `DeepLinkHandler` already ignores
  `/oauth2redirect`: check both; add nothing.
- `AppEnvironment.swift`: `auth` and `sessionEnded`; `start` takes a `keyStorage` (`KeychainKeyStorage(service: <bundle
  id>)` in `live`) and `defaults` (`.standard`), calls `forgetPreviousInstall` before building auth, fails on a missing
  `OIDC_ISSUER` or `OIDC_CLIENT_ID`, builds `AppAuthService` with the redirect `<bundle_id>:/oauth2redirect` and an
  `onSignOut` that calls `wipeUserData()` on every Data package's repository (Home's status in the skeleton; each new
  Data package adds its call here) and then yields `sessionEnded`; `start` takes `makeTransport`, the plain transport
  for the sign-in check and Home's ping. A public endpoint never takes `AuthorizedTransport`; a later client with calls
  that need sign-in takes `plainTransport` and `authorizedTransport` and picks one per call, tested
  (`references/examples.md`, last section).
- `SignInViewModel.swift` and `SignInView.swift` live in the app target, beside the composition root: a Feature may
  reach no Foundation package, and the session is app-wide state, not a feature. `ViewModelFactory.signIn()`;
  `RootView` shows sign-in until there is a session, then Home with "Sign out" below it (a toolbar item would
  fail the accessibility audit: its text ignores Dynamic Type), builds Home per session, observes `sessionEnded`, and
  handles `.onOpenURL` itself: signed out, the route waits in `PendingDeepLink` and opens after sign-in. Add the
  `signin.*` strings to `<App>/Localizable.xcstrings`.
- In `README.md`'s Dependencies table add `| AppAuth-iOS | 3.1.0 | <App>FoundationAuth |`.

## 6. Note it in the app's CLAUDE.md

In `## Project notes` (outside the `keel:` markers) add the fixture's note: sign-in through `../<iam>` with client
`<app>-ios`; tokens only in the Keychain; one refresh on 401; sign-out wipes the session and user data; the user is the
token's `sub` (the app never sends a user id); the Debug-Local values; how to run the sign-in UI test.

## 7. Gate and proof

1. `./scripts/coverage.sh` in the background: the last line is the verdict, `coverage <n>% (gate 90%)`, with
   `SignInTests` skipped. `AppAuth*` and `Keychain*` files are excluded from coverage; their logic is in tested types.
2. The proof: `../dev.sh down && ../dev.sh up` (Keycloak imports the edited realm only on start), the server running
   (`cd ../<server> && ./gradlew bootRun`), then `KEEL_IOS_SIGNIN_TESTS=1 ./scripts/coverage.sh`: `SignInTests` signs
   in as `dev-user` / `dev-local-only` on the hosted page and Home loads the server's status. Stop both after.
3. `keel-specs check` from the project root → OK. Commit and checkpoint as the caller says (from
   `/keel-core:add-component`: `feat: wire <app> to <iam>`).

## Red flags

| Thought | Reality |
|---------|---------|
| "A native username and password form is nicer" | ROPC is refused (§9.1): the hosted page collects credentials |
| "Give the client a secret, or full scope" | Public client, PKCE S256, `fullScopeAllowed: false`; the audience comes from `<server>-api` |
| "`com.example.app:/callback` will do" | The redirect is exactly `<bundle_id>:/oauth2redirect`, from `stacks.<app>.bundle_id` |
| "Send every call with the token" | A call that needs no sign-in never takes `AuthorizedTransport`: a Keycloak outage would hide it |
| "Sign-out just forgets the token" | It wipes the tokens and every Data package's user data, and revokes the refresh token |
| "Put the sign-in screen in a Feature package" | Features reach no Foundation package; the session belongs to the app target |
| "The SignInTests is flaky, use the shared browser session" | The ephemeral session is what makes it reliable |
