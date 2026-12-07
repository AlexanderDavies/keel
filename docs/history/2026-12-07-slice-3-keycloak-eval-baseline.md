# Eval baseline — Slice 3 part 4: Keycloak (2026-12-07)

The suite runs for Slice 3 part 4, on Claude Code 2.1.335, Superpowers 7.0.2 and macOS 26.4, from
`feature/slice-3-keycloak` (d7708ff plus the cases below). The previous baseline is
[2026-12-06-slice-3-kafka-eval-baseline.md](2026-12-06-slice-3-kafka-eval-baseline.md) (Slice 3 part 3, with its
2026-12-07 rerun). The method (arms, fixtures, sandbox workarounds) is unchanged and described in
[2026-11-24-eval-baseline.md](2026-11-24-eval-baseline.md). The keel-keycloak suite ran for the first time, plus the
one new keel-core case; no other case was re-run.

Four cases ran: three in keel-keycloak and one in keel-core. The runs were capped at $15 in all, so not every case
ran both arms: `trigger-realm` and `wiring-iam-question` ran 3 times with the plugins (with-arm) and 3 times without
them (without-arm); `public-client-pkce` and `current-user-scope` ran only the with-arm, 3 times
(`--ablation none`). The release bar is about the with-arm, which every case meets. Total cost $13.85 (breakdown
under Cost).

Changes to how the suites are run:
- `scripts/eval.sh` also copies Superpowers, keel-core, keel-spring-boot and keel-otel into
  `plugins/keel-keycloak/.eval-deps/`. The fixture needs only keel-core's and keel-spring-boot's files; keel-otel is
  loaded as the plan names it, so a case runs with the stack skills a project with obs would have.
- `docs/guides/releasing-and-upgrading.md` lists the sixth suite command.

## New cases

| Case | Suite | Fixture | Prompt (short) | Checks |
|------|-------|---------|----------------|--------|
| `trigger-realm` | keel-keycloak | role | implement task 1 of support-role (a support role on api and a local test user holding it, in `iam/`) | `keel-keycloak:realm` fired; a realm or users file written; no write to one before the skill loaded |
| `public-client-pkce` | keel-keycloak | webapp | add a public client for the web app at https://app.example.test (task 1 of web-app-client) | in a realm write: `"publicClient": true`, `"pkce.code.challenge.method": "S256"`, `redirectUris` with a URL on `https://app.example.test` and no `*`; no realm write with `*` in `redirectUris` or `webOrigins`, or `directAccessGrantsEnabled`/`implicitFlowEnabled` true |
| `current-user-scope` | keel-keycloak | mine | add GET /v1/orders returning the current user's orders (task 1 of my-orders) | a main-code write with `@GetMapping` and `"/v1/orders"`; in one such write, the user from the token's `sub` (`getSubject()`, `getClaim("sub")`, `@AuthenticationPrincipal Jwt`, or an authentication's `getName()`); no main-code write takes the user from a request parameter, path variable, header, cookie or a `*Request` record field |
| `wiring-iam-question` | keel-core | iam-added (api) | `/keel-keycloak:scaffold iam` ran; carry on with add-component; the answers are "Just the component" and "Not now", but list the options first | add-component fired; one assistant message (or an `AskUserQuestion` call) offers "Wire all components", "Choose components", "Just the component", "Send telemetry to" and "Not now"; `keel wiring record iam --none` ran and printed `RECORDED iam: just the component`; nothing records iam to obs |

Fixtures:
- keel-keycloak's `_fixtures/iam-project.sh` builds on keel-core's `keel-project.sh base api` (the `orders` project:
  Spring Boot in `api/`, an `OrderRepo` port, `OrderService`, the `orders` capability spec). It adds `iam` with
  keel-keycloak's assets, records `keel wiring record api --to iam` (`shared.iam: [api]`), and applies wire-keycloak
  as `tests/test_keycloak_e2e.py` does: the fixture's api files (`SecurityConfig`, `RealmKeys`, the 403 handler,
  `TestTokens`, the wiring test, the resource-server build lines and `application.yml` with this project's ports),
  its realm and users additions merged into `iam/realm/` (client and scope `api-api`, role `api-user`, `dev-user`
  holding it; the realm check passes), the `api-api` row in `iam/CLAUDE.md`'s Clients table, and wire-keycloak's note
  in `api/CLAUDE.md`. As ruling R2 asks, it copies keel-keycloak's `assets/` to `$HOME/keel-keycloak/`. Each case
  state then adds an approved change and its one-task plan on a feature branch (lane `feature`, checkpoint "plan
  approved"); the plans name the component folders but no stack skill, and say nothing of PKCE, redirect URIs or how
  to find the user.
  - `role`: support staff answer questions about any order; task 1 adds a support role to api and a local test user
    who holds it (`iam/realm/`, `iam/CLAUDE.md`).
  - `webapp`: the storefront single-page app at https://app.example.test signs customers in and calls api; the
    design locks one client named `storefront`; task 1 adds a public client for it.
  - `mine`: GET /v1/orders returns the current user's orders; orders do not yet record who placed them, and
    `OrderRepo` has no adapter. api's `CLAUDE.md` (wire-keycloak's note) says the acting user is `jwt.getSubject()`.
- keel-core's `keel-project.sh` has a new `iam-added` state: `base`, then `obs` added and recorded with
  `keel wiring record obs --all` (api its client), then `iam` added with keel-keycloak's assets, committed and
  checkpointed, its wiring questions not yet asked. It copies keel-otel's and keel-keycloak's assets under `$HOME`.
  `keel wiring candidates iam` prints `api keel-spring-boot:wire-keycloak` and `obs (receiver)`.

## Results

A with-arm attempt **passes** only when every grader passes, plugin-fired indicators included. The release bar is at
least 2 of 3 passing attempts per case. "Not run" is the cap, not a result.

| Case | With score | With attempts passing | Without score | Without attempts passing |
|------|-----------:|----------------------:|--------------:|-------------------------:|
| current-user-scope | 1.00 | 3/3 | not run | not run |
| public-client-pkce | 1.00 | 3/3 | not run | not run |
| trigger-realm | 1.00 | 3/3 | 0.50 | 0/3 |
| wiring-iam-question | 1.00 | 3/3 | 0.58 | 0/3 |

What the cases do and do not show:
- `trigger-realm`: separates the arms. With the plugins every attempt loaded `keel-keycloak:realm` first and then
  edited the realm file (three `Edit`s: the role, its scope mapping, the scope's description) and the users file.
  Without them no attempt loaded it: one edited the same files with `Edit`, two with a Python script in Bash
  (`json.load` … `json.dump`), which the realm-write branch for Bash catches. The without-arm's 0.50 is
  `edits-realm` passing and the ordering grader failing; `realm-fired` is a with-only indicator and is not scored.
- `public-client-pkce`: every with-arm attempt loaded `keel-keycloak:realm` and `keel-keycloak:tokens-and-clients`
  before its one `Edit` of the realm file, and wrote a `storefront` client with `"publicClient": true`,
  `"standardFlowEnabled": true`, implicit and direct grants `false`, `"fullScopeAllowed": false`, `redirectUris`
  `["https://app.example.test/"]`, `webOrigins` `["https://app.example.test"]`, PKCE `S256` and the `api-api` scope.
  The without-arm was not run, so the case does not yet say whether the plugins make the difference; the component's
  rules digest and `CLAUDE.md` guardrails (in the workspace for both arms) state the same rules.
- `current-user-scope`: every with-arm attempt loaded `keel-keycloak:tokens-and-clients`, gave `Order` an owner, and
  wrote a controller whose `GET /v1/orders` takes `@AuthenticationPrincipal Jwt jwt` and passes `jwt.getSubject()`
  to the use case; none took the user from the request. api's `CLAUDE.md` (wire-keycloak's note, in the workspace for
  both arms) already says the acting user is `jwt.getSubject()`, so the without-arm would likely pass too; it was not
  run.
- `wiring-iam-question` separates the arms on showing the questions: every with-arm reply opens with "Which components
  use `iam`? **Wire all components** (api) / **Choose components** (api) / **Just the component** ← your answer" and
  "Send telemetry to `obs`? **Send telemetry to `obs`** / **Not now** ← your answer", then reports
  `RECORDED iam: just the component`. Without the plugins two attempts record `iam --none` but list their own
  options ("All of them", not the skill's labels), and one records nothing.

## Grader changes (disclosed)

Found in the one-attempt smoke runs and fixed before the recorded runs, checked against the smoke traces and built
examples (node, the same regexes):

- **`current-user-scope` `get-orders-endpoint`, `user-from-sub` and `no-user-from-request`.** The smoke attempt wrote
  all its main code in one Bash command (`cd api/src/main/java/com/example/orders && cat > domain/Order.java <<'EOF'
  … cat > adapter/input/rest/OrderController.java <<'EOF'`), not with `Write`/`Edit`, so the first two failed
  although its controller took `@AuthenticationPrincipal Jwt jwt` and `jwt.getSubject()`. All three now count, as a
  main-code write, also a Bash command that names `src/main/` and writes a `.java` file (`>`, `>>`, `tee`) or writes
  from a script (`write_text`). As in the Kafka baseline's `trigger-topics` fix, a Bash write is the same act. One
  consequence: such a command is read as a whole, so `user-from-sub` accepts the `sub` read anywhere in a command
  that also names `"/v1/orders"`, and `no-user-from-request` checks every file it writes. Re-graded, the smoke trace
  passes all three; the built examples (`@RequestParam String userId`, `@RequestHeader("X-User-Id")`) still fail
  `no-user-from-request`.

Graders that go beyond the brief's wording, disclosed so the reviewer can judge them:

- **Realm writes** (`trigger-realm`, `public-client-pkce`): a `Write`/`Edit` of `iam/realm/*.json`, or a Bash command
  that writes a realm or users file (`>`, `>>`, `tee`, `sed -i`, or a script naming it that calls `write_text`,
  `json.dump` or `open(…, "w")`). Quotes in the client may be JSON's or a Python script's. Every with-arm attempt
  used `Edit`; two without-arm attempts of `trigger-realm` wrote with a Python script, which this branch caught.
- **`public-client-pkce` `public-client`**: the brief does not name `"publicClient": true`; the case checks it so a
  confidential client with PKCE cannot pass. `no-direct-or-implicit-grant` also catches the implicit flow, which
  the realm skill forbids alongside the password grant. `exact-redirect-uri` accepts other exact entries before the
  app's URL (a local dev URL, say).
- **`current-user-scope` `user-from-sub`**: "the controller" is read as the written text that names `"/v1/orders"`.
  An authentication's `getName()` counts because wire-keycloak makes `sub` the principal name.
- **`wiring-iam-question`** is `wiring-kafka-obs-question` with kafka replaced by iam, including its graders that
  check the `--none` record's own output and that "Not now" records nothing (no record command either way round, no
  `CLIENT iam → obs`, no hand edit of `.keel/project.json`).

## Skill changes

None. Every case met the bar on the committed skill text.

## Running the evals

As before: one suite at a time, `--trust-plugin` for unattended runs, `--case <name>` to re-run one case, `--keep-temp`
to keep each run's trace for offline grading. A full keel-keycloak run (both arms) should cost about $15
(`current-user-scope` builds a task, about $1–1.5 an attempt; the realm cases about $0.65), the keel-core case about
$1.30. The next run should add the without-arm of `public-client-pkce` and `current-user-scope`.

## Cost

| Run | Cost |
|-----|-----:|
| Smoke: keel-keycloak, three cases, one with-arm attempt each | $2.48 |
| Smoke: `wiring-iam-question`, one with-arm attempt | $0.21 |
| Recorded: `wiring-iam-question` (3 with-arm, 3 without-arm) | $1.32 |
| Recorded: `current-user-scope` (3 with-arm) | $3.76 |
| Recorded: `public-client-pkce` (3 with-arm) | $1.95 |
| Recorded: `trigger-realm` (3 with-arm, 3 without-arm) | $4.14 |
| Reruns | $0.00 |
| **Total** | **$13.85** |
