---
name: refresh
description: Use when /keel-core:upgrade runs in a project that has a Spring Boot component and its Keel-owned blocks are out of date.
---

# Refresh server blocks

1. List the project's Spring Boot components: in `keel state` (Components section) or `.keel/project.json`, every
   component whose plugin id is `keel-spring-boot@keel`. Each has its own folder (`server`, `api`, …).
2. Run from the project root, with one `--component <folder> <assets>` pair per such component:
   `keel upgrade --component <folder> "${CLAUDE_PLUGIN_ROOT}/assets/component"`
   (two components: `keel upgrade --component api "<assets>" --component admin "<assets>"`).
3. Show the report. `removed by project: <id> in <file>` means the project removed that block on purpose — report it, don't re-add it.
4. Check `git diff`: only content between `keel:begin` / `keel:end` markers may change.
