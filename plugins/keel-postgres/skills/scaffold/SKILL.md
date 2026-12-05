---
name: scaffold
description: Use when the user runs /keel-core:add-component to create a Postgres component in a Keel project.
disable-model-invocation: true
---

# Scaffold a Postgres component

`$ARGUMENTS` is the component's folder. When it is empty, run
`keel suggest-component --assets "${CLAUDE_PLUGIN_ROOT}/assets/component"` and use what it prints (`db` unless
that is taken). Call it `<folder>` below.

1. Confirm the project root has `.keel/project.json` and no `<folder>` file or folder.
2. Run:
   `keel add-component "<folder>" --plugin keel-postgres@keel --assets "${CLAUDE_PLUGIN_ROOT}/assets/component"`
3. Check the compose file: `(cd "<folder>" && docker compose config -q)` → no output, exit 0. Docker is optional
   here: when `docker` is not installed or not running, skip this step and say so in the checkpoint note.
4. Run `keel-specs check` from the project root → OK.
5. Commit: `git add -A && git commit -m "feat: add <folder> component"`.
6. `keel checkpoint --phase "product design" --step "<folder> added" --next "<next component or first feature>" --note "Scaffolded <folder>/ with keel-postgres; compose valid."`
7. Run alone (not from `/keel-core:add-component`): if `keel wiring candidates <folder>` lists partners, offer the
   wiring question as in `/keel-core:add-component`; otherwise stop.
