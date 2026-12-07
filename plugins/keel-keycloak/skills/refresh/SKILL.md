---
name: refresh
description: Use when /keel-core:upgrade runs in a project that has a Keycloak component and its Keel-owned blocks are out of date.
---

# Refresh Keycloak blocks

1. List the project's Keycloak components: in `keel state` (Components section) or `.keel/project.json`, every
   component whose plugin id is `keel-keycloak@keel` (usually one, `iam`).
2. Run from the project root, with one `--component <folder> <assets>` pair per such component:
   `keel upgrade --component <folder> "${CLAUDE_PLUGIN_ROOT}/assets/component"`
   It refreshes the component's `CLAUDE.md` and `.claude/rules/` blocks and replaces `lib/realm-check.py` and
   `lib/export-realm.sh` (one Keel block over each whole file). The `realm/` files, `.env.example`, the compose file
   and the runbooks are the project's and never change.
3. Show the report. `removed by project: <id> in <file>` means the project removed that block on purpose — report it, don't re-add it.
4. Check `git diff`: only content between `keel:begin` / `keel:end` markers may change.
5. Run `(cd "<folder>" && python3 lib/realm-check.py realm <app_name>)` (`<app_name>` is `app_name` in
   `.keel/project.json`) → `realm ok: <n> clients`, exit 0. A newer check may find more: fix each problem it lists in
   `realm/` (the `keel-keycloak:realm` skill says how) before committing.
