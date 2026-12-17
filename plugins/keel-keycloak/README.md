# keel-keycloak

Keel stack plugin for local Keycloak in `iam/` (or another folder you choose): one realm per product, kept as code in
`realm/`, checked in CI, with local test users and a local-only client for getting tokens with `curl`. It depends on
`keel-core`.

## What it provides

| Kind | Name | Purpose |
|------|------|---------|
| Assets | `assets/component/` | What `keel add-component` writes: `docker-compose.yml`, `realm/`, `.env.example`, `lib/realm-check.py`, `lib/export-realm.sh`, runbooks, `CLAUDE.md`, rules, CI job, `dev.sh` entry |
| Skill | `realm` | The realm as code, one realm, test users, secret placeholders, clients and scopes, token, session, login and event settings, local versus production |
| Skill | `tokens-and-clients` | Clients and flows, one audience per server, checking tokens locally, `sub`, roles and ownership, Keycloak outages, logout and logging, tests; language-general |
| Skill | `scaffold` | User-run (`/keel-keycloak:scaffold <folder>`): adds the Keycloak component, commits and checkpoints |
| Skill | `refresh` | Run by `/keel-core:upgrade`: refreshes each Keycloak component's Keel blocks, `lib/realm-check.py` and `lib/export-realm.sh` |
| Agent | `reviewer` | Stack review of a Keycloak component and the code that checks, sends or reads its tokens |

## What the assets set up

- `quay.io/keycloak/keycloak`, pinned to an exact tag, run as `start-dev --import-realm`. Host ports allocated per
  project: HTTP 8180 and management (health, metrics) 9180, the next free ones when this project's `ports` already
  records them. Both bound to 127.0.0.1. `KC_HOSTNAME` fixes every token's issuer at
  `http://localhost:<port>/realms/<app>`, however Keycloak is reached.
- The realm as code (practice 1): `realm/<app>-realm.json` is project-owned and the only copy. Keycloak imports it on
  every start and keeps nothing (its data is on tmpfs; the image declares no `VOLUME`), so `dev.sh down` leaves no
  volume, and a restart loads the file again. Console changes are written back with `lib/export-realm.sh`.
- A starting realm with practices 2–5, 8 and 13 in place: realm named after the product, never `master`; brute-force
  protection, a length-based password policy, email verification, OTP and WebAuthn available; 5-minute access tokens,
  single-use refresh tokens, session limits, RS256; login and admin events kept 7 days (`eventsExpiration`,
  `adminEventsExpiration`); the `basic` and `roles` client scopes, so tokens carry `sub` and `resource_access`;
  `default-roles-<app>` declared, so each wired server's `<server>-user` joins it and every user can call that server.
- Test users only in `realm/<app>-users-0.json`, with local-only passwords; never in the realm file, which holds only
  clients' service-account users (their role grants are client configuration).
- Client secrets as `${NAME}` placeholders that Keycloak fills at import. `.env.example` holds the local values and
  the admin login; `dev.sh` copies it to `.env` when missing (a keel-core change that applies to every component
  with a compose file and an `.env.example`), and the compose file passes each value as `${NAME:?}`, so a missing one
  fails `up` instead of being imported as the literal text.
- A one-shot `setup` (the same image, `kcadm.sh`) that, on every `dev.sh up`, creates the local-only `dev-cli` client
  (public, password grant only, never in the realm file) and gives it every client scope named after a client in the
  realm, so one `curl` gets a token that every wired server accepts. `dev.sh up` waits for it through `ready`.
- `lib/realm-check.py` (Keel-owned, Python standard library, refreshed by `keel upgrade`): fails wildcard redirect
  URIs or web origins, implicit and password grants, public clients without PKCE `S256`, literal secrets, long access
  tokens, reusable refresh tokens, brute-force protection off, `sslRequired: none`, users in the realm file (other
  than clients' service-account users, without password or email), the `master` realm, clients with a flow and
  `fullScopeAllowed` not false, a `clientScopes` array without `basic` and `roles`, login or admin events off or kept
  longer than 7 days (or never expiring), admin event details on, and Keycloak's built-in clients or `dev-cli` in the
  file.
- `lib/export-realm.sh` (Keel-owned): exports the running realm through the admin API, drops users (keeping the
  service-account users of the project's clients, with their role grants), built-in clients and `dev-cli`, turns
  secrets back into placeholders, and runs the check.
- A CI job that runs the realm check, then starts Keycloak with the realm and waits for it to be ready, printing the
  last log lines on failure.
- Runbooks for failed logins and lockouts, linked by the `obs` alerts when Keycloak reports to `obs`.

`keel-ios:wire-keycloak` adds an iOS app's own public client (`<app>-ios`, PKCE, an exact redirect URI) to the realm file.

`iam` is a shared component: servers are recorded as its clients (`project.json` `shared`) and shown as
`sign-in via iam/`. Existing projects are asked nothing until they add `iam`.

The local stack is HTTP with a local-only admin login, for development only. Production needs HTTPS, an explicit
hostname, its own database, more than one node, no public admin console, and a re-export of the realm after each
Keycloak upgrade (practice 21); the component README says so.

To install it by hand:

```
/plugin install keel-keycloak --marketplace AlexanderDavies/keel
```
