---
name: wire-keycloak
description: Use when wiring a Spring Boot component to the shared Keycloak (keel-keycloak) component in a Keel project, so its endpoints take sign-in tokens from it.
---

# Wire a Spring Boot server to Keycloak

`<server>` is the Spring Boot folder and `<iam>` the keel-keycloak folder (usually `iam`). `keel wiring record
<server> --to <iam>` (or the shared record from `/keel-core:add-component`) has already run; if `keel state` does not
show `<server>/` with "sign-in via `<iam>/`", run it first. An ordinary reviewed change, test-first, on the current
branch. The rules behind it: `keel-spring-boot:security-and-config` §16 and `keel-keycloak:tokens-and-clients`.

Read the facts from `.keel/project.json`, never guess them:

| Fact | Where | Example |
|------|-------|---------|
| `<server>` | the folder: the client and audience `<server>-api`, the role `<server>-user` | `api` |
| `<app>` | `app_name`: the realm and its files `<app>-realm.json`, `<app>-users-0.json` | `orders` |
| `<keycloak port>` | `ports.<iam>.keycloak` | `8180` |
| `<image>` | `stacks.<iam>.image` | `quay.io/keycloak/keycloak:26.8.2` |
| `<pkg>`, `<AppName>` | `base_pkg`, `AppName` | `com.example.orders`, `Orders` |

If `ports.<iam>` is absent, stop and report that `<iam>` was not added through `keel add-component`: never invent its
port. A worked example (`api` wired to `iam`, app `orders`) is in Keel's `tests/fixtures/wire-keycloak/`. Substitute
its literals: `api` (in `api-api`, `api-user`, `api-other`), `orders` (the realm, its files, `default-roles-orders`),
`8180`, the package, `OrdersApplication`, and `iam` in every `../iam`, the Gradle lines below included.

## 1. Build (`build.gradle`)

In `dependencies` (versions from the Boot BOM; the Keycloak module is built for the same Testcontainers):
```groovy
    // Sign-in (keel-spring-boot:wire-keycloak): tokens from ../iam checked locally on every request.
    implementation 'org.springframework.boot:spring-boot-starter-oauth2-resource-server'
    testImplementation 'com.github.dasniko:testcontainers-keycloak:4.4.1'
```

## 2. Red: the token helper and the wiring test

`src/integrationTest/java/<pkg path>/TestTokens.java`, as the fixture: `keycloak()` is a new `KeycloakContainer` on
`<image>` copying `../<iam>/realm/<app>-realm.json` and `<app>-users-0.json` into `/opt/keycloak/data/import/`;
`shared()` starts one for the ordinary tests (never stopped) with a test-only `test-cli` client; `register(registry,
keycloak)` sets both URIs; `tokenFor("dev-user")` is a real password-grant token (`dev-local-only`, from the users
file); `client(...)` makes test clients through the admin API (password grant, `setFullScopeAllowed(false)`, scopes
`basic`, `roles` and, when asked, `<server>-api`); `user(...)` makes users with the default roles and any given ones.

`KeycloakWiringIntegrationTest.java` (`@SpringBootTest(RANDOM_PORT)`, its own container started in a static block,
`app.security.clock-skew=1s`, ordered; each outage test calls an idempotent `stopKeycloak()` and uses a token taken
in the static block, so none relies on another). A nested `@RestController` it `@Import`s answers `GET
/v1/wiring-probe` with `jwt.getSubject()` under `@PreAuthorize("hasRole('<server>-user')")`. One method each:

- a user with only the default roles (they carry `<server>-user`, as after a sign-up) → 200 with the caller's `sub`;
  no token → 401 envelope `UNAUTHORIZED`, `WWW-Authenticate: Bearer`; `/.well-known/oauth-protected-resource` with no
  token → 200, `authorization_servers` the issuer, `tls_client_certificate_bound_access_tokens` false;
- a client without the `<server>-api` scope (`fullScopeAllowed: false`: `roles` can't add the audience), a flipped
  signature character, or a token fetched via `127.0.0.1` (valid signature, the wrong `iss`) → 401;
- a client with `"access.token.lifespan"` `2`: 200 at once, then 401 once expired;
- a user without the default roles, holding only a test-only role `<server>-other` (mapped into the `<server>-api`
  scope: Keycloak adds a server's audience only for a user with one of its roles) → 403 envelope `FORBIDDEN`;
- a new realm key (`components().add`: `"rsa-generated"`, `"org.keycloak.keys.KeyProvider"`, priority `500`) → its
  `kid` gets 200 (at once, or once the 30 s rate-limit window opens); ten forged `kid`s → each 401, never 503;
- Keycloak stopped (`KEYCLOAK.stop()`): a token signed with a cached key → 200, main readiness `UP`;
- a fresh context (`SpringApplicationBuilder(<AppName>Application.class)`, `--server.port=0`, the stopped URIs) starts;
  4 probe requests (past the rate limit) → each 503, `Retry-After: 30`, `DEPENDENCY_UNAVAILABLE`; its readiness 200.

Every wait is a 250 ms poll bounded at `Duration.ofSeconds(30)`, failing with `Missing after 30 s: ` and what was
missing; each `HttpClient` has 30 s connect and request timeouts. Run `./gradlew integrationTest` in `<server>`:
it fails (no decoder, no 403 or 503 mapping). Keep the output.

## 3. The realm (`../<iam>/realm/`)

Merge the fixture's `iam/realm-additions.json` into `<app>-realm.json`: append the client `<server>-api` to `clients`
(public, every flow off, `fullScopeAllowed` false: it only receives tokens, so it has no secret to export) and the
scope `<server>-api` to `clientScopes` (an `oidc-audience-mapper` with `included.client.audience` `<server>-api`,
access token only); add the role `<server>-user` under `roles.client.<server>-api`, `clientScopeMappings`
`"<server>-api": [{"clientScope": "<server>-api", "roles": ["<server>-user"]}]`, and `"<server>-api":
["<server>-user"]` to `composites.client` of `default-roles-<app>` in `roles.realm`, so every user (signed up or in
the users file, which stays unchanged) can call the server. Keep `basic` and `roles` in `clientScopes`. Then `python3
lib/realm-check.py realm <app>` in `../<iam>` → `realm ok`, add a row to `../<iam>/CLAUDE.md`'s Clients table
(`<server>-api` | server | none: only receives tokens | `<server>-api`), and `../dev.sh down && ../dev.sh up` if it
was running: `setup` gives `dev-cli` the new scope.

## 4. `application.yml`

Under `spring:` (after `threads:`), and `app.security` at the end. Nothing joins the readiness group.
```yaml
  # Sign-in (../iam, keel-keycloak): tokens are checked locally against the realm's published keys.
  # Both URLs are set, so the app makes no discovery call at startup and starts with Keycloak down.
  security:
    oauth2:
      resourceserver:
        jwt:
          issuer-uri: ${KEYCLOAK_ISSUER_URI:http://localhost:8180/realms/orders}
          jwk-set-uri: ${KEYCLOAK_JWK_SET_URI:http://localhost:8180/realms/orders/protocol/openid-connect/certs}
          audiences: api-api
app:
  security:
    clock-skew: 30s             # allowed on exp and nbf (Spring's default is 60 s)
```

## 5. `SecurityConfig` and the 403

`<pkg>/common/config/SecurityConfig.java` (`@EnableMethodSecurity`, `app.security` bound to a record):

- One `SecurityFilterChain`: `/v1/ping`, `/actuator/health` and `/actuator/health/**` `permitAll()`,
  `anyRequest().authenticated()`; CSRF off and sessions `STATELESS` (bearer tokens only). Spring also serves
  `/.well-known/oauth-protected-resource` open (RFC 9728): `protectedResourceMetadata` sets `authorizationServer`
  (the issuer) and `tlsClientCertificateBoundAccessTokens(false)` (its default claims certificate-bound tokens).
- Its own decoder (Boot's drops keys 5 min into an outage, refetches every unknown `kid`), nothing fetched at start:
  `NimbusJwtDecoder.withJwkSource(JWKSourceBuilder.create(url, keys).cache(300_000, 5_000).rateLimited(30_000)
  .outageTolerant(RealmKeys.OUTAGE_TOLERANCE_MS).build())`, refresh-ahead by default. `RealmKeys.java` (a bean,
  `RealmKeysTest.java` moves a `Clock`) fetches via `new DefaultResourceRetriever(1000, 2000, 512 * 1024)`; keys are
  `usable()` while the last fetch whose body parses as a `JWKSet` (not just any 200) is within `OUTAGE_TOLERANCE_MS =
  3_600_000`. Validators (Boot's own no longer apply): `JwtValidators.createDefaultWithIssuer(issuer)`,
  `JwtTimestampValidator(clockSkew)`, `aud` ∋ audience.
- Roles: `resource_access.<server>-api.roles` → `ROLE_<role>`, principal `sub`; no other client's roles. 401 and 403
  write the envelope after `BearerTokenAuthenticationEntryPoint` / `BearerTokenAccessDeniedHandler` set the status and
  `WWW-Authenticate`; the message never says which check failed.
- A failure handler on `BearerTokenAuthenticationFilter`, set through `oauth2ResourceServer(o ->
  o.withObjectPostProcessor(...))`: an `AuthenticationServiceException` (keys could not be fetched) → 503,
  `Retry-After: 30`, `DEPENDENCY_UNAVAILABLE`; only while keys are `usable()` does one whose cause chain holds Nimbus'
  `RateLimitReachedException` (an unknown, likely forged `kid`) get 401. Without the handler Spring answers 500.

`GlobalExceptionHandler.java` gains `@ExceptionHandler(AccessDeniedException.class)` → 403 `FORBIDDEN`: otherwise its
catch-all turns a `@PreAuthorize` denial into a 500. Green: the wiring test passes.

## 6. Existing tests stay green

Every HTTP integration test gets `@DynamicPropertySource` → `TestTokens.register(registry, TestTokens.shared())` (in
`IntegrationTestBase.java` if any) and a token on each protected call: in the scaffold, `PingIntegrationTest.java`'s
unknown route, `.headers(h -> h.setBearerAuth(TestTokens.tokenFor("dev-user")))`.

## 7. Check, notes and commit

- `./gradlew check` in `<server>` → `BUILD SUCCESSFUL` (Java 25, Docker; `spotlessApply` if `spotlessCheck` fails).
- Add to the `## Project notes` section of `<server>/CLAUDE.md` (outside the `keel:` markers), as the fixture: sign-in
  goes through `../<iam>`; the audience, role and authority names; the acting user is `jwt.getSubject()`, never an
  email, username or request field; the local URL and its two variables; 503 when keys can't be had; `TestTokens`;
  the open addresses (ping, health, the metadata page). Where a spec lists what is open, add the metadata page there.
- `keel-specs check` → OK. Commit as the caller says (`/keel-core:add-component`: `feat: wire <server> to <iam>`). A
  second server repeats this under its own name (client, scope, role, audience); each rejects the other's tokens.

## Red flags

| Thought | Reality |
|---------|---------|
| "Boot's decoder is enough with `issuer-uri`" | It drops keys 5 minutes into an outage and makes Keycloak a per-request dependency on unknown `kid`s |
| "A key-fetch failure is a bad token: 401" | 503: the token may be fine, and a 401 tells clients to sign in again |
| "Give the test client full scope, it's simpler" | Then `roles` adds the audience anyway and the wrong-audience test proves nothing |
| "Open the path or stub the decoder so a test passes" | Tests send real tokens from `TestTokens` |
| "Add Keycloak to readiness" | An outage would pull every instance while cached keys still work |
