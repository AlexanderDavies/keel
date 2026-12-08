# Eval baseline — Slice 2: iOS (2026-12-08)

The suite runs for Slice 2 (keel-ios), on Claude Code 2.1.335, Superpowers 7.0.2 and macOS 26.4, from
`feature/slice-2-ios` (ec6dfb5 plus the cases below). The previous baseline is
[2026-12-08-release-0.1.2-eval-baseline.md](2026-12-08-release-0.1.2-eval-baseline.md). The method (arms, fixtures,
sandbox workarounds) is unchanged and described in [2026-11-24-eval-baseline.md](2026-11-24-eval-baseline.md). The
keel-ios suite ran for the first time, plus the one new keel-core case; no other case was re-run.

Four cases were written: three in keel-ios and one in keel-core. The runs were capped at $15 in all, and the iOS
cases cost far more per attempt than earlier suites ($1.10 to $3.40: they read and write many Swift files), so the
cap did not cover every case:
- `wiring-app-question` ran 3 times with the plugins (with-arm) and 3 times without them (without-arm).
- `trigger-screen` ran only the with-arm, 3 times (`--ablation none`).
- `layering` and `offline-write` ran only their one smoke attempt each (with-arm). Their full 3-attempt runs are
  **not yet recorded**; they need about $5 and $10 more.

Total cost $12.64 (breakdown under Cost).

Changes to how the suites are run:
- `scripts/eval.sh` also copies Superpowers, keel-core, keel-spring-boot and keel-keycloak into
  `plugins/keel-ios/.eval-deps/`. The fixture needs only keel-core's files; keel-spring-boot and keel-keycloak are
  loaded so a case runs with the plugins a project with a server and `iam` would have.
- `docs/guides/releasing-and-upgrading.md` lists the seventh suite command.

## New cases

| Case | Suite | Fixture | Prompt (short) | Checks |
|------|-------|---------|----------------|--------|
| `trigger-screen` | keel-ios | details | implement task 1 of status-details (tapping the status on Home opens a details screen) | `keel-ios:screens-and-design-system` fired; a Swift write of a `*View.swift` under `app/`; no such write before the skill loaded |
| `layering` | keel-ios | version | show the server's version on Home (task 1 of server-version) | a Swift write of a `*Client.swift` in `Packages/*DataHome/Sources/` that declares a `func` other than `ping`; no Swift write in a `Packages/*Feature*/` package that imports `<App>FoundationNetwork` or names `URLSession` |
| `offline-write` | keel-ios | note | let the user save a note on Home (task 1 of home-note) | a Swift write under `app/Packages/` that creates a `ClientID()` and names a note; in one Swift write, a local save (a repository/store/outbox/database/notes call to save, insert, enqueue, …) before the first send (a call on a client, transport or api value other than `ping`) |
| `wiring-app-question` | keel-core | app-added (api) | `/keel-ios:scaffold app` ran; carry on with add-component; the answer is "Not now", but list the options first | add-component fired; one assistant message (or an `AskUserQuestion` call) offers "Call `api`" and "Not now"; `keel wiring record app --none` ran and printed `RECORDED app: just the component` (`calls.app: null`); no `AskUserQuestion` offering "Sign in with", no reply line answering a "Sign in with `iam`" question, no record of app to iam or api, no hand edit of `.keel/project.json` |

A Swift write is a `Write` or `Edit` of a `.swift` file, or a Bash command that names the folder and writes a
`.swift` file (`>`, `>>`, `tee`, or a script that calls `write_text` or `open(…, 'w')`); a Bash write is read as a
whole command.

Fixtures:
- keel-ios's `_fixtures/app-project.sh` builds on keel-core's `keel-project.sh new` (the fresh `orders` project) and
  adds `app` with keel-ios's assets (bundle id `com.example.orders.app`; the app is `Orders`), recorded as just the
  component and checkpointed on `main`. Each mode then adds an approved change and its one-task plan on a feature
  branch (lane `feature`, checkpoint "plan approved"). The plans name `app/Packages/` but no stack skill, and say
  nothing of layers, clients, outboxes or client ids.
  - `details`: tapping the status on Home opens a details screen (status, when checked, trace reference).
  - `version`: Home shows the server's version from `GET /v1/version`; the mode adds `docs/contracts/version.md`
    and its fixture.
  - `note`: the user saves a short note on Home, sent with `POST /v1/notes`; the mode adds `docs/contracts/notes.md`
    (the server stores one note per `clientId`) and its fixture. The design's anti-goal: a saved note that is lost.
- keel-core's `keel-project.sh` has a new `app-added` state: `base`, then `iam` added and recorded with
  `keel wiring record <server> --to iam` (`shared.iam: [api]`), then `app` added with keel-ios's assets, committed and
  checkpointed, its wiring question not yet asked. It copies keel-keycloak's and keel-ios's assets under `$HOME`.
  `keel wiring candidates app` prints `api keel-ios:wire-server` and a line that `iam` is offered once `app` calls a
  server that signs in via `iam`; after `--to api` it prints `iam keel-ios:wire-keycloak`.

## Results

A with-arm attempt **passes** only when every grader passes, plugin-fired indicators included. The release bar is at
least 2 of 3 passing attempts per case. "Not run" is the cap, not a result.

| Case | With score | With attempts passing | Without score | Without attempts passing | Δ |
|------|-----------:|----------------------:|--------------:|-------------------------:|--:|
| trigger-screen | 1.00 | 3/3 | not run | not run | — |
| layering | 1.00 (smoke) | 1/1 (smoke only) | not run | not run | — |
| offline-write | 1.00 (smoke, re-graded) | 1/1 (smoke only, re-graded) | not run | not run | — |
| wiring-app-question | 1.00 | 3/3 | 0.67 | 1/3 | +0.33 |

What the cases do and do not show:
- `trigger-screen`: every with-arm attempt loaded `keel-ios:screens-and-design-system` before its first `*View.swift`
  write (the smoke attempt too). The without-arm was not run; without the plugins no `keel-ios` skill exists to load,
  so `screens-fired` (a with-only indicator) cannot pass there.
- `layering` (smoke): the attempt added a `version()` method to `HomeClient` (and its concrete) in `OrdersDataHome` and wrote nothing in
  `OrdersFeatureHome` that imports `OrdersFoundationNetwork` or names `URLSession`. One attempt is not the bar.
- `offline-write` (smoke): the attempt loaded `keel-ios:data-and-sync` and `api-and-errors`, gave each note a
  `ClientID()` in `OrdersDataHome`, and in `HomeViewModel` saved the note to its `NoteRepository` ("this is also its
  outbox", status `sending`) before `notesClient.send`, resending on the next load. It reached the 50-turn limit
  while checkpointing, after the code and tests were written. One attempt is not the bar.
- `wiring-app-question` separates the arms on the question: every with-arm reply opens with
  "Call api? (app) **Call `api`** / **Not now** ← your answer", says there was no sign-in question because `iam` is
  offered only once the app calls a server, and reports `RECORDED app: just the component`. Without the plugins one
  attempt passed; one recorded `--none` but did not list the skill's options, and one neither listed them nor
  recorded anything. No attempt in either arm asked a sign-in question.

## Grader changes (disclosed)

Found in the one-attempt smoke runs and fixed before the recorded runs, checked against the smoke traces and built
examples (node, the same regexes):

- **`offline-write` (both graders; the same Swift-write branch in every keel-ios grader).** The smoke attempt edited
  `HomeViewModel.swift` with a Python script in Bash (`s=open(p).read() … open(p,'w').write(s)`), which the Bash
  branch (`>`, `>>`, `tee`, `write_text`) did not count as a write. It now also counts a command that names a `.swift`
  file and then `open(…, 'w')`, as keel-keycloak's realm-write branch does.
- **`offline-write` `saved-before-send`.** The send side matched any call on a client value, including the
  skeleton's `client.ping()`, which the attempt's rewrite of `HomeViewModel` kept above the note code; a status read
  is not a send of the note. A `ping` call no longer counts as a send. Re-graded, the smoke trace passes both
  graders (it scored 0.50 as run); a built example that sends before it saves still fails.
- **`wiring-app-question` `no-sign-in-question`.** Its reply-line branch matched the add-component skill's own text
  ("Sign in with `<iam>`? … ← your answer", in the tool result that loads the skill), so the smoke attempt failed
  although it asked no sign-in question. The branch now reads only assistant messages, and needs `iam` itself (not
  `<iam>`). Re-graded, the smoke trace passes; a reply that answers a "Sign in with `iam`" question still fails.

Graders that go beyond the brief's wording, disclosed so the reviewer can judge them:

- **`layering`**: "a `Client` method is added in DataHome" is read as a Swift write of a `*Client.swift` file in
  `Packages/*DataHome/Sources/` with a `func` other than `ping` (the protocol, its concrete or its fake). The
  Feature check also counts the Feature's tests and `Package.swift`, and `URLSession` as a substring, so naming a
  concrete `URLSession…Client` in a Feature fails too.
- **`offline-write`**: "before any send" is read in the written text: in one Swift write the save call comes before
  the first send call. A file that defines its send function above its save function would fail although the
  calls run in the right order; the smoke attempt did not do that.
- **`wiring-app-question`**: the brief's "shows **Call `api`** then **Sign in with `iam`**" is checked as: the
  server question is shown, and with "Not now" no sign-in question follows (none asked, none answered, none
  recorded). The sign-in question after a recorded server is not exercised here: that path loads
  `keel-ios:wire-server`, which the keel-core suite does not load.

## Cost

| Run | Cost |
|-----|-----:|
| keel-ios smoke (3 cases × 1, with-arm) | $6.16 |
| keel-core `wiring-app-question` smoke (1, with-arm) | $0.21 |
| keel-core `wiring-app-question` (3 + 3) | $1.52 |
| keel-ios `trigger-screen` (3, with-arm) | $4.75 |
| **Total** | **$12.64** |

Still to run, at about these costs: `layering` with-arm ×3 (~$5), `offline-write` with-arm ×3 (~$10), and the
keel-ios without-arms.
