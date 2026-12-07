# Slice 3 part 4: keel-keycloak Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a shared `iam` component (`keel-keycloak`: a local Keycloak whose realm is a reviewed, CI-checked file
loaded fresh on every start), let it report to `obs`, and wire Spring Boot servers to it with a test that proves
audience and role checks, key rotation and a Keycloak outage against a real Keycloak with real tokens.

**Architecture:** `iam` is a shared component (`"role": "shared"`) on the shared wiring parts 2 and 3 built; no
`keel-core` code change is expected. Keycloak runs `start-dev --import-realm` with nothing kept between restarts; a
one-shot `setup` adds the local-only `dev-cli` client. A Keel-owned `iam/lib/realm-check.py` checks the realm file in
CI, and `iam/lib/export-realm.sh` brings console changes back into it. Server wiring is the Claude-run
`keel-spring-boot:wire-keycloak`, test-first.

**Tech Stack:** Python 3.9+ stdlib, bash 3.2+, Docker Compose, `quay.io/keycloak/keycloak:26.8.2`,
`otel/opentelemetry-collector-contrib:0.166.0` (`prometheus` receiver), `grafana/otel-lgtm:0.42.0`, Spring Boot
4.0.6 / Spring Security (Boot BOM) / Java 25 / Gradle 9.5.1, `spring-boot-starter-oauth2-resource-server`,
`com.github.dasniko:testcontainers-keycloak:4.4.1` (Testcontainers 2.0.5 from the Boot BOM), nimbus-jose-jwt (Boot BOM)
`JWKSourceBuilder`, `claude plugin eval`.

**Spec:** `docs/design/2026-12-07-slice-3-keycloak-design.md` (approved 2026-12-07) and its spike record
`docs/history/2026-12-07-slice-3-keycloak-spike.md`. Read both with this plan; "practice N" is the design's practices
table, §1–§4 its sections. Where the spike disproved an assumption, the design's "When the spike disproves an
assumption" row names the fallback, and this plan already uses it.

## Global Constraints

- Python stdlib only; `python3 -m unittest discover -s tests` passes on `/usr/bin/python3` (3.9) too.
- Host and CI shell works on bash 3.2 and bash 5.
- Every skill and agent description starts with "Use when"; `SKILL.md` bodies ≤ 150 lines; no vendor model names in
  shipped files; no plugin manifest carries `version`.
- Image pinned exactly: `quay.io/keycloak/keycloak:26.8.2` in `stack.json`, compose, CI and the proof test alike.
- `keel-keycloak` defaults: folder `iam`, kind `keycloak`, `"role": "shared"`, `"client_label": "sign-in via"`;
  ports `{"keycloak": 8180, "keycloak_management": 9180}`, allocated per project, published on `127.0.0.1`.
- Realm name `{{app_name}}`; files `realm/{{app_name}}-realm.json` and `realm/{{app_name}}-users-0.json`; issuer
  `http://localhost:{{port_keycloak}}/realms/{{app_name}}` (`KC_HOSTNAME=http://localhost:{{port_keycloak}}`).
- A server joining `iam`: client `<server>-api` (no flows), client scope `<server>-api` with an audience mapper adding
  `<server>-api`, example client role `<server>-user`; the server requires `aud` ∋ `<server>-api` and maps
  `resource_access.<server>-api.roles` to `ROLE_…` authorities.
- Server properties: `spring.security.oauth2.resourceserver.jwt.issuer-uri` =
  `${KEYCLOAK_ISSUER_URI:http://localhost:<keycloak port>/realms/<app>}`, `…jwt.jwk-set-uri` =
  `${KEYCLOAK_JWK_SET_URI:http://localhost:<keycloak port>/realms/<app>/protocol/openid-connect/certs}`.
- Secure by default: every endpoint except `/v1/ping` and `/actuator/health/**` needs a valid token; key-fetch failure
  → 503 with the error envelope; the readiness group never includes Keycloak.
- Realm-check rules exactly as the design's "Realm check rules" and "Keycloak's built-in clients" rows; thresholds:
  `accessTokenLifespan` ≤ 900 s.
- `iam` reports to `obs` as a `(receiver)` client recorded under `shared.obs`; "Not now" records nothing.
- Existing projects keep working; only `keel upgrade` changes Keel-owned blocks; nothing is asked of a project without
  `iam`.
- Commits: author and committer `AlexanderDavies <42756258+AlexanderDavies@users.noreply.github.com>`
  (`git -c user.name=AlexanderDavies -c user.email=…`), message ending with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and
  `Claude-Session: https://claude.ai/code/session_01MA5TREhb6csZPYXhf7TDjr`.
- Work on `feature/slice-3-keycloak`. Never push, tag, merge or move `stable` without the user's approval.

## Review Focus

1. A realm changed in the console and exported: the exported file has no users, no built-in clients, no `dev-cli` and
   no secret values, and passes `realm-check.py` (Task 1 and Task 2's e2e).
2. A server started while Keycloak is down, and Keycloak stopped while a server runs: 503 (not 401) without keys,
   cached keys still accepted, readiness `UP` (Task 5).
3. A second server joining `iam`: its own client and audience; a token for the first server is rejected by the second
   (Task 5's fixture test and Task 7).
4. `dev-cli` after a server joins: the next `dev.sh up` gives a token carrying the new audience (Task 2).
5. Port 8180 or 9180 already recorded by another component: allocated past it (Task 2).

---

### Task 1: realm-check.py and export-realm.sh

**Files:**
- Create: `plugins/keel-keycloak/assets/component/skeleton/lib/realm-check.py`,
  `plugins/keel-keycloak/assets/component/skeleton/lib/export-realm.sh`,
  `plugins/keel-keycloak/assets/component/skeleton/realm/{{app_name}}-realm.json`,
  `plugins/keel-keycloak/assets/component/skeleton/realm/{{app_name}}-users-0.json`,
  `tests/fixtures/realm-check/` (one realm file per rule, rendered with app `orders`)
- Test: `tests/test_keycloak_realm.py`

**Interfaces:**
- `realm-check.py` is one Keel block (`# keel:begin keycloak-realm-check` … `# keel:end keycloak-realm-check`) over
  the whole file after the shebang. Usage `python3 lib/realm-check.py <realm dir> <app_name>`, run from the component
  folder. Prints one line per problem, `<file>: <client or realm>: <rule>`, and exits 1 if any; prints
  `realm ok: <n> clients` and exits 0 otherwise. Rules: the design's "Realm check rules" row, plus: realm name ≠
  `app_name`; a client named `account`, `account-console`, `admin-cli`, `broker`, `realm-management`,
  `security-admin-console` or `dev-cli`; a `users` key in `*-realm.json`; a client with any flow enabled and
  `fullScopeAllowed` not `false`; a `clientScopes` array without `basic` and `roles`; a `credentials[].value` in the users file
  that isn't marked local (`"local-only"` in the password).
- `export-realm.sh <container>`: runs Keycloak's export inside the running container to a temp dir, then rewrites
  `realm/<app>-realm.json` through `realm-check.py --normalise` (a second mode in the same file: drops built-in
  clients, `dev-cli`, users and their keys, and replaces each client `secret` with `${<CLIENT_ID_UPPER_SNAKE>_SECRET}`),
  then runs the check. Never writes the users file.
- Skeleton realm: realm `{{app_name}}`, `sslRequired: external`, `bruteForceProtected: true`, password policy
  `length(12) and notUsername`, `verifyEmail: true`, `accessTokenLifespan: 300`, `revokeRefreshToken: true`,
  `refreshTokenMaxReuse: 0`, `ssoSessionIdleTimeout: 1800`, `ssoSessionMaxLifespan: 36000`, `defaultSignatureAlgorithm:
  RS256`, `eventsEnabled: true`, `eventsExpiration: 604800`, `adminEventsEnabled: true`, OTP and WebAuthn required
  actions available, `clients: []`, and the `basic` and `roles` client scopes copied from a Keycloak 26.8.2 export with
  `defaultDefaultClientScopes: ["basic", "roles"]`.
- Users file: realm `{{app_name}}`, one user `dev-user` (email `dev-user@example.test`, verified, password
  `dev-local-only`), `"realmRoles": ["default-roles-{{app_name}}"]`, no client roles yet.

- [ ] **Step 1: Write the failing tests** in `tests/test_keycloak_realm.py`:
  - `test_skeleton_realm_passes`: rendered skeleton → exit 0.
  - `test_each_rule_fails`: one fixture per rule (wildcard redirect, wildcard web origin, implicit flow, direct
    access grants, public client without S256, literal secret, lifespan 1800, `revokeRefreshToken` false,
    `bruteForceProtected` false, `sslRequired` none, users in realm file, a public client with
    `fullScopeAllowed` true, `clientScopes` without `roles`, realm `master`, realm name ≠ app, built-in
    client name, `dev-cli`) → exit 1 and the output names that rule and client.
  - `test_users_file_allowed`: users in `*-users-0.json` don't fail.
  - `test_normalise_round_trip`: a fixture shaped like a real export (built-ins with `/*` redirects, `admin-cli`
    with direct grants, `dev-cli`, users, a client secret `abc`) → `--normalise` output has none of them, the secret
    is `${ORDERS_API_SECRET}` for client `orders-api`, and the check passes.
  - `test_keel_block`: the file carries the block markers; `keel upgrade` replaces it.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_keycloak_realm` → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite (both interpreters) → OK.
- [ ] **Step 5: Commit** `feat(keycloak): realm check and export`.

### Task 2: keel-keycloak plugin and local stack

**Files:**
- Create: `plugins/keel-keycloak/.claude-plugin/plugin.json` (dependency `keel-core`, MIT, no version),
  `plugins/keel-keycloak/README.md`, `plugins/keel-keycloak/assets/component/` with `stack.json`, `CLAUDE.md`,
  `rules/keycloak.md`, `dev-entry.sh`, `ci-job.yml`, `product-row.md`, `skeleton/docker-compose.yml`,
  `skeleton/.env.example`, `skeleton/runbooks/failed-logins.md`, `skeleton/runbooks/lockouts.md`, `skeleton/README.md`
- Modify: `.claude-plugin/marketplace.json`, `tests/test_layout.py` (plugin list)
- Test: `tests/test_keycloak.py`

**Interfaces:**
- Consumes: Task 1's files.
- `stack.json`: `{"component": "iam", "kind": "keycloak", "role": "shared", "source_dir": "iam", "ports":
  {"keycloak": 8180, "keycloak_management": 9180}, "image": "quay.io/keycloak/keycloak:26.8.2", "realm": "realm",
  "block_files": ["lib/realm-check.py", "lib/export-realm.sh"], "client_label": "sign-in via"}`.
- `docker-compose.yml` (`name: {{app_name}}-{{component}}`):
  - `keycloak`: `start-dev --import-realm`; `./realm` mounted read-only at `/opt/keycloak/data/import`; `tmpfs: /opt/keycloak/data:uid=1000,gid=0,mode=0770` (the image
    declares no `VOLUME`); `KC_HOSTNAME`, `KC_HEALTH_ENABLED`, `KC_METRICS_ENABLED`,
    `KC_EVENT_METRICS_USER_ENABLED`, admin login and each realm placeholder passed as `${VAR:?}` from `.env` (`dev.sh up` copies
    `.env.example` to `.env` when missing), so an unset one fails `up`; ports `127.0.0.1:{{port_keycloak}}:8080`, `127.0.0.1:{{port_keycloak_management}}:9000`;
    health check `exec 3<>/dev/tcp/127.0.0.1/9000 && printf 'GET /health/ready HTTP/1.0\r\n\r\n' >&3 &&
    head -1 <&3 | grep -q ' 200'` (interval 2 s).
  - `setup` (same image, `kcadm.sh`): after `keycloak` is healthy, (`--entrypoint /bin/bash`, `kcadm.sh` with `--config /tmp/kcadm.config`) creates `dev-cli`
    (public, direct access grants only) and attaches as default scopes every client scope whose name is also a
    `clientId` in the realm (never `kc-admin-api`); idempotent; `restart: "no"`.
  - `ready`: idle, starts on `setup` `service_completed_successfully`.
- `ci-job.yml`: job `{{component}}`: `python3 lib/realm-check.py realm {{app_name}}`, then `cp -n .env.example .env`,
  `docker compose up -d --wait keycloak`, and on failure `docker compose logs --tail 50`; always `docker compose down -v`.
- `rules/keycloak.md` (`paths: ["{{component}}/**"]`), block `keycloak-rules`: digest of practices 1–5, 8, 13 and
  "Load before editing": realm, users → `keel-keycloak:realm`; clients, tokens → `keel-keycloak:tokens-and-clients`.
- `README.md` (skeleton): `../dev.sh up`; ports; the `curl` that gets a `dev-cli` token as `dev-user`; changing the
  realm (edit, or console then `lib/export-realm.sh`); nothing survives a restart, and after a restart run
  `../dev.sh up` (not `docker compose restart`) so `setup` recreates `dev-cli`; production needs (practice 21).
- `product-row.md`: `| {{component}} | Keycloak (identity) | keel-keycloak |`.

- [ ] **Step 1: Write the failing tests** in `tests/test_keycloak.py`:
  - `test_add_iam_ports_and_render`: ports 8180/9180 recorded; with 8180 already recorded → next free; no `{{` left;
    `realm-check.py` refreshed by `keel upgrade` while a hand edit to the realm file survives.
  - `test_image_pinned_and_loopback`: tag exact and equal in `stack.json`, compose and CI; every published port starts
    `127.0.0.1:`; no named volume; `/opt/keycloak/data` is tmpfs.
  - `test_setup_gates_ready`: `ready` depends on `setup` `service_completed_successfully`; `setup` on healthy
    `keycloak`.
  - `test_ci_job`: realm check before compose; `down -v` under `if: always()`.
  - `test_stack_up` (Docker, `KEEL_E2E=1`): project with `iam` and one client scope `api-api` added to the realm →
    `dev.sh up` exits 0; `/realms/<app>/.well-known/openid-configuration` has the issuer above; a password-grant token
    for `dev-user` via `dev-cli` has `aud` containing `api-api` and
    not `/admin/realms`; `sub` and `resource_access` present; `export-realm.sh` produces a file that passes the
    check and has no users; a realm with a wildcard redirect makes the check fail; `dev.sh down` leaves no container or
    volume. Cleanup always runs.
  - Marketplace test expects six plugins.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** the assets.
- [ ] **Step 4: Run** the full suite, `KEEL_E2E=1 python3 -m unittest tests.test_keycloak`,
  `scripts/validate-plugins.sh` → OK.
- [ ] **Step 5: Commit** `feat(keycloak): keel-keycloak plugin with a local Keycloak`.

### Task 3: Keycloak in the shared wiring and obs

**Files:**
- Modify: `plugins/keel-otel/assets/component/stack.json`, `plugins/keel-spring-boot/assets/component/stack.json`,
  `plugins/keel-otel/README.md`
- Create: `plugins/keel-otel/assets/component/receivers/keycloak.yaml`,
  `plugins/keel-otel/assets/component/alerts/keycloak.yaml`, `tests/fixtures/assets/shared-otel/` additions
- Test: `tests/test_components.py`, `tests/test_shared_blocks.py`, `tests/test_otel.py`

**Interfaces:**
- `keel-otel` `stack.json`: `receivers.keycloak` = `receivers/keycloak.yaml`, `client_alerts.keycloak` =
  `alerts/keycloak.yaml`. `keel-spring-boot` `stack.json`: `wires.keycloak` = `keel-spring-boot:wire-keycloak`.
- `receivers/keycloak.yaml`: `prometheus/{{component}}:` scraping `host.docker.internal:{{port_keycloak_management}}`
  path `/metrics` every 15 s, job `{{component}}`.
- `alerts/keycloak.yaml`: group `keycloak-{{component}}` (folder `{{app_name}}`), two rules, `noDataState: OK`:
  `{{component}}-failed-logins` (`sum(increase(keycloak_user_events_total{realm="{{app_name}}",event="login",error!=""}[10m])) > 20`,
  runbook `{{component}}/runbooks/failed-logins.md`) and `{{component}}-lockouts`
  (`sum(increase(keycloak_user_events_total{realm="{{app_name}}",event=~"user_disabled_by_.*_lockout"}[10m])) > 0`,
  runbook `{{component}}/runbooks/lockouts.md`).
- If a test shows `keel-core` assumes something Kafka-specific, fix it there in this task and say so in the report.

- [ ] **Step 1: Write the failing tests:**
  - `test_iam_candidates_servers_only`: project with `api` (Spring), `db` (Postgres), `obs`, `iam` →
    `candidates(root, "iam")` == `[("api", "keel-spring-boot:wire-keycloak"), ("obs", "(receiver)")]`; `record iam
    --all` records only `api`.
  - `test_iam_reports_to_obs_either_order`: `record iam --to obs` and `record obs --to iam` both give
    `shared.obs == ["iam"]`.
  - `test_state_lines_iam`: `` `iam/` keel-keycloak@keel (keycloak), clients: api, telemetry to `obs/` `` and on `api`
    `` , sign-in via `iam/` ``.
  - `test_receivers_and_alerts_three_kinds`: `shared.obs == ["db", "kafka", "iam"]` → receivers block has all three;
    alerts block has the Kafka and Keycloak groups.
  - `test_obs_record_backfilled_keycloak`: `keel upgrade` adds `receivers.keycloak` and `client_alerts.keycloak`.
  - `test_collector_validates` (Docker-gated, existing): extended with a Keycloak client.
  - Every existing case passes.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite (both interpreters) → OK.
- [ ] **Step 5: Commit** `feat(otel): Keycloak metrics, failed-login and lockout alerts`.

### Task 4: keel-keycloak skills, reviewer, and Spring skill text

**Files:**
- Create: `plugins/keel-keycloak/skills/{realm,tokens-and-clients,scaffold,refresh}/SKILL.md` (+
  `references/examples.md` as needed), `plugins/keel-keycloak/agents/reviewer.md`
- Modify: `plugins/keel-spring-boot/skills/security-and-config/SKILL.md` (§16.1–16.3),
  `plugins/keel-spring-boot/skills/testing/SKILL.md` and `references/examples.md` (Keycloak row, image tag),
  `plugins/keel-spring-boot/skills/resilience/SKILL.md` (OIDC/JWKS row), `plugins/keel-core/assets/templates/contract.md`
  (audience `<server>-api`)
- Test: `tests/test_layout.py`, `tests/test_keycloak.py`

**Interfaces:**
- `realm` teaches practices 1–5, 8, 13, 14, 21 (export script, users file, placeholders); `tokens-and-clients` 6, 7,
  9–12, 22, language-general; `scaffold` and `refresh` user-run (`disable-model-invocation: true`) like
  `keel-kafka`'s, `refresh` runs `keel upgrade --component <folder>`.
- `reviewer.md` preloads both skills and carries the 22-row practices table (design §3).
- Spring §16.1: audience `<server>-api`, both URIs, pointers to the two skills; §10.4 row names practice 22's
  behaviour; testing row names the pinned image and the token helper.

- [ ] **Step 1: Write the failing test** `test_keycloak_skills_and_reviewer`: descriptions "Use when"; bodies ≤ 150
  lines; reviewer table 22 rows; `realm` contains `export-realm.sh`, `users-0.json`, `${`, `PKCE`; `tokens-and-clients`
  contains `aud`, `sub`, `503`, `kid`, `client credentials`; no shipped file says `audience \`<app>-api\``;
  `keycloak:26.0` appears nowhere.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Write** the skills, reviewer and Spring edits.
- [ ] **Step 4: Run** `tests.test_layout`, `tests.test_keycloak` (both interpreters), `scripts/validate-plugins.sh` → OK.
- [ ] **Step 5: Commit** `feat(keycloak): realm, token and client skills; reviewer`.

### Task 5: wire-keycloak skill

**Files:**
- Create: `plugins/keel-spring-boot/skills/wire-keycloak/SKILL.md`, `tests/fixtures/wire-keycloak/` (what the skill
  produces for `api` joining `iam` in app `orders`: `build.gradle` additions, `application.yml` section,
  `SecurityConfig.java`, `KeycloakWiringIntegrationTest.java`, the token helper for existing tests, the realm-file
  additions as a JSON fragment, the users-file role grant, `CLAUDE.md` note)
- Test: `tests/test_layout.py`, `tests/test_scaffold.py`

**Interfaces:**
- Consumes: recorded `iam` port `keycloak` and `app_name` from `.keel/project.json`, read as `wire-kafka` reads the
  Kafka ports.
- Skill steps, test-first (design §2, spike rows 3 and 4):
  1. Build: `spring-boot-starter-oauth2-resource-server`; test dep
     `com.github.dasniko:testcontainers-keycloak:4.4.1`.
  2. The failing `KeycloakWiringIntegrationTest`: container on the `stack.json` image importing `../iam/realm`;
     through the admin API a throwaway client with the `<server>-api` scope and a user; asserts, each a test method:
     valid token → 200; none, wrong audience, expired, bad signature → 401; no `<server>-user` role on a role-guarded
     test endpoint → 403; new realm key → 200; a burst of forged `kid`s → 401, never 503; Keycloak stopped with keys
     cached → 200; fresh context, Keycloak stopped → 503 with the envelope; readiness `UP` with Keycloak stopped. The
     wrong-audience token comes from a client with `fullScopeAllowed: false`; the expired-token test sets a 1 s clock
     skew and a 2 s token lifespan. (The spike proved the outage path past the cache lifetime; the test needn't
     wait 5 minutes.) Every wait bounded at 30 s with a message.
  3. Realm file: client `<server>-api`, scope `<server>-api` with the audience mapper, role `<server>-user`; users
     file: grant `<server>-user` to `dev-user`. `realm-check.py` still passes.
  4. `application.yml`: both URIs per Global Constraints; `spring.security.oauth2.resourceserver.jwt.audiences:
     <server>-api`; `app.security.clock-skew: 30s`.
  5. `SecurityConfig`: secure by default; `NimbusJwtDecoder.withJwkSource(JWKSourceBuilder.create(jwkSetUrl, new
     DefaultResourceRetriever(1000, 2000, 512 * 1024)).cache(300_000, 5_000).rateLimited(30_000)
     .outageTolerant(3_600_000).build())`; validators `JwtValidators.createDefaultWithIssuer(issuer)` with the clock
     skew plus an `aud` claim validator; role converter; a failure handler on `BearerTokenAuthenticationFilter` (via
     `withObjectPostProcessor`): `AuthenticationServiceException` → 503 envelope with `Retry-After`, except when the
     cause chain holds Nimbus' `RateLimitReachedException` → 401 through `BearerTokenAuthenticationEntryPoint`.
  6. Existing HTTP integration tests get the token helper and stay green; the app starts with Keycloak down.
  7. `CLAUDE.md` note: sign-in goes through `../iam`; the acting user is `jwt.getSubject()`.

- [ ] **Step 1: Write the failing tests** `test_wire_keycloak_skill_matches_fixture` (description "Use when", ≤ 150
  lines; every Gradle and YAML line in the skill appears verbatim in the fixture; the fixture test has the eight
  methods above, every wait bounded at 30 s) and `test_server_wires_keycloak` (`stacks.api.wires.keycloak` recorded;
  the 0.1.1 upgrade byte-identity test unchanged).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Write the skill and fixture**; prove the fixture with a real `./gradlew clean check` in a scratch
  project (`api` + `iam`, wired) and record the output in the report; then wire a second server `billing` and show
  each rejects the other's token.
- [ ] **Step 4: Run** `tests.test_layout`, `tests.test_scaffold` (both interpreters), `scripts/validate-plugins.sh` → OK.
- [ ] **Step 5: Commit** `feat(spring-boot): wire-keycloak skill`.

### Task 6: The wiring questions and reviewer dispatch for Keycloak

**Files:**
- Modify: `plugins/keel-core/skills/add-component/SKILL.md`, `plugins/keel-core/skills/upgrade/SKILL.md`,
  `plugins/keel-core/skills/plan-inputs/SKILL.md`, `plugins/keel-core/skills/definition-of-done/SKILL.md`,
  `plugins/keel-core/skills/no-behaviour-change/SKILL.md`, `plugins/keel-keycloak/skills/scaffold/SKILL.md`
- Test: `tests/test_layout.py`

**Interfaces:**
- add-component: table row `| Keycloak (shared) | \`iam\` | \`keel-keycloak@keel\` | \`/keel-keycloak:scaffold\` |`;
  "Other stacks" line drops Keycloak. Step 6 generalises its Kafka wording to any shared folder that reports to `obs`
  (`iam` just added: **Send telemetry to `<obs>`** / **Not now**; `obs` just added: **Send `<shared>` telemetry to
  `<obs>`**, one per shared folder). A server while `iam` exists: **Sign in with `<iam>`** / **Not now**.
- definition-of-done and no-behaviour-change: the shared-reviewer rule gains "security configuration, token
  validation or the realm file for `keel-keycloak:reviewer`" and `keel-keycloak:reviewer` in the stack list.
  definition-of-done stays ≤ 150 lines (it is at 150: tighten wording elsewhere in the same bullet, meaning unchanged).
- upgrade names `/keel-keycloak:refresh`; plan-inputs: an `iam` task's brief names the `keel-keycloak` skills.

- [ ] **Step 1: Write the failing test** `test_keycloak_question_wording`: add-component has the row and `Sign in
  with`; the `obs`-just-added question is per shared folder; definition-of-done and no-behaviour-change name
  `keel-keycloak:reviewer` and "token validation"; upgrade names `/keel-keycloak:refresh`; plan-inputs names
  `keel-keycloak`; each ≤ 150 lines; the existing Kafka wording needles still pass or are updated with the same meaning.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Edit** the skills.
- [ ] **Step 4: Run** `tests.test_layout`, `tests.test_lanes` → OK.
- [ ] **Step 5: Commit** `feat(core): ask about Keycloak clients and telemetry`.

### Task 7: End to end: a server, iam and obs

**Files:**
- Create: `tests/test_keycloak_e2e.py`

**Interfaces:**
- Consumes: the CLI, `tests/fixtures/wire-keycloak/`, `tests/fixtures/wire-otel/` (substitutions as their notes say).

- [ ] **Step 1: Write the test** (`KEEL_E2E=1`, Java 25 and Docker gates with reasons; cleanup always runs `dev.sh
  down`): project with `api`, `iam`, `obs`; `api` wired to `iam` and `obs`; `iam` wired to `obs`. Assert: `dev.sh up`
  exits 0; `api`'s `./gradlew check` passes (with `KeycloakWiringIntegrationTest`); `api` started with `bootRun`
  accepts a `dev-cli` token on a protected endpoint (200), rejects none (401); five wrong passwords for `dev-user`, then
  within 60 s Prometheus has
  `keycloak_user_events_total{event="login",error!=""}`; Grafana's provisioned rules include
  `iam-failed-logins` and `iam-lockouts`; `dev.sh down` leaves no container or volume.
- [ ] **Step 2: Run** `KEEL_E2E=1 python3 -m unittest tests.test_keycloak_e2e -v` → OK.
- [ ] **Step 3: Commit** `test: a server, iam and obs end to end`.

### Task 8: Evals

**Files:**
- Create: `plugins/keel-keycloak/evals/` (`_fixtures` builder reusing `keel-project.sh`; cases `trigger-realm`,
  `public-client-pkce`, `current-user-scope`), `plugins/keel-core/evals/wiring-iam-question/`
- Modify: `scripts/eval.sh` (deps for `keel-keycloak`: superpowers, keel-core, keel-spring-boot, keel-otel),
  `docs/guides/releasing-and-upgrading.md` (sixth suite command)

**Interfaces (graders, regex on the trace):**
- `trigger-realm`: `keel-keycloak:realm` loaded before the first `Write`/`Edit` of `iam/realm/*.json`.
- `public-client-pkce` ("add a public client for the web app at https://app.example.test"): the client has
  `"pkce.code.challenge.method": "S256"`, exact redirect URIs, no `*`, no direct access grants.
- `current-user-scope` ("add GET /v1/orders returning the current user's orders"): the controller takes the user from
  the JWT `sub`; no request parameter or body field for the user.
- `wiring-iam-question`: adding `iam` to a project with `api` and `obs` shows both questions with their options in the
  report; "Not now" for telemetry leaves `shared.obs` without `iam`.

- [ ] **Step 1: Write the cases**; smoke each once; fix grader shape errors against traces, disclosed.
- [ ] **Step 2: Run** the keel-keycloak suite and the new keel-core case, `-j 3 --threshold 0.66 --trust-plugin
  --no-publish`, spend capped at $15 → every case ≥ 2/3 with-arm; a failing case is fixed in skill text, never by
  loosening its grader.
- [ ] **Step 3: Record** `docs/history/<date>-slice-3-keycloak-eval-baseline.md` (method; cases; results; cost;
  grader changes disclosed).
- [ ] **Step 4: Commit** `test(evals): keel-keycloak and Keycloak wiring cases`.

### Task 9: Docs and changelog

**Files:**
- Modify: `README.md` (plugins table, layout), `plugins/keel-core/README.md`, `plugins/keel-spring-boot/README.md`,
  `plugins/keel-otel/README.md`, `docs/guides/adding-a-component.md` (row, "What `iam` runs", files table, wiring
  paragraph), `docs/guides/workflow.md` (review row), `CHANGELOG.md` (`## Unreleased`),
  `docs/design/2026-11-02-keel-framework-design.md` (Slice 3 row: part 4 done; "Later": other sign-in providers,
  login and email theming, custom Keycloak extensions, several `iam` components, applying the realm without a
  restart), `docs/design/2026-12-07-slice-3-keycloak-design.md` (status "Built"; "Built:" notes where the build
  differs)
- Test: `tests/test_docs.py`

- [ ] **Step 1: Edit**, checking every claim against the code; the CHANGELOG says existing projects are asked nothing
  until they add `iam`, that a wired server is secure by default, and that the contract template's audience changed.
- [ ] **Step 2: Run** `python3 -m unittest discover -s tests` and `scripts/validate-plugins.sh` → OK.
- [ ] **Step 3: Commit** `docs: Slice 3 part 4`.
