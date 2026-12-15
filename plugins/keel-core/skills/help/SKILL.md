---
name: help
description: Use when asked where the project stands, what to do next or for help in a Keel project.
---

# Keel help

1. Run `keel state` from the project root. It prints the project state (active changes, next roadmap feature, out-of-date
   Keel blocks), the Keel + Superpowers routing table, and the session memory restored from `.keel/memory/`.
2. If it says "Not a Keel project", offer `/keel-core:new-project` for an empty folder or `/keel-core:adopt` for a
   repository that already has code.
3. Otherwise summarise in three lines: where the project is (phase and step from memory), anything blocking (failing
   pins, out-of-date blocks, problems), and the single next step with the skill that does it.
4. If blocks are out of date, recommend `/keel-core:upgrade` before other work.

Do not change any files.
