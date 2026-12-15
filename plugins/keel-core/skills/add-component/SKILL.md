---
name: add-component
description: Use when a Keel product design calls for a component such as the Spring Boot server or the Postgres database that the project does not have yet.
---

# Add a component

| Stack | Default folder | Stack plugin | Scaffold skill |
|-------|----------------|--------------|----------------|
| Spring Boot | `server` | `keel-spring-boot@keel` | `/keel-spring-boot:scaffold` |
| Postgres | `db` | `keel-postgres@keel` | `/keel-postgres:scaffold` |
| OTel (shared) | `obs` | `keel-otel@keel` | `/keel-otel:scaffold` |
| Kafka (shared) | `kafka` | `keel-kafka@keel` | `/keel-kafka:scaffold` |
| Keycloak (shared) | `iam` | `keel-keycloak@keel` | `/keel-keycloak:scaffold` |
| iOS app | `app` | `keel-ios@keel` | `/keel-ios:scaffold` |

Other stacks arrive as Keel adds their plugins; if the user asks for one that
isn't in the table, say it isn't available yet rather than improvising a layout.

A project can hold several components of one stack (two databases, two servers), each in its own folder.

0. Run `keel state`. If it reports `Keel blocks out of date`, the project's Keel files are older than this Keel and a
   new component may not run with them (an older `dev.sh` cannot start `iam`). Ask with `AskUserQuestion`:
   **Upgrade first (Recommended)**: load `keel-core:upgrade`, follow it (`/keel-core:upgrade`) and come back here once it is committed; or
   **Add without upgrading**, and if they choose that, say in the report that `./dev.sh up` may fail until
   `/keel-core:upgrade`.
1. Confirm the component is in `docs/specs/product.md` (add it there first if not — product design owns that).
2. Run `keel enable-plugin <plugin id>`. This writes it into `.claude/settings.json`.
3. Ask the user to run `/reload-plugins` so the stack plugin's skills, agents and hooks load. Wait for confirmation.
4. Pick the folder. Run `keel suggest-component --plugin <plugin id>`. It prints the default folder, or
   `<default>-2`, `<default>-3`, … when that one is taken; an `ERROR` means the plugin is not installed or loaded, so
   go back to step 3. Ask with `AskUserQuestion`: option 1 is the suggestion, labelled "(Recommended)"; the user can
   pick "Other" and type a name. A name is one lowercase segment (`a-z`, digits, single `-`), not `docs`, `scripts`,
   `specs`, `.keel`, `.claude` or `.github`, and not already in use.
5. Ask the user to run the stack's scaffold skill from the table with the folder: `/<stack>:scaffold <folder>` (it is
   user-run because it writes many files). It runs `keel add-component` with the plugin's assets, runs the
   component's gate, then commits the component and checkpoints. If it refuses the folder, re-run
   `keel suggest-component --plugin <plugin id>` and ask again.
6. Ask about the wiring. Run `keel wiring candidates <folder>`; each line is `<partner> <wire-skill>`, and the skill
   is `(receiver)` for infrastructure the Collector scrapes. For a non-shared folder its one-to-one candidates come
   first, then any shared folder it could send to. `candidates` marks no shared folder: a partner is shared when
   `.keel/project.json` `stacks.<partner>.role` is `"shared"`. With no output, go to step 7 and record `--none`.
   - An app (`stacks.<folder>.role` is `"app"`; not a one-to-one wiring, so no **Just the component** / **Wire to**):
     ask with `AskUserQuestion` one option **Call `<server>`** per candidate line (`keel-ios:wire-server`; at most 3,
     with more the user types the folder) plus **Not now**. Record the answer with `keel wiring record <app> --to <server>`
     (`CALLS <app> → <server>`; commit `"feat: call <server> from <app>"`), load `keel-ios:wire-server` on this branch, run
     its gates and commit it as its own commit (`"feat: wire <app> to <server>"`). **Not now** is
     `keel wiring record <app> --none`, and no sign-in question follows. When `candidates` lists no server (empty, or only the
     line explaining `<iam>` is offered later, which is not a candidate), ask nothing; no candidate server: record
     `keel wiring record <app> --none`, no sign-in question. Then re-run `keel wiring candidates <app>`: only if it now
     lists `<iam>` (`keel-ios:wire-keycloak`) ask **Sign in with `<iam>`** / **Not now**; a line that merely explains
     `<iam>` is offered later is not a candidate.
     The sign-in question is not in the same `AskUserQuestion` call as the server question: it is only offered once the
     server is recorded. Yes is `keel wiring record <app> --to <iam>`, commit
     `"feat: sign in <app> with <iam>"`, then load `keel-ios:wire-keycloak`, run its gates and commit it as its own
     commit (`"feat: wire <app> to <iam>"`).
   - One-to-one candidates: ask with `AskUserQuestion` one option **Just the component** plus one
     **Wire to <partner>** per candidate. It takes at most 4 options, so offer at most 3 partners; with more
     candidates, list them and let the user type the folder.
   - A shared folder just added (obs, kafka or iam). Its own clients are the `candidates` that are not shared folders; a
     shared folder among them is another shared component that reports to obs (kafka, iam). Three cases:
     own clients only: the first question below; own clients and shared folders: one `AskUserQuestion` call with
     the first question and the questions (one per shared folder); `candidates` lists only other shared folders (no
     own clients): only those questions (one per shared folder), nothing else to record. The first question names and offers only the own clients: **Wire all components** (name
     them), **Choose components** (`multiSelect`, at most 4 clients; with more, the user types the folders in
     Other), **Just the component**. The second, for kafka or iam just added: **Send telemetry to `<obs>`** / **Not now**;
     for obs just added, one per shared folder among its candidates: **Send `<shared>` telemetry to `<obs>`** /
     **Not now**. Either way yes is `keel wiring record <shared> --to <obs>` (the same record in both orders); "Not now"
     records nothing, no CLI call.
   - Any other component (not an app: see the app bullet) while a shared folder exists: a question with **Send telemetry to `<obs>`** (obs) or
     **Connect to `<kafka>`** (a server joining kafka) or **Sign in with `<iam>`** (a server joining iam) and **Not now**. Put it in the same `AskUserQuestion` call
     as the one-to-one question, as two objects in `questions`. A shared partner is any
     `stacks.<partner>.role == "shared"` in `.keel/project.json`. State the option labels as written here; use
     `client_label` only as what `keel state` shows. With two shared folders, one question per shared partner the
     folder can join, in the same call.
     **Not now** records nothing for the shared half (send it later with `keel wiring record <c> --to <shared>`); the
     one-to-one half follows its own answer: `--none` for Just the component, the wire skill for Wire to <partner>.
     Do the one-to-one wiring and its commit first, then the shared record and its commit.
   - Answers the user gave in this conversation: do not ask those again; take them and record them (step 7). Ask every
     question they did not answer. With no `AskUserQuestion` tool (a headless run), record nothing for an unanswered
     question and say so in the report. A wiring described only in `docs/specs/product.md` is not an answer.
7. Record the answer. Your reply that reports it opens with every question from step 6 as it would have been put:
   the question, then all its option labels as written in step 6 (each partner or client named), the answer marked.
   Do this even when no `AskUserQuestion` was shown or the user answered up front, so they can check the options:
   ```
   Which components use `<shared>`? **Wire all components** (<clients>) / **Choose components** (<clients>) /
     **Just the component** ← your answer
   Send telemetry to `<obs>`? (kafka or iam just added) **Send telemetry to `<obs>`** / **Not now** ← your answer
   Send `<shared>` telemetry to `<obs>`? (obs just added; one per shared folder) **Send `<shared>` telemetry to `<obs>`** / **Not now**
   Call <server>? (app) **Call <server>** (one per candidate) / **Not now** ← your answer
   Sign in with <iam>? (app; only if offered after the server is recorded) **Sign in with <iam>** / **Not now** ← your answer
   ```
   Then what was recorded and committed.
   - `keel wiring record <folder> --none` prints `RECORDED <folder>: just the component`; commit the record
     (`git add -A && git commit -m "chore: <folder> is just the component for now"`); then the shared half, if one
     was asked.
   - `keel wiring record <folder> --to <partner>` prints `WIRED <db> → <server>`; then load the wire skill that
     `keel wiring candidates` printed for that partner and follow it now, on this same branch (it edits the server's
     build, configuration and integration tests), run the gates it names, commit the wiring as its own commit
     (`git add -A && git commit -m "feat: wire <db> to <server>"`), and
     `keel checkpoint --phase "product design" --step "<db> wired to <server>" --next "<next component or first feature>" --note "<what the wire skill changed>; gates green."`
   - Shared: `keel wiring record <shared> --all` (`--all` records only the own clients, never kafka or iam under obs),
     `--to <client>` (one per chosen client; `keel wiring record <client> --to <shared>` does the same; between two
     shared folders `record <a> --to <b>` finds the owner in either order, so kafka and iam are recorded under obs) or
     `--none`. It prints `CLIENT <c> → <shared>` per client, and `updated
     obs/collector.yaml: …` when the generated receivers change, or `missing file <path>` when a file it rewrites is
     gone: report that line to the user. `--none` on a shared folder that already has clients, or a Postgres whose
     `roles.monitor` is not recorded, prints `ERROR …`: report it, do not retry (`keel upgrade` fills it in).
   - `--none` is committed as above. Otherwise commit the record
     (`git add -A && git commit -m "feat: send telemetry from <clients> to <obs>"`; for kafka
     `"feat: connect <clients> to <kafka>"`, for iam `"feat: sign in <clients> with <iam>"`). For each
     chosen client whose skill is not `(receiver)`, load that wire skill, run its gates and commit it as its own
     commit. Receivers need nothing more: the record's commit covers them. Order: one-to-one wiring first, then each shared record, each wire skill its own commit (a server joining
     kafka loads `keel-spring-boot:wire-kafka`, joining iam `keel-spring-boot:wire-keycloak`). Then checkpoint as the one-to-one path does:
     `keel checkpoint --phase "product design" --step "<shared> wired to <clients>" --next "<next component or first feature>" --note "<what changed>; gates green."`
8. Apps left behind. A server or `iam` that arrives after an app is not offered to it by the steps above. Once every
   wiring of the component just added is recorded and committed, and only when the component just added is a server or
   `<iam>`, run `keel wiring candidates <app>` for each app (each folder whose `stacks.<folder>.role` is `"app"`,
   other than one just asked in step 6). Ask only about the component just added, as in the app bullet of step 6
   (server first, then sign-in, never in one call): **Call `<server>`** / **Not now** if the candidates list the new
   server; **Sign in with `<iam>`** / **Not now** if the new folder is `<iam>` and the candidates list it, or if the
   app has just answered **Call** and the candidates now list `<iam>`. Record, wire, commit and report as in step 7. A
   server or `<iam>` added earlier, that the app answered **Not now**, is not asked again (the user wires it later
   with `keel wiring record`). A database, telemetry or Kafka added asks no app anything.
