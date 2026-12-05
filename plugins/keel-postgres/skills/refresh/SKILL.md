---
name: refresh
description: Use when /keel-core:upgrade runs in a project that has a Postgres component and its Keel-owned blocks are out of date.
---

# Refresh database blocks

1. List the project's Postgres components: in `keel state` (Components section) or `.keel/project.json`, every
   component whose plugin id is `keel-postgres@keel`. Each has its own folder (`db`, `orders-db`, …).
2. Run from the project root, with one `--component <folder> <assets>` pair per such component:
   `keel upgrade --component <folder> "${CLAUDE_PLUGIN_ROOT}/assets/component"`
   (two components: `keel upgrade --component orders-db "<assets>" --component billing-db "<assets>"`).
3. Show the report. `removed by project: <id> in <file>` means the project removed that block on purpose — report it, don't re-add it.
4. Check `git diff`: only content between `keel:begin` / `keel:end` markers may change.
