---
name: tokens-and-clients
description: Use when writing or reviewing code that checks Keycloak tokens, calls another service with a token, logs out, or reads the acting user in a Keel project, or when choosing a Keycloak client, flow or audience.
---

# Keycloak — tokens and clients

> The realm file, its settings, scopes, roles and test users: `keel-keycloak:realm`. Spring Boot specifics (the
> resource server, the key source, the 503 handler, the proof test): `keel-spring-boot:security-and-config` §16 and
> `keel-spring-boot:wire-keycloak`. The rules below hold in any language.

## 1. Which client, which flow

| Who | Client | Flow |
|-----|--------|------|
| A server (API) | `<server>-api`, no flow enabled: it only receives tokens | None |
| An app on the user's device | Public, its own name | Authorization Code + PKCE `S256` (`keel-keycloak:realm` §5) |
| A service calling a server on its own behalf | Confidential, `serviceAccountsEnabled: true`, every other flow off, `fullScopeAllowed: false`, secret a `${NAME}` placeholder; `defaultClientScopes` include `<server>-api` | **client credentials**; its service account holds `<server>-user` |
| A server reading users through Keycloak's admin API | Confidential, as above; `defaultClientScopes` include **`kc-admin-api`**; a `clientScopeMappings` entry `"realm-management": [{"client": "<client>", "roles": ["view-users"]}]` | client credentials; its service account holds only `realm-management`'s **`view-users`** |

- **A service account's role needs two things**: the account **holds** the role, and the role is **in the client's
  scope**. With `fullScopeAllowed: false` a held role that is not in scope never reaches the token. For a server's
  role, the `<server>-api` scope carries it (and the audience); for `view-users`, the `realm-management` scope mapping
  above does. The grant itself is a user entry `service-account-<client>` with `"serviceAccountClientId": "<client>"`
  and `clientRoles` (and no password or email) **in the realm file**: it is client configuration, so every
  environment imports it, and the export keeps it and the scope mapping. Never in the users file, which only local
  Keycloak loads.
- **The admin API (Keycloak 26.8) also needs its audience**, which only the `kc-admin-api` scope adds: tested, a
  token with `view-users` in scope but without that audience gets **401**, and one with the audience but without
  `view-users` in scope gets **403**. Its admin client is the one client that takes `kc-admin-api`. In the realm
  file, keep `kc-admin-api` in the `clientScopes` array (an export carries it): a client that names it while the
  array lacks it loses it at import, with only a warning in the log.
- **Each caller has its own client**: never share a client or a secret between two services, so one can be revoked
  without the other, and the events say who called.
- **The narrowest role**: a service account gets the one role of the target server it needs, nothing realm-wide.
  The admin API client never gets `manage-users` or `realm-admin` to read users; its lookups are exact matches
  (`exact=true`), never a search that returns many users, and rate-limited.
- A server calling another server for itself uses its own client credentials, never the user's token: that token's
  `aud` is the first server, and forwarding it lets the first server act as the user anywhere.
- Cache a client-credentials token until shortly before its `exp`; fetching one per call loads Keycloak for nothing.

## 2. One audience per server

- Server `<server>` accepts a token only when **`aud` contains `<server>-api`**. A token for another audience is
  rejected with 401, even when it is valid in every other way: otherwise any app's token works on every server.
- A caller gets the audience by taking the **client scope `<server>-api`** (its audience mapper adds
  `<server>-api` to `aud`, and `<server>-user` comes with it). Clients have `fullScopeAllowed: false`, so a token
  never picks up an audience its client did not ask for.

## 3. Checking a token: locally, every request

Check, on every request, before anything else runs:

1. **Signature** against the realm's published keys (`<issuer>/protocol/openid-connect/certs`), algorithm `RS256`
   only; never accept `none` or an HMAC algorithm.
2. **`iss`** equals the realm's issuer exactly (`http://localhost:<keycloak port>/realms/<app>` locally).
3. **`aud`** contains `<server>-api`.
4. **`exp`** and `nbf` against the clock, with a small **clock skew** allowance (60 s at most).

- **No per-request introspection** or userinfo call: it puts Keycloak on every request's path and makes it a single
  point of failure. The price is that a revoked token works until it expires, which is why access tokens last about
  5 minutes; add a denylist only if a spec truly needs instant revocation.
- **Configure the issuer and the key URL separately**: the server checks `iss` against the issuer and fetches keys
  from the key URL, so it makes no discovery call at start, and a server in a container can fetch keys through
  another host name while `iss` stays the same.

## 4. Who is acting: `sub`

- **The acting user is the token's `sub`**, and only that: never an `email`, `preferred_username` or a user id in the
  request body, path or query. Email and username change and are personal data; `sub` is stable and opaque.
- Request shapes have no `from`, `owner` or `userId` field; the server stamps the actor from the token.
- **Access tokens carry the fewest claims they need**: `sub`, `aud`, roles. Don't add mappers for names, emails or
  phone numbers; a server that needs them looks them up (the admin API client above) and keeps them out of logs.

## 5. Roles and ownership

- **Map the server's own client roles to permissions**: `resource_access.<server>-api.roles`, nothing else (another
  server's roles mean nothing here). Missing or invalid token, or one not for this server → **401**; a token for this
  server without the role an endpoint requires (`<server>-admin`, say) → **403**. Keycloak puts a server in `aud`
  only for a user holding one of its roles, so every user holds `<server>-user` through `default-roles-<app>`
  (`keel-keycloak:realm` §6).
- **Roles say what kind of caller this is; ownership stays in the app.** "Only the owner may see this order" is a
  query scoped by `sub` (`WHERE owner_sub = :sub`), never a Keycloak role or group per object. Data is keyed by
  `sub` in every table and event key.
- Every endpoint needs a valid token by default; only the health checks and a ping stay open. A role is required
  where a feature's spec says so.

## 6. Keycloak down: keep serving

A short Keycloak outage must not take servers down with it. The key source:

- **Caches the keys** (5 minutes) and **refreshes ahead** of expiry in the background.
- On a token with an **unknown `kid`** (Keycloak rotated its key) refetches at once, **rate-limited** to one fetch
  per 30 s, so a flood of forged `kid`s cannot hammer Keycloak.
- **Keeps the cached keys when a refresh fails** (outage tolerance 1 hour), so tokens signed with a known key still
  pass during the outage.
- Uses short timeouts (connect about 1 s, read about 2 s), so a hung Keycloak doesn't hold request threads.

Answers when the keys cannot be had:

- **Keys could not be fetched** (Keycloak unreachable, nothing cached): **503** with `Retry-After` and the error
  envelope. Not 401: the caller's token may be fine, and a 401 tells clients to drop it and sign in again.
- **Unknown `kid` and the rate limit allows no refetch**, or a refetch that doesn't have it: **401**, but only while
  the server holds usable keys (the last successful fetch, a body that parses as a key set, within the outage
  tolerance); otherwise **503**, as above. The token is most likely forged, and a 503 here would let anyone make the
  server look down. (Some libraries report the rate limit as a key-fetch failure; map that cause to 401.)
- **Start lazily**: no call to Keycloak at startup, so a server starts while Keycloak is down. **Readiness does not
  include Keycloak**: an outage would otherwise pull every instance out of the load balancer, while cached keys
  still work.

## 7. Logout and logging

- **Logout revokes the refresh token** at Keycloak (the end-session or revocation endpoint, with the refresh token),
  not only by forgetting it on the device; the access token then runs out within minutes.
- **Tokens are never logged**: not the `Authorization` header, not a token in an exception message, span attribute
  or audit record, not a client secret. Log `sub` and the outcome. Redact the header in any request logging.
- Error responses never echo the token or say which check failed beyond `UNAUTHORIZED`.

## 8. Tests

- **Integration tests use real tokens** from a Keycloak container on the image the component pins, importing the
  project's realm file: never a mocked decoder or a hand-signed token standing in for Keycloak.
- Cover: a valid token → 200; no token, a wrong audience, a wrong issuer, an expired token and a bad signature → 401;
  a token for the server without the endpoint's role → 403; Keycloak stopped with keys cached → still 200; keys
  never fetched and Keycloak stopped → 503.
- A wrong-audience token comes from a client with `fullScopeAllowed: false` that lacks the scope, or from a user
  without any of the server's roles (its default roles removed); otherwise the `roles` scope adds the audience anyway.
  A 403 test's user likewise has its default roles removed and holds another role of the server.
- An "expired" test waits out the lifespan plus the clock skew, or the test configures a smaller skew.
- Locally, by hand: the `curl` in the component's `README.md` gets a `dev-cli` token for the test user that every
  wired server accepts.

## Before you finish

1. Every request path checks signature, `iss`, `aud` ∋ `<server>-api` and `exp`; the actor comes only from `sub`.
2. No token, secret or `Authorization` header reaches a log, a span or an error body.
3. The tests above pass against a real Keycloak container.
4. The component's `CLAUDE.md` Clients table names each new client, its flow and its audience.
