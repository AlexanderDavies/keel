# keel-spring-boot

Keel stack plugin for a Spring Boot 4 / Java 25 server in `server/` (or another folder you choose; guidance follows
the folder): hexagonal architecture, DDD, resilience, observability and TDD on real infrastructure. It depends on
`keel-core`.

## What it provides

| Kind | Name | Purpose |
|------|------|---------|
| Skills (path-scoped to the component's folder) | see the section map | The server rules, loaded when Claude works on files in the component's folder, through `.claude/rules/<folder>/` |
| Skill (user-run) | `/keel-spring-boot:scaffold` | Creates the component's folder (default `server/`) via `keel add-component` and runs its gate |
| Skill (model-invoked) | `keel-spring-boot:wire-postgres` | Loaded by `/keel-core:add-component` once a Postgres component is wired to the server: points the server at it (datasource, app role, Flyway-owned schema) |
| Skill (model-invoked) | `keel-spring-boot:wire-otel` | Loaded by `/keel-core:add-component` once the server sends telemetry to a keel-otel component: proves a request's trace and `http.server.request.duration` reach the backend, then sets the endpoint port, resource attributes and the semantic-convention HTTP metric |
| Skill (model-invoked) | `keel-spring-boot:wire-kafka` | Loaded by `/keel-core:add-component` once the server is a client of a keel-kafka component: proves a record round-trips through the app's own producer and consumer settings against a real broker and registry, that it carries a `traceparent` header and that undecodable and exhausted records reach the topic's `.dlq`; then sets the producer, consumer and observation properties, the error handler, and a Gradle task generating Avro classes from `../kafka/schemas` |
| Skill (model-invoked) | `keel-spring-boot:wire-keycloak` | Loaded by `/keel-core:add-component` once the server is a client of a keel-keycloak component: proves with real tokens that a valid token gets 200, a missing, expired, forged or wrong-audience token 401, a signed-in user holding a role of the server but not the one required 403, and that a Keycloak outage is 503 for keys it has never had and no problem for cached ones; then adds the server's client `<server>-api`, scope and role to the realm and secures every endpoint but `/v1/ping` and health |
| Skill | `/keel-spring-boot:refresh` | Refreshes each component's `CLAUDE.md` and `.claude/rules/<folder>/` blocks after a Keel release |
| Agent | `keel-spring-boot:implementer` | Implements plan tasks touching the component's folder, preloading architecture, domain-model and testing and loading the other server skills when relevant; reports DONE / DONE_WITH_CONCERNS / BLOCKED / NEEDS_CONTEXT |
| Agent | `keel-spring-boot:reviewer` | Reviews server diffs against the guides and the change's scenarios, per task or at Definition of Done |
| Hook | rules digest | A short digest of the server rules, once per session, on the first edit in the component's folder |
| Assets | `assets/component/` | What `scaffold` writes: build skeleton, `CLAUDE.md`, rules, CI job, `dev.sh` entry |

Projects enable it through `/keel-core:add-component`. To install it by hand:

```
/plugin install keel-spring-boot --marketplace AlexanderDavies/keel
```

Add it to a project with `/keel-core:add-component` (it enables the plugin, then asks for `/reload-plugins` and
`/keel-spring-boot:scaffold`).

The skeleton exports telemetry over OTLP: `service.name` is `${OTEL_SERVICE_NAME:<folder>}`, `service.namespace` is
the app, the endpoint is `${OTEL_EXPORTER_OTLP_ENDPOINT:${OTLP_HTTP_URL:…}}`, and latency histograms use explicit SLO
buckets with `base-time-unit: seconds`. The fail-open test also pins `OTEL_EXPORTER_OTLP_ENDPOINT`. `wire-otel` adds
the convention bean (giving `http.server.request.duration`), `deployment.environment.name`, `service.version` and a
proof test against LGTM.

`wire-kafka` adds `spring-boot-starter-kafka`, Avro 1.12.1 and Confluent's `kafka-avro-serializer` (from `https://packages.confluent.io/maven/`, limited to group `io.confluent`). Avro classes are generated at build time by `avro-tools` in a `generateAvro` task (with a separate task that deletes the output once no schema is left) and never committed; `checkstyleMain` covers only `src/main/java`. The dead-letter recoverer has a second, `byte[]` template for undecodable records, and its Avro template maps the subject `<topic>.dlq-value` to `<topic>-value`. The app starts and serves requests with no broker running.

`wire-keycloak` adds `spring-boot-starter-oauth2-resource-server` and checks tokens locally against the realm's published keys with its own decoder: `issuer-uri` and `jwk-set-uri` both set (the app starts with Keycloak down), keys cached 5 minutes and kept for up to 1 hour of outage, an unknown key id refetched at most every 30 s, `aud` must hold `<server>-api`, and roles come only from `resource_access.<server>-api`. A key-fetch failure answers 503 with `Retry-After`; a rate-limited fetch answers 401 only while the server holds usable keys, and a server started during an outage answers 503. Keycloak adds a server's audience only for users holding one of its roles, so `wire-keycloak` adds `<server>-user` to the realm's `default-roles-<app>`: every user, a real sign-up included, can call the server, and 403 is for a token without the role an endpoint requires. The server client `<server>-api` is a public client with every flow off, so it has no secret. Nothing joins the readiness group.

Reads go through query ports and projections in `usecase/query/`; `persistence` holds the persistence practices.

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
