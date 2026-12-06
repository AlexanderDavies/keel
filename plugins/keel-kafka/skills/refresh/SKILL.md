---
name: refresh
description: Use when /keel-core:upgrade runs in a project that has a Kafka component and its Keel-owned blocks are out of date.
---

# Refresh Kafka blocks

1. List the project's Kafka components: in `keel state` (Components section) or `.keel/project.json`, every
   component whose plugin id is `keel-kafka@keel` (usually one, `kafka`).
2. Run from the project root, with one `--component <folder> <assets>` pair per such component:
   `keel upgrade --component <folder> "${CLAUDE_PLUGIN_ROOT}/assets/component"`
   It refreshes the component's `CLAUDE.md` and `.claude/rules/` blocks and replaces `lib/topics-lib.sh` (one Keel
   block over the whole file). `topics.sh` and `schemas/` are the project's and never change.
3. Show the report. `removed by project: <id> in <file>` means the project removed that block on purpose — report it, don't re-add it.
4. Check `git diff`: only content between `keel:begin` / `keel:end` markers may change.
5. Run `(cd "<folder>" && sh lib/topics-lib.sh check <app_name>)` (`<app_name>` is `app_name` in `.keel/project.json`)
   → `topics.sh: no problems`, exit 0. A newer library may check more: fix any problem it lists in `topics.sh` or `schemas/` before committing.
