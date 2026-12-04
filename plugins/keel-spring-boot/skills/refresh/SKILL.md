---
name: refresh
description: Use when /keel-core:upgrade runs in a project that has a server/ component and its Keel-owned blocks are out of date.
---

# Refresh server blocks

1. Run from the project root:
   `keel upgrade --component server "${CLAUDE_PLUGIN_ROOT}/assets/component"`
2. Show the report. `missing block <id>` means the project removed that block on purpose — report it, don't re-add it.
3. Check `git diff`: only content between `keel:begin` / `keel:end` markers may change.
