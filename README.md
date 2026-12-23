# Keel

Keel is an opinionated, spec-driven way of building products with Claude Code. It sits on top of
[Superpowers](https://github.com/obra/superpowers): Superpowers keeps the disciplined general skills (brainstorming,
planning, TDD, debugging, review), and Keel adds the parts that are yours — a product → feature workflow, a combined
OpenSpec + Superpowers spec format with enforcement scripts, project scaffolding, session memory, and stack plugins
that put the right architecture rules in front of Claude as Claude edits.

## Plugins

| Plugin | What it adds |
|--------|--------------|
| `keel-core` | Routing between Keel and Superpowers, adopting an existing repository, product design, features, small changes, `keel` and `keel-specs` tools, spec review agent, session memory, upgrades |
| `keel-spring-boot` | Spring Boot server (`server/` by default): hexagonal + DDD + resilience + observability + TDD skills, implementer and reviewer agents, rules digest, scaffolding, `wire-postgres`, `wire-otel`, `wire-kafka`, `wire-keycloak` |
| `keel-postgres` | Local Postgres 18 with a Flyway sidecar (`db/` by default): migration and schema skills, reviewer, scaffolding |
| `keel-otel` | Local OpenTelemetry (`obs/` by default): your own Collector in front of Grafana LGTM, dashboards and burn-rate alerts as code, telemetry and dashboard skills, reviewer, scaffolding. Shared: other components send telemetry to it |
| `keel-kafka` | Local Kafka (`kafka/` by default): a single-node broker and Confluent Schema Registry, topics as code and Avro schemas as the one home of every event contract, a schema-compatibility check in CI, topic and schema and producer and consumer skills, reviewer, scaffolding. Shared: servers are its clients, and it can report to `obs` |
| `keel-keycloak` | Local Keycloak (`iam/` by default): one realm per product kept as code and checked in CI, local test users, a local-only client for getting tokens with `curl`, realm and token and client skills, reviewer, scaffolding. Shared: servers are its clients (`wire-keycloak`), and it can report to `obs` |
| `keel-ios` | iOS app (`app/` by default): XcodeGen and local SwiftPM, the layered package graph from the first commit, the iOS architecture guide as path-scoped skills, a gate (SwiftLint, layering check, build, test, coverage) that runs on the simulator, implementer and reviewer agents, scaffolding, `wire-server`, `wire-keycloak` (AppAuth sign-in) |

More stack plugins follow the same pattern.

## Using Keel in a project

**Nothing to install per project.** A Keel project's `.claude/settings.json` points at this repository on the
`stable` branch with auto-update on. Open the project in Claude Code, trust the folder, and Keel loads; new releases
arrive in the background and apply on your next session. Start each session in the project folder itself: from a
parent folder the project's settings do not load, so neither do Keel's skills, agents or hooks.

Supported Superpowers range: `>=7.0.0 <8.0.0`. The plugin manifest cannot express a version range (the validator rejects a versioned dependency), so `tests/test_superpowers_compat.py` checks that the phrases Keel overrides still exist in the installed version.

Prerequisite on each machine: Claude Code, with the official marketplace (for Superpowers). The repository is
public, so no GitHub credentials are needed.

Starting a **new** project needs Keel once at user level (to run `/keel-core:new-project` before the project has its
own settings) — see [getting started](docs/guides/getting-started.md). An **existing** repository built without Keel
comes in with `/keel-core:adopt`, in merge mode (Keel's blocks added, the project's files kept) or overwrite mode (Keel's
files replace the project's) — see [adopting an existing project](docs/guides/getting-started.md#adopting-an-existing-project).

Keel has three lanes, proposed at the start and confirmed by you: `feature` (needs a written design), `small-change` (a small,
clear behaviour change) and `no-behaviour-change` (refactors and fixes to the spec as written). `keel gate` checks the
steps each lane requires; see [the workflow guide](docs/guides/workflow.md#lanes) for what is enforced and what is not.

## Guides

| Guide | Covers |
|-------|--------|
| [Getting started](docs/guides/getting-started.md) | New project → product design → first component → first feature → a small change |
| [Workflow](docs/guides/workflow.md) | The routing table, the three lanes, what is enforced, branch protection, loops, gates and session memory |
| [Adding a component](docs/guides/adding-a-component.md) | What `add-component` writes and what you can customise |
| [Releasing and upgrading](docs/guides/releasing-and-upgrading.md) | Releasing Keel, how projects receive it, upgrading Keel-owned blocks, rolling back |

In a session, `/keel-core:help` shows where the project is and what to do next.

## Repository layout

```
.claude-plugin/marketplace.json     # the "keel" marketplace
plugins/keel-core/                  # skills, agents, hooks, bin/ (keel, keel-specs), lib/, assets/
plugins/keel-spring-boot/           # skills, agents, hooks, assets/component/
plugins/keel-postgres/              # skills, agent, assets/component/
plugins/keel-otel/                  # skills, agent, assets/component/ (Collector, Grafana, receivers), evals/
plugins/keel-kafka/                 # skills, agent, assets/component/ (broker, registry, topics-lib.sh), evals/
plugins/keel-keycloak/              # skills, agent, assets/component/ (Keycloak, realm, realm-check.py), evals/
plugins/keel-ios/                   # skills (the iOS guide), agents, hooks, assets/component/ (app skeleton), evals/
docs/design/ · docs/plans/ · docs/history/ · docs/guides/
tests/                              # python3 -m unittest discover -s tests
scripts/validate-plugins.sh         # claude plugin validate for the marketplace and every plugin
```

## Developing Keel

- Tests: `python3 -m unittest discover -s tests -v` (Python 3.9+, standard library only).
- Plugin validation: `scripts/validate-plugins.sh`.
- Work on `main`; release by moving `stable` (see [releasing and upgrading](docs/guides/releasing-and-upgrading.md)).
- Licence: [MIT](LICENSE); see [third-party notices](THIRD_PARTY_NOTICES.md), [contributing](CONTRIBUTING.md) and [security](SECURITY.md).
- To try local changes in a project without releasing: `claude --plugin-dir /path/to/keel/plugins/keel-core`.
