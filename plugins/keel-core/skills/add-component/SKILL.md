---
name: add-component
description: Use when a Keel product design calls for a component such as the Spring Boot server that the project does not have yet.
---

# Add a component

| Component folder | Stack plugin | Scaffold skill |
|------------------|--------------|----------------|
| `server` | `keel-spring-boot@keel` | `/keel-spring-boot:scaffold` |

Other stacks (iOS, Postgres, Kafka, Keycloak, OTel) arrive as Keel adds their plugins; if the user asks for one that
isn't in the table, say it isn't available yet rather than improvising a layout.

1. Confirm the component is in `docs/specs/product.md` (add it there first if not — product design owns that).
2. Run `keel enable-plugin <plugin id>`. This writes it into `.claude/settings.json`.
3. Ask the user to run `/reload-plugins` so the stack plugin's skills, agents and hooks load. Wait for confirmation.
4. Ask the user to run the stack's scaffold skill from the table (it is user-run because it writes many files). It runs `keel add-component` with the plugin's assets (folder,
   `CLAUDE.md`, `.claude/rules/<component>/`, `dev.sh` entry, CI job, `product.md` row) and the component's build.
5. Verify the component's gate passes (the scaffold skill says which command), then commit:
   `git add -A && git commit -m "feat: add <component> component"`.
6. `keel checkpoint --phase "product design" --step "<component> added" --next "<next component or first feature>" --note "Added <component> with <plugin>; gate green."`
