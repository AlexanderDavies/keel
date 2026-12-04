# {{AppName}}

<!-- One paragraph: what this product is. -->

This project uses [Keel](https://github.com/{{keel_repo}}) on top of Superpowers. Open it in Claude Code and trust the
folder; Keel loads automatically from `.claude/settings.json`. Run `/keel-core:help` to see where the project is and
what to do next.

## Layout

| Path | What |
|------|------|
| `docs/specs/` | Product design, roadmap, capability specs (current behaviour), change specs |
| `docs/plans/` | Implementation plans |
| `docs/contracts/` | Client ↔ server contracts and fixtures |
| `.keel/memory/` | Session memory: current state and daily logs |

## Running locally

`./dev.sh up` starts local dependencies; each component's README has its own commands.
