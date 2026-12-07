# Identity (Keycloak)

<!-- keel:begin keycloak -->
The project's Keycloak: one realm, `{{app_name}}`, run locally in Docker for development only. This folder owns the
realm as code and the local test users; servers wire to it and check its tokens. Root `CLAUDE.md` owns invariants,
workflow and principles. How a Spring Boot server checks tokens lives in `keel-spring-boot:security-and-config`.

## What lives here

| Path | Purpose |
|------|---------|
| `docker-compose.yml` | `keycloak` (pinned image, `start-dev --import-realm`, data on tmpfs), the one-shot `setup` (creates the local `dev-cli` client) and `ready`, which `../dev.sh up` waits on |
| `realm/{{app_name}}-realm.json` | **The realm, as code**: settings, clients, client scopes, roles; project-owned, the only copy, imported on every start |
| `realm/{{app_name}}-users-0.json` | **Local test users only**, with local-only passwords; project-owned |
| `.env.example` | Local-only admin login and the value of each `${NAME}` placeholder in `realm/`; copied to `.env` (git-ignored) |
| `lib/realm-check.py` | Keel-owned (`keel upgrade` replaces it): the realm check CI runs |
| `lib/export-realm.sh` | Keel-owned: writes a realm changed in the admin console back to `realm/` (without test users or secrets) |
| `runbooks/` | Failed logins and lockouts, linked by the `obs` alerts |
| `README.md` | Ports (loopback only), getting a token, changing the realm, what production needs |

## Guardrails

1. The realm file is the only copy; nothing survives a restart. Console changes are exported back or lost.
2. One realm, `{{app_name}}`; never `master` for app users. Admin console and login are local only.
3. Test users only in the users file; the realm file's `users` are only clients' service accounts (no password,
   no email).
4. No literal client secrets: `${NAME}` placeholders, passed by `docker-compose.yml` as `${NAME:?}`.
5. PKCE (`S256`) for apps on the user's device; no implicit or password grant; exact redirect URIs and web origins;
   `fullScopeAllowed: false` on every client with a flow.
6. Short access tokens, single-use refresh tokens, brute-force lockout on. Host ports bind 127.0.0.1 only; image pinned.

## Rules: loaded as skills

| Need | Skill |
|------|-------|
| The realm, its settings, roles, client scopes and test users | `keel-keycloak:realm` |
| Clients, flows, tokens, audiences and checking tokens in a server | `keel-keycloak:tokens-and-clients` |

## Commands

| Task | Command |
|------|---------|
| Run with the app (imports the realm, creates `dev-cli`) | `../dev.sh up` |
| Check the realm files | `python3 lib/realm-check.py realm {{app_name}}` |
| Export console changes back to `realm/` | `bash lib/export-realm.sh $(docker compose ps -q keycloak)` |
| Load an edited realm file | `../dev.sh down`, then `../dev.sh up` |
<!-- keel:end keycloak -->

## Clients

Keep this table current as servers and apps join the realm.

| Client | Kind (server, app, service) | Flow | Audience it receives or requests |
|--------|-----------------------------|------|----------------------------------|
| | | | |

## Project notes

<!-- Project-owned: anything specific to this project's identity setup (environments, providers, decisions). -->
