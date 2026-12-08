# Slice 3, part 4: keel-keycloak — Design

- **Date:** 2026-12-07
- **Status:** Built (2026-12-07); the rows and bullets marked "Built:" record where the build differs from the approved text
- **Builds on:** `main` at 533282f (Slice 3 part 3: `keel-kafka`), `docs/design/2026-12-06-slice-3-kafka-design.md`
- **Source material:** the Spring Boot `security-and-config` skill §16 (OIDC resource server, trust the token, IdP
  admin API), the `resilience` skill's OIDC/JWKS row (§10.4), the `testing` skill's Keycloak row (realm import from
  `iam/realm/*.json`, real tokens) and the contract template's `auth: bearer (Keycloak, audience …)`. Nothing Keycloak
  exists in the Spring skeleton yet.

## Why

Slice 3 adds the infrastructure a Spring Boot server runs against, one plugin at a time: Postgres, OpenTelemetry,
Kafka, and now Keycloak. The Spring skills already assume a Keycloak realm in `iam/realm/`, tokens addressed to the
API, and the acting user taken from `sub`, but nothing gives a project an identity provider, a realm kept as code, or a
server wired to validate tokens. Each project would hand-build its realm in the admin console, where it can't be
reviewed, diffed or reproduced, and each server would make its own choices about token checks.

`keel-keycloak` supplies a local Keycloak whose realm is a reviewed file, checks that file in CI, and wires servers to
it test-first, including how a server behaves when Keycloak is down.

## Goals

1. **`keel-keycloak`** adds an `iam` component: a local Keycloak started by `../dev.sh up`, which returns only once the
   realm is loaded and Keycloak is ready.
2. **The realm is code.** `iam/realm/<app>-realm.json` is the only copy of the realm; Keycloak loads it on every
   start and keeps nothing between restarts, so what runs is always what the file says.
3. **`iam` is shared**, like `obs` and `kafka`: one `iam` per project, and every server can join it. Each server
   joining gets its own API client and audience. (iOS joins later, as a sign-in client, when `keel-ios` exists.)
4. **A weak or broken realm fails CI**: wildcard redirects, implicit or password grants, a public client without PKCE,
   a literal secret, long token lifetimes or users in the realm file fail a check; Keycloak then loads the file to prove
   it works.
5. **Servers wire to it** through `keel-spring-boot:wire-keycloak`, proven against a real Keycloak with real tokens,
   including key rotation and a Keycloak outage (practice 22).
6. **`iam` reports to `obs`.** When both exist, `iam` can be a client of `obs`: the Collector scrapes Keycloak's metrics
   and Grafana alerts on failed logins and lockouts, each alert linking a runbook.
7. **The 22 practices** below are taught, applied by the assets and the wiring, and checked by a reviewer.
8. **Nothing changes for existing projects** beyond what `keel upgrade` refreshes; a project without `iam` is asked
   nothing.

## Non-goals

- Production Keycloak (HTTPS, hostname, a production database, clustering, a deploy pipeline that applies the realm).
  The skills say what production needs (practice 21); only the local stack is set up.
- Sign-in through other providers (Google, Apple and similar), login and email theming, custom Keycloak extensions
  (SPIs), several `iam` components in one project. All four go in the framework design's "Later" table.
- Applying the realm to a running Keycloak without a restart (approach B below), and keeping locally registered users
  across restarts.
- Wiring non-Spring clients. `keel-ios` adds its own `wires.keycloak` skill (a public PKCE client) when it exists.

## Anti-goals

| Failure | Guardrail |
|---------|-----------|
| The realm someone tested isn't the realm in the repository | Keycloak keeps nothing between restarts and loads the file on every start; console changes are lost unless exported back with the export script |
| A token meant for one service is accepted by another | Each server has its own audience `<server>-api` and rejects tokens not addressed to it |
| A Keycloak outage logs every user out | The server keeps the keys it has, answers 503 (not 401) when it has none, and its readiness doesn't depend on Keycloak (practice 22) |
| Secrets or test users leak into what ships | No literal secret in the realm file (environment placeholders); test users only in the dev users file; the CI check fails either |
| An insecure realm setting slips in through the console | The CI check fails wildcard redirects, implicit and password grants, public clients without PKCE, long token lifetimes and `sslRequired: none` |
| Personal data spreads through logs and events | `sub` is the user key; tokens are never logged; login and admin events keep a short retention |
| Keel overwrites what the project wrote | The realm file, the users file and the runbooks are project-owned; only Keel-marked blocks and Keel's helper scripts are refreshed |
| Wiring the user didn't ask for | As parts 1–3: only after the user picks it; "just the component" touches nothing else |

## Decisions — yours

| Decision | Choice |
|----------|--------|
| Practices | All 22 below: the 21 proposed, plus 22 (the server keeps working through a short Keycloak outage) |
| Shape | **Shared**: one `iam` across all servers and, later, apps |
| How the realm gets into Keycloak | **Approach A**: Keycloak's own import, nothing kept between restarts (below) |
| Later items | Other sign-in providers, theming, custom extensions, several `iam` components: recorded in "Later" |
| Build | Subagent-driven |

## Decisions — my calls (check these)

| Decision | Choice | Why |
|----------|--------|-----|
| Image | `quay.io/keycloak/keycloak`, the latest stable release at build time, pinned exactly (the spike pins it) | Practice 15; Keycloak's own image |
| How it starts | `start-dev --import-realm`, data on tmpfs, `KC_HEALTH_ENABLED` and `KC_METRICS_ENABLED` on; a health check against `/health/ready` on the management port (through bash's `/dev/tcp`, as the Kafka registry does, if the image has no `curl`); `KC_HOSTNAME` = `http://localhost:{{port_keycloak}}` so every token's `iss` is the same however Keycloak is reached | Approach A; `docker compose up --wait` then returns only when the realm is loaded. A fixed hostname keeps `iss` stable for servers and tests |
| Default folder and kind | Folder `iam`, kind `keycloak`, `"role": "shared"`, `client_label` `sign-in via` | The folder the Spring skills already name; `keel state` shows `sign-in via iam/` on each server |
| Ports | `keycloak` 8180 (HTTP) and `keycloak_management` 9180 (health and metrics), allocated per project like every port, published on `127.0.0.1` | Keycloak's defaults (8080, 9000) collide with the first server and are common; 8180 is a familiar Keycloak alternative |
| Realm name | The project's `app_name` | One realm per product (practice 2); matches the issuer the testing skill uses (`/realms/<app>`) |
| Files | `iam/realm/<app>-realm.json` (the realm, project-owned) and `iam/realm/<app>-users-0.json` (dev test users, project-owned), both in Keycloak's own directory-import layout, so Keycloak loads the users file with the realm | Practice 3 without a second realm; the spike confirms the layout |
| Secrets | Client secrets in the realm file are `${ENV_NAME}` placeholders, which Keycloak fills in at import; `iam/.env.example` holds the local values, and the compose file passes them | Practice 4; the spike confirms Keycloak's placeholder support |
| Local token for a developer | A one-shot `setup` service (Keycloak's image, `kcadm.sh`) creates a local-only `dev-cli` client with direct access grants after Keycloak is ready, never in the realm file; the README shows the `curl` that gets a token as a test user | Developers can call their API with `curl` without an app; the password grant stays out of the realm (practice 5). It's local only, because the realm file is what any other environment gets |
| A server joining `iam` | `wire-keycloak` adds to the realm file: a client `<server>-api` (no flows enabled: it only receives tokens), a client scope `<server>-api` with an audience mapper adding `<server>-api` to `aud`, and an example client role. App clients (later) take that scope. The server checks `aud` contains `<server>-api` and maps `resource_access.<server>-api.roles` to authorities | Practice 6 and the user's choice of one audience per server. The contract template's `audience <app>-api` changes to `<server>-api` |
| Shared wiring | `keel-spring-boot`'s `stack.json` `wires` gains `"keycloak": "keel-spring-boot:wire-keycloak"`; `keel-otel`'s `stack.json` gains `receivers.keycloak` and `client_alerts.keycloak`. No core change is expected: shared-of-shared and per-kind receivers landed in part 3 | Same paths as Kafka |
| Metrics and alerts | The Collector scrapes `host.docker.internal:{{port_keycloak_management}}/metrics` with a `prometheus` receiver. User event metrics are on (`KC_EVENT_METRICS_USER_ENABLED`), and two alerts use them: failed logins above a threshold, and any brute-force lockout. Each links `iam/runbooks/<alert>.md` | Practice 19; metric names are confirmed in the spike |
| CI | The `iam` job runs `iam/lib/realm-check.py` (Python standard library; Keel-owned, one Keel block over the whole file, refreshed by `keel upgrade`), then starts Keycloak with the realm and waits for `/health/ready`, failing with the last log lines | Goal 4. The GitHub runner has `python3`; JSON is awkward in shell |
| Realm check rules | Fails: a redirect URI or web origin with `*`; `implicitFlowEnabled`; `directAccessGrantsEnabled` on any client; a public client with standard flow and without `pkce.code.challenge.method` = `S256`; a `secret` that isn't a `${…}` placeholder; `accessTokenLifespan` > 900 s; refresh-token reuse allowed (`revokeRefreshToken` false); `bruteForceProtected` false; `sslRequired` = `none`; any `users` in the realm file; a realm named `master`; a client with a flow enabled and `fullScopeAllowed` not false; a `clientScopes` array without `basic` and `roles` | Practices 1–13 that a file can show. Thresholds are the builder's to tune, within these |
| Server resilience | The server's JWT decoder caches keys, refetches on an unknown `kid` (rate-limited), keeps cached keys when a refresh fails, has short connect and read timeouts, and maps a key-fetch failure to 503 with the error envelope. Startup looks Keycloak up lazily. The readiness group doesn't include Keycloak | Practice 22. Built from the spike: Spring's defaults do none of the first three, so `wire-keycloak` sets them (see Spike first) Built: a key-fetch failure answers 503 with `Retry-After`, except a rate-limited fetch answers 401 only while the server holds usable keys (the last successful fetch within the 1 h outage tolerance, `RealmKeys`); a server started during an outage answers 503. |
| Keycloak's built-in clients | The realm file holds only the project's own clients. `export-realm.sh` drops Keycloak's built-in clients (`account`, `account-console`, `admin-cli`, `broker`, `realm-management`, `security-admin-console`) and `dev-cli`, drops ordinary users, and turns secret values back into `${…}` placeholders; Keycloak creates the built-ins itself on import. The realm check applies every rule to every client in the file and fails a client named after a built-in ("remove it: Keycloak creates it") | No exemption to dodge by naming, and a console round-trip passes CI. The spike confirms Keycloak recreates the built-ins Built: the realm file may hold service-account users (`serviceAccountClientId` set, no credentials, no email) so client role grants work in production, where only the realm file is imported; `export-realm.sh` keeps them with their grants and drops every other user (those live only in the users file). A service-account role must be both held and in the client's scope (`fullScopeAllowed: false`); Keycloak 26.8's admin API also needs the `kc-admin-api` audience, which the admin-API client alone takes. These are rules in `tokens-and-clients` and the reviewer; `realm-check.py` does not check them. |
| The `dev-cli` token | On every start, `setup` creates `dev-cli` and attaches every client scope whose name is also a client in the realm (each server's `<server>-api`; never the built-in `kc-admin-api`) as a default scope, so its token carries every server's audience. `wire-keycloak` adds `<server>-user` to the realm's `default-roles-<app>` composite, so every user holds it (see the next row). The README's `curl` therefore gets a token every wired server accepts | Nothing to edit in `setup` when a server joins; a developer's token works across servers |
| What a wired server protects | Secure by default: every endpoint except `/v1/ping` and the actuator health endpoints needs a valid token addressed to the server; a role is required only where a feature's spec says so. `wire-keycloak` gives existing HTTP integration tests a token helper that gets real tokens from the test container, and they keep passing. The proof test protects one test endpoint with the example role to show 403 | Practice 6 and the invariant that the acting user comes from the token; a server half-protected by default is the dangerous case Built: Keycloak adds a server's audience only for users holding one of that server's roles, so a signed-in user with no role on a server gets 401 there, not 403. `wire-keycloak` therefore adds `<server>-user` to the realm's `default-roles-<app>` composite: every user, a real sign-up included, holds it and can call the server (proven on 26.8.2: a user with only the default roles gets `aud` ∋ `<server>-api` and 200; the export round-trip keeps the composite). The users file no longer grants it. The server client `<server>-api` is a public client with every flow off (no secret). |
| Issuer and key URLs | `wire-keycloak` sets both `issuer-uri` (`${KEYCLOAK_ISSUER_URI:…}`) and `jwk-set-uri` (`${KEYCLOAK_JWK_SET_URI:…/protocol/openid-connect/certs}`). The decoder fetches keys from the second and checks `iss` against the first, so it makes no discovery call at start, and a server in a container can point the key URL at `host.docker.internal` while `iss` stays `localhost` | Costs one property; makes lazy start (practice 22) the default and keeps containerised servers possible. Today servers run on the host, as with Kafka |
| When the spike disproves an assumption | The build carries on with the named fallback, writes a "Built:" note here, and stops for the user only if a practice can't be met at all. Fallbacks: no import-time placeholders → `setup` sets client secrets through `kcadm.sh`; users file not loaded → `setup` imports it with `kcadm.sh`; no `curl` or bash in the image → a health check from a sidecar; Spring drops cached keys on a failed refresh → `wire-keycloak` supplies its own caching key source; other metric names → the alerts use what the spike finds | The build is subagent-driven, so each fallback has to be decided up front |
| Proof test | `wire-keycloak` adds `KeycloakWiringIntegrationTest`: a Keycloak container on the same image as `stack.json`, importing the project's realm file. Through the admin API the test creates a throwaway client with the `<server>-api` scope and a user, and gets real tokens. It asserts: a valid token → 200; no token, a wrong audience, an expired token or a bad signature → 401; a token without the role → 403; after a key rotation, a token signed with the new key → 200; with Keycloak stopped, a token signed with a cached key → 200; a fresh context with Keycloak stopped → 503, not 401 | Mirrors parts 1–3: the wiring is proven against the real thing, including practice 22 |
| Test container | The Testcontainers Keycloak module (`com.github.dasniko:testcontainers-keycloak`) if it supports the pinned image and Boot 4; otherwise a `GenericContainer` | The testing skill already names "the Testcontainers Keycloak module"; the spike decides |
| Data and volumes | Everything Keycloak writes is on tmpfs; every `VOLUME` the image declares is mounted, so `dev.sh down` leaves nothing | Approach A and practice 16 |
| Skills | `keel-keycloak:realm` (practices 1–8, 13–14), `keel-keycloak:tokens-and-clients` (9–12, 22, language-general), `scaffold`, `refresh`; agent `keel-keycloak:reviewer` checking the practices table. Spring's `security-and-config` §16 keeps the Spring specifics and points to these; its audience wording changes to `<server>-api`. The `testing` skill's Keycloak row names the pinned image | As `keel-otel` and `keel-kafka`: general rules in the component's plugin, stack specifics in the stack's Built: `/keel-keycloak:refresh` stays model-invocable (only `scaffold` is user-run), like keel-kafka, because `/keel-core:upgrade` invokes refresh skills. |

## Approaches considered (how the realm gets into Keycloak)

| Approach | How | Trade-off |
|----------|-----|-----------|
| **A. Keycloak's own import, nothing kept (chosen)** | `start-dev --import-realm` reads `iam/realm/`; data on tmpfs; secrets from environment placeholders | One pinned image, and what runs always matches the file. Users registered while developing go on restart (as `obs` data does); a realm change needs a restart of about 10 s |
| B. `keycloak-config-cli` applies the file to a running Keycloak | A helper container applies only the differences on every `dev.sh up` | Users survive and changes apply live, and the same tool could apply to production. Costs a second pinned image whose releases support only some Keycloak versions, and more for Keel to test |
| C. Terraform's Keycloak provider | Realm as HCL, applied by `terraform apply` | Brings a new tool and state file into every project for a local stack; the testing skill's realm JSON import no longer works |

The user picked A. B can be added later without changing the realm file.

## Design

### 1. keel-keycloak

Assets (`plugins/keel-keycloak/assets/component/`), default folder `iam`:

| File | Content |
|------|---------|
| `skeleton/docker-compose.yml` | `keycloak` (`start-dev --import-realm`, realm folder mounted read-only, tmpfs data, health and metrics on the management port, ports on `127.0.0.1`), `setup` (the `dev-cli` client, once ready), `ready` (idle, starts only after `setup` exits 0) |
| `skeleton/realm/{{app_name}}-realm.json` | Project-owned starting realm: realm `{{app_name}}`, `sslRequired: external`, brute-force protection, password policy `length(12)` (plus `notUsername`), email verification, OTP and WebAuthn available, token and session lifetimes per practice 8, refresh-token rotation, RS256, login and admin events with short retention; no clients until something joins Built: it declares `defaultRole` and `default-roles-{{app_name}}` with Keycloak's own composites (`offline_access`, `uma_authorization`, `account` `view-profile` and `manage-account`), which `wire-keycloak` extends; without `defaultRole` the import creates a second `default-roles-{{app_name}}-1` as the default, and a composite naming an undeclared realm role fails the import. Admin events expire through `attributes.adminEventsExpiration`. |
| `skeleton/realm/{{app_name}}-users-0.json` | Project-owned dev users: one test user with a local-only password, marked as such Built: `dev-user` has first and last names (Keycloak 26.8 refuses the password grant without them); every user except clients' service accounts lives only in this file. |
| `skeleton/.env.example` | Local-only values for the realm's placeholders and the admin login Built: `dev.sh` (keel-core, every component; `up`, `down` and `status`) copies it to `.env` when the component has a compose file and `.env` is missing and never overwrites one; a placeholder added to `.env.example` later is not copied into an existing `.env`, and `up` fails pointing at `.env.example`. A realm edit loads on the next `dev.sh down` then `up`. |
| `skeleton/lib/realm-check.py` | Keel-owned: the CI realm check above |
| `skeleton/lib/export-realm.sh` | Keel-owned: exports the running realm back into `realm/` (without ordinary users), for console changes worth keeping Built: the export is Keycloak's admin-API partial export through `kcadm.sh` inside the running container, logging in with `KC_BOOTSTRAP_ADMIN_USERNAME` and `_PASSWORD` from its environment, because `kc.sh export` hits "database file is locked" in the running dev container. Normalising keeps service-account users and their grants, and `clientScopeMappings` (for example `realm-management` to `view-users`) of kept clients. |
| `skeleton/runbooks/failed-logins.md`, `lockouts.md` | Linked by the `obs` alerts |
| `skeleton/README.md` | `../dev.sh up`; ports; getting a token with `curl`; changing the realm (edit, or console then export); what production needs (practice 21) |
| `CLAUDE.md`, `rules/keycloak.md`, `dev-entry.sh`, `ci-job.yml`, `product-row.md` | As other components |
| `stack.json` | `{"component": "iam", "kind": "keycloak", "role": "shared", "source_dir": "iam", "ports": {"keycloak": 8180, "keycloak_management": 9180}, "image": "…", "realm": "realm", "block_files": ["lib/realm-check.py", "lib/export-realm.sh"], "client_label": "sign-in via"}` |

`keel-otel` gains `receivers/keycloak.yaml` and `alerts/keycloak.yaml` with the `stack.json` entries above.
`keel-core`'s `add-component` table, the adding-a-component guide and the marketplace gain the `iam` row.

### 2. Spring Boot wiring (`keel-spring-boot:wire-keycloak`)

Test-first, as `wire-postgres`, `wire-otel` and `wire-kafka`:

1. Add `spring-boot-starter-oauth2-resource-server` (and the test container dependency), then write the failing
   `KeycloakWiringIntegrationTest` above, with a small protected test endpoint (or the first real one, if any).
2. Add the server's client, client scope and example role to `../iam/realm/<app>-realm.json`.
3. Configure `spring.security.oauth2.resourceserver.jwt.issuer-uri` from
   `${KEYCLOAK_ISSUER_URI:http://localhost:<keycloak port>/realms/<app>}`, the audience validator for `<server>-api`,
   the role converter, the decoder timeouts and cache, and the 503 mapping.
4. Keep `/v1/ping` and the actuator health endpoints open; everything else requires a valid token. The existing tests
   still pass, and the app starts with Keycloak down.
5. Note in the component's `CLAUDE.md`: sign-in goes through `../iam`; the acting user is `jwt.getSubject()`.

### 3. Practices

| # | Practice | Taught in |
|---|----------|-----------|
| 1 | The realm is one project-owned file, the only copy; loaded on every start; console changes exported back or lost | assets, `realm`, export script |
| 2 | One realm per product; never `master` for app users; admin console on localhost only, local-only admin login | assets, realm check, `realm` |
| 3 | Test users only in the dev users file, never in the realm file | assets, realm check Built: the realm file may hold clients' service-account users (no credentials, no email), as their grants are client configuration. |
| 4 | No literal client secrets in the realm file; environment placeholders | assets, realm check |
| 5 | Apps on the user's device use Authorization Code + PKCE (S256); no implicit or password grants; exact redirect URIs and web origins | realm check, `realm` |
| 6 | Each server is a client that only receives tokens, with its own audience `<server>-api`; tokens for another audience are rejected | `wire-keycloak`, `tokens-and-clients` |
| 7 | Service-to-service calls use their own confidential client (client credentials) with the narrowest role; the admin API client gets only `view-users` | `tokens-and-clients`, Spring §16.3 |
| 8 | Access tokens about 5 minutes; refresh tokens single-use; session idle and maximum set; RS256 | assets, realm check |
| 9 | Tokens checked locally on every request (signature against the published keys, `iss`, `aud`, `exp`, small clock skew); no per-request introspection | `wire-keycloak`, `tokens-and-clients` |
| 10 | Users are identified by `sub`, never email or username; access tokens carry the fewest claims they need | `tokens-and-clients`, Spring §16.2, reviewer |
| 11 | The server maps its client roles to authorities; data ownership stays in the app, keyed by `sub` | `wire-keycloak`, `tokens-and-clients` |
| 12 | Logout revokes the refresh token; tokens are never logged | `tokens-and-clients`, reviewer |
| 13 | Brute-force lockout on; password policy by length; email verification; OTP and WebAuthn available | assets, realm check |
| 14 | Login and admin events recorded with short retention (they hold IPs and usernames) | assets, `realm` Built: admin events expire through the realm attribute `adminEventsExpiration` (`"604800"`, seconds), which Keycloak 26.8.2's event store reads and the export keeps. |
| 15 | Image pinned exactly; `dev.sh up` returns only once ready, and prints the last log lines on failure | assets |
| 16 | Every volume the image declares is mounted explicitly; nothing left after `dev.sh down` | assets, e2e |
| 17 | Servers wire through `wire-keycloak`, proven with real tokens: 401 for a bad or missing token, 403 for a user holding another role of the server (Built: a user with no role on the server gets 401, as Keycloak adds the audience only for a user holding one of its roles; every user holds `<server>-user` through `default-roles-<app>`, so the 403 test uses a user whose default roles were removed; a token with a valid signature and another `iss` gets 401) | `wire-keycloak` |
| 18 | CI checks the realm file and proves Keycloak loads it | CI job |
| 19 | `iam` reports to `obs`: Keycloak metrics scraped; alerts on failed logins and lockouts, each with a runbook | generated receivers and alerts, runbooks |
| 20 | A reviewer and skills cover these practices | `keel-keycloak:reviewer` |
| 21 | Local is HTTP and local-only; production needs HTTPS, an explicit hostname, its own database, more than one node, no public admin console, and a re-export after each upgrade | README, `realm` |
| 22 | The server keeps working through a short Keycloak outage: keys cached, refetched on an unknown `kid` (rate-limited), kept when a refresh fails; a key-fetch failure is 503, not 401; lazy startup; readiness doesn't depend on Keycloak | `wire-keycloak`, `tokens-and-clients`, Spring §10.4 |

### 4. Existing projects

No `iam` folder, no question. `obs` folders gain the Keycloak receiver and alert templates through `keel upgrade`.
Spring servers from earlier versions have no resource server and are untouched until `wire-keycloak` runs. The Spring
skill text changes (audience `<server>-api`, the pinned image) apply to new work.

## Testing

- Unit: `iam` scaffolds with its ports allocated (8180 and 9180, or the next free); `candidates` for `iam` lists
  servers and not databases; `record iam --all` records only servers; a server joining `iam` gets
  `keel-spring-boot:wire-keycloak`; `record iam --to obs` records `iam` under `shared.obs`; the receivers block with
  Postgres, Kafka and Keycloak clients; the alerts block with Kafka and Keycloak; state lines show `sign-in via iam/`;
  every image pinned; backfill brings the new `obs` facts to an old record.
- `realm-check.py` (no Docker): accepts the skeleton realm and rejects one fixture per rule above; refuses users in
  the realm file but not in the users file.
- End to end (Docker, `KEEL_E2E=1`): `api/` (Spring Boot), `iam/`, `obs/`, `api` wired to `iam`, `iam` wired to `obs`.
  `dev.sh up` exits 0 only once Keycloak is ready; the realm and test user exist; the `dev-cli` token is accepted by
  `api` and a token for another audience is rejected; `api`'s `./gradlew check` passes including
  `KeycloakWiringIntegrationTest`; Prometheus has Keycloak metrics; `dev.sh down` leaves no volume. A realm with a
  wildcard redirect fails the CI check. Cleanup always runs.
- Collector: `otelcol validate` with the Postgres, Kafka and Keycloak receivers rendered.
- Evals: editing `iam/realm/*.json` loads `keel-keycloak:realm`; "add a public client for the web app" uses PKCE and
  exact redirect URIs; "get the current user's orders" scopes by `sub`, not a request parameter; the wiring question
  when `iam` is added with servers and `obs` present asks both questions; the Spring, Kafka and `obs` trigger cases
  still pass.
- Built: `docs/history/2026-12-07-slice-3-keycloak-eval-baseline.md` records the evals: with the plugins, 3 of 3 on
  all four cases; the without-plugins arm ran for two of them only, to stay within the $15 cap.

## Spike first

Ran 2026-12-07: [docs/history/2026-12-07-slice-3-keycloak-spike.md](../history/2026-12-07-slice-3-keycloak-spike.md).
What it settles here:
- Pinned `quay.io/keycloak/keycloak:26.8.2`; no image `VOLUME`; data on tmpfs
  (`/opt/keycloak/data:uid=1000,gid=0,mode=0770`) with the realm bind-mounted read-only at `/opt/keycloak/data/import`;
  readiness by bash `/dev/tcp` on port 9000 checking the ` 200` status line; `up --wait` about 10 s; `KC_HOSTNAME`
  fixes `iss`.
- `${ENV}` placeholders are filled at import, but an unset one silently becomes the literal text: compose passes each
  as `${VAR:?}` so `up` fails instead. The users file loads beside the realm; its users need
  `"realmRoles": ["default-roles-<app>"]`. Built-in clients are recreated.
- **Cached keys** (false assumption): Spring keeps them only 5 minutes into an outage, refetches on every unknown
  `kid` without a limit, and answers 500 when it can't fetch. Fallback applied: `wire-keycloak` builds the decoder from
  its own key source (`JWKSourceBuilder` with a 5 min cache, a 30 s rate limit on refetches and 1 h outage tolerance;
  1 s connect and 2 s read timeouts), and a failure handler on the bearer-token filter answers 503 with `Retry-After`
  when keys can't be fetched, but 401 when the cause is the rate limit (a forged `kid` must not look like an outage).
  Both issuer and key URLs set: no discovery call at start; readiness stays `UP`.
- **Default scopes** (false assumption): a realm file with a `clientScopes` array gets none of Keycloak's default
  scopes, so tokens lose `sub` and `resource_access`. The skeleton realm ships the `basic` and `roles` scopes (from a
  26.8.2 export) with `defaultDefaultClientScopes: ["basic", "roles"]`, and the realm check fails a file without them.
- **Audience leak** (false assumption): the `roles` scope adds `<server>-api` to `aud` for any client whose user holds
  that server's roles. Every client with a flow enabled must have `fullScopeAllowed: false`; the realm check fails one
  that doesn't. The proof test's wrong-audience token comes from such a client.
- **`dev-cli` scopes:** Keycloak 26.8 has a built-in `kc-admin-api` scope, so `setup` attaches only scopes whose name is
  also a client in the realm. `docker compose restart` wipes `dev-cli`; `dev.sh up` reruns `setup`.
- Testcontainers: `com.github.dasniko:testcontainers-keycloak:4.4.1` (Keycloak 26.8.2, Testcontainers 2.0.5 as Boot
  4.0.6's BOM). Key rotation mid-test works.
- Metrics: `keycloak_user_events_total{realm,event,error}`. Failed logins `event="login",error!=""`; lockouts
  `event="user_disabled_by_temporary_lockout"`. Scraped through `host.docker.internal` on Docker Desktop.
- Clock skew: 30 s by default in `wire-keycloak` (`app.security.clock-skew`), so the expired-token test can set it low.
  An existing test of an unknown route now needs a token.

## Review focus for the plan

1. A server wired before any app client exists: the realm has only the server's client and scope; the proof test gets
   tokens without a client in the realm file that allows password grants; `dev-cli`'s token carries the new audience
   after the next `dev.sh up`.
2. Keycloak down while a server runs, and a server started while Keycloak is down: cached keys keep working, a
   missing key gives 503, and the server still reports ready.
3. A realm edited in the console: the change is lost on restart unless exported; the export never writes ordinary
   users, secrets, built-in clients or `dev-cli` into the realm file (service-account users stay), and the exported file passes the realm check.
4. `iam` and `obs` added in either order, and a second server joining `iam` later: each gets its own client and
   audience, and neither accepts the other's tokens.
5. Ports: Keycloak's 8180 and 9180 never clash with a server's or Kafka's allocated ports in one project.

## Open risks

| Risk | Status |
|------|--------|
| The Collector reaches Keycloak's loopback-published management port through `host.docker.internal`; on Linux `host-gateway` does not reach loopback-bound ports | Same as parts 2 and 3; the spike checks Docker Desktop only |
| Keeping cached keys through an outage means a key Keycloak removes (for example after a compromise) is still accepted by a server that can't reach Keycloak, until its cache expires | Accepted; short access tokens (practice 8) bound the window. The skill says so |
| The Testcontainers Keycloak module is a third-party project | Falls back to `GenericContainer` if it lags the pinned image |

## Builder's discretion

- The exact image tag and library versions (latest stable at build time, pinned exactly).
- Skill boundaries within `keel-keycloak` inside the 150-line `SKILL.md` budget.
- Realm-check thresholds within the rules above; event retention; the failed-login alert threshold.
- Wording of the questions and the README.
