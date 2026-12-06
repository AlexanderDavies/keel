---
name: scaffold
description: Use when the user runs /keel-core:add-component to create the Kafka component in a Keel project.
disable-model-invocation: true
---

# Scaffold the Kafka component

`$ARGUMENTS` is the component's folder. When it is empty, run
`keel suggest-component --assets "${CLAUDE_PLUGIN_ROOT}/assets/component"` and use what it prints (`kafka` unless
that is taken). Call it `<folder>` below.

1. Confirm the project root has `.keel/project.json` and no `<folder>` file or folder.
2. Run:
   `keel add-component "<folder>" --plugin keel-kafka@keel --assets "${CLAUDE_PLUGIN_ROOT}/assets/component"`
   It allocates the broker, broker-for-the-Collector and Schema Registry ports (9092, 9094, 8081, or the next free
   ones) and writes the compose file, `topics.sh` (no topics yet), `schemas/`, `lib/topics-lib.sh` and the runbooks.
3. Check the declarations: `(cd "<folder>" && sh lib/topics-lib.sh check <app_name>)` (`<app_name>` is `app_name` in
   `.keel/project.json`) → `topics.sh: no problems`, exit 0.
4. Check the compose file: `(cd "<folder>" && docker compose config -q)` → no output, exit 0. Docker is optional
   here: when `docker` is not installed or not running, skip this step and say so in the checkpoint note.
5. Run `keel-specs check` from the project root → OK.
6. Commit: `git add -A && git commit -m "feat: add <folder> component"`.
7. `keel checkpoint --phase "product design" --step "<folder> added" --next "<next component or first feature>" --note "Scaffolded <folder>/ with keel-kafka; topics.sh and compose valid."`
8. Run alone (not from `/keel-core:add-component`): if `keel wiring candidates <folder>` lists components, offer the
   wiring questions as in `/keel-core:add-component`; otherwise stop.
