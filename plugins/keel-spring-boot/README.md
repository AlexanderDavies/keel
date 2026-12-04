# keel-spring-boot

Keel stack plugin for a Spring Boot 4 / Java 25 server in `server/`: hexagonal architecture, DDD, resilience,
observability and TDD on real infrastructure. It depends on `keel-core`.

## What it provides

| Kind | Name | Purpose |
|------|------|---------|
| Skills (path-scoped to `server/**`) | see the section map | The server rules, loaded automatically when Claude works on files in `server/` |
| Skill (user-run) | `/keel-spring-boot:scaffold` | Creates `server/` via `keel add-component` and runs its gate |
| Skill | `/keel-spring-boot:refresh` | Refreshes `server/CLAUDE.md` and `.claude/rules/server/` blocks after a Keel release |
| Agent | `keel-spring-boot:implementer` | Implements plan tasks touching `server/`, preloading architecture, domain-model and testing and loading the other server skills when relevant; reports DONE / DONE_WITH_CONCERNS / BLOCKED / NEEDS_CONTEXT |
| Agent | `keel-spring-boot:reviewer` | Reviews server diffs against the guides and the change's scenarios, per task or at Definition of Done |
| Hook | rules digest | A short digest of the server rules, once per session, on the first edit in `server/` |
| Assets | `assets/component/` | What `scaffold` writes: build skeleton, `CLAUDE.md`, rules, CI job, `dev.sh` entry |

Projects enable it through `/keel-core:add-component`. To install it by hand:

```
/plugin install keel-spring-boot --marketplace AlexanderDavies/keel
```

Add it to a project with `/keel-core:add-component` (it enables the plugin, then asks for `/reload-plugins` and
`/keel-spring-boot:scaffold`).

## Section map

Each section of the Keel server guide lives in exactly one skill:

| Skill | Guide sections |
|-------|----------------|
| `architecture` | §0 (references/operating-principles.md), §1, §2, §4, §21 (references/anti-patterns.md), §22, §23, §24 (references/checklists.md) |
| `domain-model` | §5 |
| `use-cases-and-adapters` | §6, §7 |
| `api-and-errors` | §8, §14 |
| `persistence` | §9 |
| `resilience` | §10 |
| `events-and-messaging` | §11 |
| `jobs-and-operations` | §12, §13 |
| `observability` | §15 |
| `security-and-config` | §16, §17 |
| `testing` | §18 (Karate in references/karate.md) |
| `tooling-and-release` | §3, §19, §20 |
