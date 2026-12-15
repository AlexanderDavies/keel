---
name: scaffold
description: Use when the user runs /keel-core:add-component to create the iOS app component in a Keel project.
disable-model-invocation: true
---

# Scaffold the iOS app

`$ARGUMENTS` is the component's folder. When it is empty, run
`keel suggest-component --assets "${CLAUDE_PLUGIN_ROOT}/assets/component"` and use what it prints (`app` unless
that is taken). Call it `<folder>` below.

1. Confirm the project root has `.keel/project.json` and no `<folder>` file or folder.
2. Ask for the bundle id with `AskUserQuestion`: option 1 is `<base_pkg>.<folder>` (`base_pkg` from
   `.keel/project.json`, for example `com.example.orders.app`), labelled "(Recommended)"; the user can pick "Other"
   and type one. It is a reverse-DNS identifier, two or more dot-separated parts, each starting with a letter and
   holding only letters, digits and `-` (`^[A-Za-z][A-Za-z0-9-]*(\.[A-Za-z][A-Za-z0-9-]*)+$`). It is hard to change
   after release, so the user confirms it. A bundle id the user already gave in this conversation is the answer: do
   not ask again. With no `AskUserQuestion` tool (a headless run), use the default and say so in the report.
3. Run:
   `keel add-component "<folder>" --plugin keel-ios@keel --assets "${CLAUDE_PLUGIN_ROOT}/assets/component" --value bundle_id=<bundle id>`
   It records the bundle id as `stacks.<folder>.bundle_id` in `.keel/project.json` and writes the app, its CI job,
   its `dev.sh` entry, its row in `docs/specs/product.md` and the ping contract in `docs/contracts/`. An
   `invalid bundle id` error means the id failed the rule in step 2: ask again. An error saying `AppName` would shadow
   a module (a project named `foundation`, `swift-ui`, `data`, …) wrote nothing: stop and tell the user that Keel cannot
   build an iOS app under that project name. A line
   ``KEPT <contract>: it specifies `GET /v1/ping`, so docs/contracts/ping.md was not written`` means the project
   already has its own ping contract: the app follows that one, so in the app's sources change the
   `docs/contracts/ping.md` references to `<contract>`, and tell the user in the report.
4. Run the gate in the background and read the result: `(cd "<folder>" && ./scripts/coverage.sh)` → its last line is
   `coverage <n>% (gate 90%)…`, exit 0. It needs Xcode 26.6, XcodeGen 2.45.4, SwiftLint 0.63.3 and the simulator
   runtime named in `<folder>/.test-simulator`; when one is missing it prints how to install it (the app's
   `README.md`, Tools). On a machine without Xcode (not macOS), skip this step and say so in the checkpoint note.
5. Run `keel-specs check` from the project root → OK.
6. Commit: `git add -A && git commit -m "feat: add <folder> component"`.
7. `keel checkpoint --phase "product design" --step "<folder> added" --next "<next component or first feature>" --note "Scaffolded <folder>/ with keel-ios (bundle id <bundle id>); gate green."`
8. Run alone (not from `/keel-core:add-component`): if `keel wiring candidates <folder>` lists partners, offer the
   wiring question as in `/keel-core:add-component`; otherwise stop.
