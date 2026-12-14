# Slice 2 acceptance — sample project

Run on 2026-12-14 in `~/Workspace/keel-sample` (made with Slice 1, upgraded during the run), on the local branch
`acceptance/slice-2-ios` from `main`, with Keel loaded from this repository at `bb5c819` through
`--plugin-dir` for keel-core, keel-spring-boot, keel-keycloak and keel-ios; Xcode 26.6, iPhone 17 / iOS 26.5
simulator, Docker 29.5.2. The sample has no remote: nothing was pushed or merged.

**How it was driven.** The user could not type, so the controller session drove one resumed headless session
(`claude -p --resume`, permission mode auto) and gave the user's answers as messages: approvals, the wiring
answers (up front, which add-component supports), and the slash commands the user would run
(`/keel-keycloak:scaffold iam`, `/keel-ios:scaffold app`). Three consequences: no `AskUserQuestion` was shown (the
reports listed each question with its options and the answer, as step 7 requires); `/reload-plugins` was a no-op
because `--plugin-dir` had already loaded every plugin; product answers (the username in the token, keeping the
30-minute idle limit) were the controller's calls on the user's behalf. Results were checked from the repository
(git, `.keel/project.json`, `keel state`, `keel gate`, evidence files, the realm, the session transcripts) and the
token proof was re-run by the controller.

Claude cost for the session: $33.45, plus a $0.24 loading probe.

## Results

| Check | Result | Evidence |
|---|---|---|
| Product design revised for sign-in and an app | Pass | `ce84d7f`; authentication left the non-goals, component map lists `iam` and `app`, approval asked before commit |
| Add `iam` (enable → scaffold → wire) | Pass, with finding A3 | `22a02c2`; `3107f95` `feat: sign in server with iam`, `839791b` wire; server gate 47 tests incl. 12 against real Keycloak |
| Add `app`, `/keel-ios:scaffold app` | Pass, with finding A4 | `fc2acd7`; default bundle id `com.example.sample.app` recorded in `stacks.app.bundle_id`; gate 152 tests, 99.1% |
| App questions in order: **Call `server`**, then **Sign in with `iam`** | Pass | `7b90e55` call record, `cc3395a` wire-server, `59c9ec9` sign-in record, `be10bdc` wire-keycloak, each its own commit; `project.json` `calls.app = server`, `shared.iam = [server, app]` |
| `keel state` | Pass | `app/ … calls server/, sign-in via iam/`; `server/ … called by app/, sign-in via iam/`; `iam/ … clients: server, app` |
| Realm client from the bundle id | Pass | `app-ios`: public, standard flow only, PKCE S256, redirect and post-logout `com.example.sample.app:/oauth2redirect`, default scopes include `server-api` |
| `dev.sh up` prints the app's run instructions | Pass | dev-hint printed after the containers: `cd app && xcodegen generate && open Sample.xcodeproj` |
| Full slice: Home shows "Signed in as `<username>`" from a new protected `GET /v1/me` | Pass, with findings A1, A2 | Feature lane; brainstorming → change-spec → writing-plans + plan-inputs → subagent-driven with `keel-spring-boot:implementer` ×3 and `keel-ios:implementer` ×3; spec, Spring Boot, iOS and Keycloak reviewers; code/spec/stack `approve` at `86ad02a`; archived `361aafb`; `keel gate` OK |
| Protected endpoint → 200 with the app's token (token audience; final review Important 2) | Pass | Controller re-ran `KEEL_IOS_SIGNIN_TESTS=1 scripts/coverage.sh` with `./dev.sh up` and `bootRun`: `/v1/me` without a token 401; `SignInTests/testSignIn_devUser_homeLoadsFromTheServer` passed (hosted page as `dev-user`, "Signed in as dev-user" from `/v1/me`, sign-out); 218 passed, 0 failed, 0 skipped; coverage 98.9% |
| Quick change: Sign out asks first | Pass | Lane `small-change` confirmed; identity spec scenarios edited with the change; `4fbd56d` on `small-change/confirm-sign-out`; code/spec/stack `approve`; `keel gate` OK; live sign-in test covers cancel and confirm |
| Spec review before approval; nothing merged without evidence | Pass | Approval asked for the design and the slice spec; both branches left unmerged for the user |

## Findings

Fixed after the run, test-first (`d0fdb15`):

- **A1 — wire-keycloak sends public calls with the token.** After `keel-ios:wire-keycloak`, Home's
  `GET /v1/ping` went out on the authorized transport, so a Keycloak outage (refresh fails) hid the server status.
  The sample's reviewers caught it (fixed there in `7e918ab`). Now the wired composition root sends ping on the plain
  transport, and the skill, its examples, `auth-and-security`, `api-and-errors` and the reviewer teach that a call
  that needs no sign-in never takes `AuthorizedTransport`; a later client with calls that need sign-in takes both
  transports and picks one per call.
- **A2 — sign-in with Keycloak down looks like a cancel.** The hosted page showed a browser error; closing it read as
  `AuthError.cancelled`. Now `CheckedIdentityProvider` asks for the issuer's discovery document (5 s, plain
  transport) before opening the page; with no answer, sign-in shows the app's error and can be retried.

Smaller, fixed on 2026-12-15 (A6 and A7 as the user chose):

- **A3 — `./dev.sh up` failed after adding `iam` in a project made before 0.1.2** (`iam/.env` missing) until
  `/keel-core:upgrade`. Claude named the cause and the fix. add-component could suggest the upgrade before
  scaffolding when `keel state` reports Keel blocks out of date. **Fixed:** add-component's new step 0 runs
  `keel state` and, when Keel blocks are out of date, asks **Upgrade first (Recommended)** / **Add without upgrading**.
- **A4 — `project_files` added `docs/contracts/ping.md` beside the project's own `slice0-ping.md`.** Claude removed the
  duplicate and pointed the app's tests at the project's contract. The scaffold should skip its ping contract when one
  for `GET /v1/ping` exists, or say so. **Fixed:** a stack's `project_file_endpoints` names the endpoint a project
  file specifies; `keel add-component` skips it when another contract in that folder (not its `README.md`) names the
  endpoint, and prints `KEPT <contract>: …`. The iOS scaffold then points the app's references at that contract.
- **A5 — a reviewer ran `./gradlew --stop`,** which stops every Gradle daemon on the machine. The stack agents should
  not stop daemons. **Fixed:** every Keel agent has a "Shared machine" section: never stop or kill what it did not
  start (`./gradlew --stop`, `pkill`, other containers, `xcrun simctl shutdown all`); report it instead.
- **A6 — Spring publishes `/.well-known/oauth-protected-resource`** without a token, and it claims certificate-bound
  tokens. Not covered by the platform spec; check what `keel-spring-boot:wire-keycloak` should configure.
  **Fixed:** the page stays open (RFC 9728) and now names the realm as its authorization server and claims no
  certificate binding (`protectedResourceMetadata`); the wiring test asserts both, and the skill has the project list
  it with ping and health as the open addresses.
- **A7 — the realm's 30-minute SSO idle limit is short for a phone app.** Kept for now; a mobile client may want a
  longer client session or offline tokens. **Fixed:** `keel-ios:wire-keycloak` asks **Sign in again after 30 minutes
  idle** (the default) or **Stay signed in** (offline access, 30 days idle, revoked at sign-out), with the realm and app
  changes in `references/session-length.md`. That realm shape was checked against Keycloak 26.8.2 with the app's
  flow: refresh token `typ` `Offline`, 2592000 s idle, versus `Refresh`, 1800 s, without the scope.

By design, noted: the live sign-in test is the only proof of the token path and neither the gate nor CI runs it
(ruling R7); the sample's username-in-token mapper is a product exception the slice's spec records.
