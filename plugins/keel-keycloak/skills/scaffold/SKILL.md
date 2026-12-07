---
name: scaffold
description: Use when the user runs /keel-core:add-component to create the Keycloak (identity) component in a Keel project.
disable-model-invocation: true
---

# Scaffold the Keycloak component

`$ARGUMENTS` is the component's folder. When it is empty, run
`keel suggest-component --assets "${CLAUDE_PLUGIN_ROOT}/assets/component"` and use what it prints (`iam` unless
that is taken). Call it `<folder>` below.

1. Confirm the project root has `.keel/project.json` and no `<folder>` file or folder.
2. Run:
   `keel add-component "<folder>" --plugin keel-keycloak@keel --assets "${CLAUDE_PLUGIN_ROOT}/assets/component"`
   It allocates the HTTP and management ports (8180, 9180, or the next free ones) and writes the compose file, the
   realm `realm/<app_name>-realm.json` (no clients yet), the test users file, `.env.example`, `lib/realm-check.py`,
   `lib/export-realm.sh` and the runbooks.
3. Check the realm: `(cd "<folder>" && python3 lib/realm-check.py realm <app_name>)` (`<app_name>` is `app_name` in
   `.keel/project.json`) → `realm ok: 0 clients`, exit 0.
4. Check the compose file: `(cd "<folder>" && docker compose --env-file .env.example config -q)` → no output, exit 0
   (`.env` is git-ignored and `../dev.sh up` creates it; `docker compose config -q` alone fails without it). Docker is
   optional here: when `docker` is not installed or not running, skip this step and say so in the checkpoint note.
5. Run `keel-specs check` from the project root → OK.
6. Commit: `git add -A && git commit -m "feat: add <folder> component"`.
7. `keel checkpoint --phase "product design" --step "<folder> added" --next "<next component or first feature>" --note "Scaffolded <folder>/ with keel-keycloak; realm check and compose valid."`
8. Run alone (not from `/keel-core:add-component`): if `keel wiring candidates <folder>` lists components, offer the
   wiring questions as in `/keel-core:add-component`; otherwise stop.
