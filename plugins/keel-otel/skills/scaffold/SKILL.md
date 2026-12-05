---
name: scaffold
description: Use when the user runs /keel-core:add-component to create the OpenTelemetry component in a Keel project.
disable-model-invocation: true
---

# Scaffold the OpenTelemetry component

`$ARGUMENTS` is the component's folder. When it is empty, run
`keel suggest-component --assets "${CLAUDE_PLUGIN_ROOT}/assets/component"` and use what it prints (`obs` unless
that is taken). Call it `<folder>` below.

1. Confirm the project root has `.keel/project.json` and no `<folder>` file or folder.
2. Run:
   `keel add-component "<folder>" --plugin keel-otel@keel --assets "${CLAUDE_PLUGIN_ROOT}/assets/component"`
   It allocates the OTLP gRPC, OTLP HTTP and Grafana ports (4317, 4318, 3000, or the next free ones) and writes the
   Collector, Grafana LGTM, dashboards, alert rules and runbooks.
3. Check the compose file: `(cd "<folder>" && docker compose config -q)` → no output, exit 0. Then validate the
   Collector config with the command in `<folder>/README.md` (`otelcol-contrib validate` in the pinned image) → exit
   0. Docker is optional here: when `docker` is not installed or not running, skip this step and say so in the
   checkpoint note.
4. Run `keel-specs check` from the project root → OK.
5. Commit: `git add -A && git commit -m "feat: add <folder> component"`.
6. `keel checkpoint --phase "product design" --step "<folder> added" --next "<next component or first feature>" --note "Scaffolded <folder>/ with keel-otel; compose and collector.yaml valid."`
7. Run alone (not from `/keel-core:add-component`, which asks this itself): if `keel wiring candidates <folder>`
   lists components (`<client> <wire skill>`, or `(receiver)` for infrastructure), ask with `AskUserQuestion`:
   **Wire all components** (name them), **Choose components** (`multiSelect`), **Just the component**. Record with
   `keel wiring record <folder> --all`, `--to <client>` once per chosen client, or `--none`, and follow
   `/keel-core:add-component` for the wire skills and commits that follow. With no candidates, stop.
