---
name: upgrade
description: Use when Keel reports that its blocks in this project are out of date after a Keel release.
---

# Upgrade Keel blocks

1. `git status` must be clean; create `chore/keel-upgrade`.
2. Run `keel upgrade` from the project root (refreshes root `CLAUDE.md`, docs READMEs, `.gitattributes`, the CI `specs` job and `dev.sh` logic, and merges
   Keel's keys into `.claude/settings.json`).
   Then, for each stack plugin that has components (see the Components section of `keel state`, or `.keel/project.json`),
   run its refresh skill once (Spring Boot → `/keel-spring-boot:refresh`, Postgres → `/keel-postgres:refresh`, OTel → `/keel-otel:refresh`, Kafka → `/keel-kafka:refresh`, Keycloak → `/keel-keycloak:refresh`, iOS app → `/keel-ios:refresh`). It
   passes one `--component <folder> <assets>` per component of that plugin, whatever the folder is called, and
   refreshes each one's `CLAUDE.md` and `.claude/rules/` blocks from the stack plugin's own assets.
3. Show the report. Lines mean:
   - `updated <file>: <ids>`: those Keel blocks were refreshed from the current templates.
   - `added block <id> to <file>`: a block new in this Keel release was inserted; mention it to the user.
   - `removed by project: <id> in <file>`: the project deleted a block Keel delivered earlier; it is left alone. Tell
     the user, never re-add it silently.
   - `needs migration: <id> in <file> (...)`: the file already holds that section's content without Keel markers
     (a project from before blocks existed), so Keel did not insert it again. Wrap the existing section in
     `keel:begin <id>` / `keel:end <id>` marker comments yourself, then re-run `keel upgrade`.
   - `settings: merged`: Keel's keys were merged into `.claude/settings.json`; project keys are kept.
   Keel records what it delivered in `.keel/blocks.json`; commit it.
4. Review `git diff`: only content between `keel:begin`/`keel:end` markers may change.
5. Run `keel-specs check` and the component gates, then commit `chore: upgrade Keel blocks`.
6. `keel checkpoint --phase "ad hoc" --step "Keel blocks upgraded" --next "<previous next step>" --note "<report summary>"`
