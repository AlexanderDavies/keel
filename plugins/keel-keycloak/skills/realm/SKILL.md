---
name: realm
description: Use when editing a Keel project's Keycloak realm or its test users, adding a client, client scope or role to it, or changing its login, token, session or event settings in the keel-keycloak component.
---

# Keycloak — the realm

> Clients, flows, audiences, and checking tokens in a server: `keel-keycloak:tokens-and-clients`. Wiring a Spring
> Boot server: `keel-spring-boot:wire-keycloak`; an iOS app: `keel-ios:wire-keycloak`. Paths below are in the `keel-keycloak` component (`iam/` by default);
> `<app>` is `app_name` in `.keel/project.json`.

## 1. The realm is code, and the file is the only copy

- **`realm/<app>-realm.json` is the realm**: project-owned, reviewed like code, and what every environment imports.
  Keycloak runs `start-dev --import-realm` with its data on tmpfs, so it imports the file on every start and keeps
  nothing: a user registered or a setting changed while it runs is gone after `../dev.sh down`.
- **Edit the file**, then `python3 lib/realm-check.py realm <app>` (must print `realm ok: <n> clients`), then
  `../dev.sh down` and `../dev.sh up` to load it (about 10 s). Not `docker compose restart`: it reloads the realm but
  does not rerun `setup`, so `dev-cli` is gone.
- **Or change it in the admin console**, then write it back before stopping:
  `bash lib/export-realm.sh $(docker compose ps -q keycloak)`. The export drops users (except service accounts), Keycloak's
  built-in clients and `dev-cli`, turns secrets back into placeholders, and runs the check. Read the diff before committing: an export
  carries every default Keycloak writes, so keep only what you meant to change.
- `lib/realm-check.py` and `lib/export-realm.sh` are Keel's (`keel upgrade` replaces them); never edit them.

## 2. One realm, never `master`

- **One realm per product, named `<app>`** (the check fails any other name). Its issuer is
  `http://localhost:<keycloak port>/realms/<app>`, fixed by `KC_HOSTNAME` however Keycloak is reached.
- **`master` is Keycloak's own admin realm**: never put app users, clients or roles in it. The admin console and its
  login (`KC_BOOTSTRAP_ADMIN_*` in `.env`) are local only, on `127.0.0.1`.

## 3. Test users only in the users file

- Test users live in **`realm/<app>-users-0.json`**, which Keycloak imports with the realm; never in the realm file
  (the check fails them), because the realm file is what production imports.
- The realm file's only users are **clients' service accounts** (`service-account-<client>`, `serviceAccountClientId`,
  role grants, no password or email): client configuration every environment needs
  (`keel-keycloak:tokens-and-clients` §1).
- Each password says it is local only (`dev-local-only`: the check fails a password without `local-only`).
- A user here gets no `default-roles-<app>` by itself: keep `"realmRoles": ["default-roles-<app>"]`. Through it the
  test user holds each server's `<server>-user` (§6), as everyone who signs up does. Grant any other role with
  `"clientRoles": {"<server>-api": ["<role>"]}`.
- Real people never go in either file: they register, or come from a provider, in each environment.

## 4. No literal secrets

- A confidential client's `secret` is a **`${NAME}` placeholder** that Keycloak fills from the environment at import;
  the export names it `${<CLIENT_ID_UPPER_SNAKE>_SECRET}` (`orders-worker` → `${ORDERS_WORKER_SECRET}`). The check
  fails any other `secret`.
- **Add three lines for each**: the placeholder in the realm file; `NAME=<local value>-local-only` in `.env.example`
  (and your `.env`); and `NAME: ${NAME:?set it in .env (see .env.example)}` under the `keycloak` service's
  `environment` in `docker-compose.yml`. Keycloak imports an **unset** variable as the literal text `${NAME}`, a
  working secret anyone can read here; `${NAME:?}` makes `up` fail instead.
- Other environments take the value from their own secret store, never from `.env.example`.

## 5. Clients: the fewest flows, exact URLs, no full scope

- **Apps on the user's device** (browser, mobile, desktop) are public clients with Authorization Code and **PKCE**:
  `"publicClient": true`, `"standardFlowEnabled": true`, `"attributes": {"pkce.code.challenge.method": "S256"}`.
  An iOS app is `<app-folder>-ios`: only that flow, redirect `<bundle_id>:/oauth2redirect` (the custom scheme is the
  app's recorded bundle id), no `webOrigins`, `defaultClientScopes` with the `<server>-api` of the server it calls.
- **No implicit and no password grant** on any client in the file (`implicitFlowEnabled` and
  `directAccessGrantsEnabled` stay false): both hand tokens or passwords to places that leak them. The local `dev-cli`
  has the password grant because `setup` creates it outside the file.
- **Exact `redirectUris` and `webOrigins`**: full URLs, never `*` or a wildcard path; an open redirect hands the code
  to whoever asks.
- **`"fullScopeAllowed": false` on every client with a flow.** With full scope, the built-in `roles` scope's audience
  mapper adds every server whose role the user holds to `aud`, so one app's token is accepted by servers it was never
  meant to call. Without it, a role reaches a token only when it is mapped to the client or to a scope the client takes.
- A server is a client that **only receives tokens** (`<server>-api`, no flow enabled); a service that calls another
  is a confidential client with only the service-account flow, and its role must be both granted and in its scope.
  Both are in `keel-keycloak:tokens-and-clients` §1.
- Never put Keycloak's built-in clients (`account`, `account-console`, `admin-cli`, `broker`, `realm-management`,
  `security-admin-console`) or `dev-cli` in the file: Keycloak and `setup` create them, and the check fails them.

## 6. Client scopes and roles

- **Keep `basic` and `roles` in the `clientScopes` array**, and `"defaultDefaultClientScopes": ["basic", "roles"]`.
  When the file has a `clientScopes` array, Keycloak creates none of its default scopes: without `basic` tokens have
  no `sub`, and without `roles` no `resource_access`. The check fails an array missing either.
- **Each server has a client scope `<server>-api`** with an audience mapper (`oidc-audience-mapper`,
  `included.client.audience` = `<server>-api`, access token only) and the server's role `<server>-user` mapped to it
  (`clientScopeMappings`), so a client that takes the scope gets the audience and the role together.
  `keel-spring-boot:wire-keycloak` adds all three; a client that calls the server lists the scope in
  `defaultClientScopes`.
- **`kc-admin-api` is Keycloak's own scope** (it adds the admin API to `aud`): never give it to an app; the one
  exception is a server's admin API client (`keel-keycloak:tokens-and-clients` §1). Keep it in the `clientScopes`
  array when a client names it, or the import drops the reference. Never name a scope of yours `kc-...`. `setup`
  attaches to `dev-cli` only the scopes named after a client in the realm.
- Roles are **client roles on the server's client** (`<server>-user`, `<server>-admin`), named for what they allow;
  realm roles only for something every server means the same way.
- **`default-roles-<app>` carries each server's `<server>-user`** (`composites.client` of that role in `roles.realm`;
  `wire-keycloak` adds it). Keycloak gives the default roles to everyone who signs up, and adds a server's audience
  only for a user holding one of its roles: without it a real user gets 401 from every server. Roles only some users
  should hold (`<server>-admin`) stay out of it. Keep the skeleton's `defaultRole` and the role's other composites:
  without `defaultRole` the import creates a second, empty-handed `default-roles-<app>-1` as the default.

## 7. Tokens and sessions

| Setting | Value | Why |
|---------|-------|-----|
| `accessTokenLifespan` | `300` (the check fails above 900) | A stolen or revoked token works until it expires; servers don't ask Keycloak per request |
| `revokeRefreshToken`, `refreshTokenMaxReuse` | `true`, `0` | Each refresh token works once; a replayed one ends the session |
| `ssoSessionIdleTimeout`, `ssoSessionMaxLifespan` | `1800`, `36000` | Idle sessions end; no session lives forever |
| `defaultSignatureAlgorithm` | `RS256` | Servers check signatures against the published public keys |
| `sslRequired` | `external` (never `none`) | HTTPS for anything not on localhost or a private network |

Raise a lifetime only with a written reason in the component's `CLAUDE.md`.

## 8. Logins

- **`bruteForceProtected: true`**: repeated failures lock the account for a while; the `obs` alerts and
  `runbooks/lockouts.md` cover it.
- **Password policy by length** (`length(12) and notUsername`), not by character classes, which push people to
  predictable patterns. **`verifyEmail: true`**.
- **OTP and WebAuthn available**: keep the `CONFIGURE_TOTP`, `webauthn-register` and `webauthn-register-passwordless`
  required actions enabled. Require them for a role or flow only where a spec says so.

## 9. Events: short retention

- **`eventsEnabled: true`** with **`eventsExpiration: 604800`** (7 days), and **`adminEventsEnabled: true`**: login
  and admin events hold IP addresses and usernames, so keep them only as long as an investigation needs. Admin events
  expire through **`"attributes": {"adminEventsExpiration": "604800"}`** (seconds, a string); leave
  `adminEventsDetailsEnabled` off: details store whole request bodies.
- The metrics `obs` alerts on come from `KC_EVENT_METRICS_USER_ENABLED` with `KC_METRICS_ENABLED` in the compose file,
  not from stored events. Keel's pinned image has them; an older adopted image may not (26.0 lacks the option, early
  26.x also need `KC_FEATURES=user-event-metrics`): check `kc.sh start-dev --help-all` on the pinned image.

## 10. Local only

The local Keycloak is HTTP, the dev server, data in memory and a local-only admin login. Production needs **HTTPS**,
an explicit hostname, its own database, more than one node, an admin console that is not reachable from the internet,
and its own secret store for every `${NAME}`. The realm file is what every environment imports: **after each Keycloak
upgrade, export the realm again** and commit the result, so the file matches what the new version writes.

## Before you finish

1. `python3 lib/realm-check.py realm <app>` → `realm ok: <n> clients`, exit 0.
2. `../dev.sh down && ../dev.sh up` → Keycloak imports the realm and `setup` exits 0; a `dev-cli` token for the test
   user (component `README.md`) carries the `aud` and `resource_access` you expect.
3. Every new `${NAME}` has its `.env.example` value and its `${NAME:?}` compose line.
4. The component's `CLAUDE.md` Clients table names each client you added, its flow and its audience.
