# Adding a component

Components are added when the product design calls for them, through `/keel-core:add-component`.

## Steps

1. The component is listed in `docs/specs/product.md`.
2. `keel enable-plugin <plugin>` writes it into `.claude/settings.json` (e.g. `keel-spring-boot@keel`).
3. You run `/reload-plugins` so the stack's skills, agents and hooks load.
4. You run the stack's scaffold skill (`/keel-spring-boot:scaffold`), which runs
   `keel add-component <folder> --plugin <plugin> --assets <the plugin's assets/component>` and the component's gate.

## What gets written (Spring Boot server)

| Path | Owner after creation |
|------|----------------------|
| `server/` build skeleton (Gradle, Checkstyle, JaCoCo, `ArchitectureBoundaryTest`, envelope, `/v1/ping`, OpenTelemetry over OTLP, Dockerfile) | Project |
| `server/CLAUDE.md` | Keel block `server` + project-owned "Project notes" |
| `.claude/rules/server/server.md` | Keel block `server-rules` |
| `dev.sh` component entry, CI job in `.github/workflows/keel.yml`, row in `product.md`'s component table | Added once; never overwritten by upgrades |
| `.claude/settings.json` → `enabledPlugins` | Project |

`keel add-component` refuses to write if the folder already exists.

## Customising

- Edit anything outside `keel:begin` / `keel:end` markers freely — upgrades never touch it.
- Content inside markers is refreshed by `/keel-core:upgrade` (via `/keel-spring-boot:refresh` for the server). To
  diverge on purpose, delete the whole block; upgrades then report it as missing instead of re-adding it.
