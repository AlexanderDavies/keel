---
name: refresh
description: Use when /keel-core:upgrade runs in a project that has an OpenTelemetry component and its Keel-owned blocks are out of date.
---

# Refresh telemetry blocks

1. List the project's OpenTelemetry components: in `keel state` (Components section) or `.keel/project.json`, every
   component whose plugin id is `keel-otel@keel` (usually one, `obs`).
2. Run from the project root, with one `--component <folder> <assets>` pair per such component:
   `keel upgrade --component <folder> "${CLAUDE_PLUGIN_ROOT}/assets/component"`
   It refreshes the component's `CLAUDE.md` and `.claude/rules/` blocks and regenerates the `otel-receivers` and
   `otel-pipelines` blocks of `collector.yaml` from the clients recorded in `project.json` `shared`.
3. Show the report. `removed by project: <id> in <file>` means the project removed that block on purpose — report it, don't re-add it.
4. Check `git diff`: only content between `keel:begin` / `keel:end` markers may change.
5. When `collector.yaml` changed and Docker is running, validate it with the command in the component's `README.md`.
