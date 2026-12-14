# How long a sign-in lasts

The realm template signs a user out after 30 minutes without a token refresh (`ssoSessionIdleTimeout` 1800) and after
10 hours at most (`ssoSessionMaxLifespan` 36000). On a website that is normal. On a phone it means signing in again
almost every time the app is opened. The product decides, once per app, when the app is wired for sign-in.

## The question

Ask with `AskUserQuestion` (a headless run, with no `AskUserQuestion` tool, keeps the default and says so in the
report; an answer the user already gave in this conversation is the answer):

How long should people stay signed in to `<app>`?

- **Sign in again after 30 minutes idle**: the realm's default. Nothing more to change.
- **Stay signed in**: the app asks Keycloak for offline access. Its refresh token keeps working while the app is
  used at least once every 30 days (Keycloak's offline session idle), until the user signs out. The cost: a
  long-lived credential in the Keychain. Sign-out revokes it, but on a lost phone it stays valid until it is revoked
  in Keycloak (Users → the user → Sessions).

Do not change `ssoSessionIdleTimeout` for this: it is the whole realm's limit, so web clients and the admin console
would keep their sessions longer too.

## Stay signed in: the changes

In `../<iam>/realm/<app_name>-realm.json`:

1. Add the `offline_access` client scope to `clientScopes`, unless it is there already. The template defines its
   client scopes, so Keycloak creates none of its built-in ones:

   ```json
   {"name": "offline_access", "description": "OpenID Connect built-in scope: offline_access", "protocol": "openid-connect", "attributes": {"consent.screen.text": "${offlineAccessScopeConsentText}", "display.on.consent.screen": "true"}}
   ```

2. Add its role mapping to the realm's top-level `scopeMappings` (create the list if missing). The client has
   `fullScopeAllowed: false`, so the `offline_access` role reaches the token only through this mapping. Every user
   holds that role through `default-roles-<app_name>`:

   ```json
   {"clientScope": "offline_access", "roles": ["offline_access"]}
   ```

3. On the `<app>-ios` client, set `"optionalClientScopes": ["offline_access"]`. It is optional, so only a request
   that asks for it gets an offline token.

In `Packages/<App>FoundationAuth/Sources/<App>FoundationAuth/AppAuthService.swift`, the authorization request asks for
it: `scopes: [OIDScopeOpenID, "offline_access"]`. Nothing else in the app changes. The session store, the single
refresh, sign-out and its revocation work the same with an offline refresh token.

Then `python3 lib/realm-check.py realm <app_name>` in `../<iam>` → `realm ok`, and `../dev.sh down && ../dev.sh up`
so Keycloak imports the edited realm.

Keel checked this shape against Keycloak 26.8.2 with the app's own flow (authorization code with PKCE):

- without the scope, the refresh token is `typ` `Refresh` and expires after 1800 s idle;
- with it, the token response's `scope` holds `offline_access` and the refresh token is `typ` `Offline`, expiring
  after 2592000 s (30 days) idle.

## Record it

Either answer goes in `<app>/CLAUDE.md`'s `## Project notes` (outside the `keel:` markers), one line: "Sign-in lasts
30 minutes idle (the realm's default)", or "Stay signed in: offline access, 30 days idle, revoked at sign-out".
