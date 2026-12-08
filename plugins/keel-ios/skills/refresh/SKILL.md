---
name: refresh
description: Use when /keel-core:upgrade runs in a project that has an iOS app component and its Keel-owned blocks are out of date.
---

# Refresh app blocks

1. List the project's iOS components: in `keel state` (Components section) or `.keel/project.json`, every component
   whose plugin id is `keel-ios@keel`. Each has its own folder (`app`, …).
2. Run from the project root, with one `--component <folder> <assets>` pair per such component:
   `keel upgrade --component <folder> "${CLAUDE_PLUGIN_ROOT}/assets/component"`
   (two apps: `keel upgrade --component app "<assets>" --component admin "<assets>"`). It refreshes the Keel-owned
   blocks of `<folder>/CLAUDE.md` and `.claude/rules/<folder>/`, and `<folder>/scripts/check-layers`.
3. Show the report. `removed by project: <id> in <file>` means the project removed that block on purpose — report it,
   don't re-add it.
4. Check `git diff`: only content between `keel:begin` / `keel:end` markers, and `scripts/check-layers`, may change.
