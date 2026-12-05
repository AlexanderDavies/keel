---
name: add-component
description: Use when a Keel product design calls for a component such as the Spring Boot server or the Postgres database that the project does not have yet.
---

# Add a component

| Stack | Default folder | Stack plugin | Scaffold skill |
|-------|----------------|--------------|----------------|
| Spring Boot | `server` | `keel-spring-boot@keel` | `/keel-spring-boot:scaffold` |
| Postgres | `db` | `keel-postgres@keel` | `/keel-postgres:scaffold` |

Other stacks (iOS, Kafka, Keycloak, OTel) arrive as Keel adds their plugins; if the user asks for one that
isn't in the table, say it isn't available yet rather than improvising a layout.

A project can hold several components of one stack (two databases, two servers), each in its own folder.

1. Confirm the component is in `docs/specs/product.md` (add it there first if not — product design owns that).
2. Run `keel enable-plugin <plugin id>`. This writes it into `.claude/settings.json`.
3. Ask the user to run `/reload-plugins` so the stack plugin's skills, agents and hooks load. Wait for confirmation.
4. Pick the folder. Run `keel suggest-component --plugin <plugin id>`. It prints the default folder, or
   `<default>-2`, `<default>-3`, … when that one is taken; an `ERROR` means the plugin is not installed or loaded, so
   go back to step 3. Ask with `AskUserQuestion`: option 1 is the suggestion, labelled "(Recommended)"; the user can
   pick "Other" and type a name. A name is one lowercase segment (`a-z`, digits, single `-`), not `docs`, `scripts`,
   `specs`, `.keel`, `.claude` or `.github`, and not already in use.
5. Ask the user to run the stack's scaffold skill from the table with the folder: `/<stack>:scaffold <folder>` (it is
   user-run because it writes many files). It runs `keel add-component` with the plugin's assets, runs the
   component's gate, then commits the component and checkpoints. If it refuses the folder, re-run
   `keel suggest-component --plugin <plugin id>` and ask again.
6. Ask about the wiring. Run `keel wiring candidates <folder>`; each line is `<partner> <wire-skill>`. With no
   output, go to step 7 and record `--none`. With candidates, ask with `AskUserQuestion` one option
   **Just the component** plus one **Wire to <partner>** per candidate. It takes at most 4 options, so offer at
   most 3 partners; with more candidates, list them and let the user type the folder.
7. Record the answer. `keel wiring record <folder> --none` prints `RECORDED <folder>: just the component`; that is
   the end, with no second commit. `keel wiring record <folder> --to <partner>` prints `WIRED <db> → <server>`; then
   load the wire skill that `keel wiring candidates` printed for that partner and follow it now, on this same
   branch (it edits the server's build, configuration and integration tests), run the gates it names, commit the
   wiring as its own commit (`git add -A && git commit -m "feat: wire <db> to <server>"`), and
   `keel checkpoint --phase "product design" --step "<db> wired to <server>" --next "<next component or first feature>" --note "<what the wire skill changed>; gates green."`
