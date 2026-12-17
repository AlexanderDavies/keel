---
name: wire-postgres
description: Use when wiring a Spring Boot component to a Postgres component in a Keel project.
---

# Wire a Spring Boot server to Postgres

`<server>` is the Spring Boot folder and `<db>` the Postgres folder. `keel wiring record <db> --to <server>` has
already run (from `/keel-core:add-component`); if `keel state` does not show them wired, run it first. This is an
ordinary reviewed change, done test-first, on the current branch.

Read the facts from `.keel/project.json`, never guess them:

| Fact | Where | Example |
|------|-------|---------|
| `<image>` | `stacks.<db>.image` | `postgres:18.7` |
| `<database>` | `stacks.<db>.database` | `orders` |
| `<owner>`, `<app>` | `stacks.<db>.roles.owner`, `.app` | `orders_owner`, `orders_app` |
| timeouts | `stacks.<db>.timeouts` | statement `5s`, lock `2s`, idle_in_transaction `10s`, migration_lock `5s` |
| `<port>` | `ports.<db>.postgres` | `5432` |
| `<pkg>` | `base_pkg` | `com.example.orders` |

The local-only passwords are in `<db>/initdb/01-roles.sql` (`local-only-owner`, `local-only-app`). A worked
example (`api` wired to `orders-db`, app `orders`) is in Keel's `tests/fixtures/wire-postgres/`.

## 1. Red: the wiring test

In `<server>/src/integrationTest/java/<pkg path>/`:

- `IntegrationTestBase.java`: one container per test run, shared by every `@SpringBootTest`:
  ```java
  static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("<image>")
      .withDatabaseName("<database>").withUsername("postgres").withPassword("local-only-postgres")
      .withCopyFileToContainer(MountableFile.forHostPath("../<db>/initdb"), "/docker-entrypoint-initdb.d");
  static { POSTGRES.start(); }
  ```
  `withDatabaseName` is required: `01-roles.sql` alters that database. Copying `initdb` runs each script once, as
  `docker compose` does (the scripts are not idempotent: never run them a second time). A `@DynamicPropertySource`
  sets `spring.datasource.url` (`POSTGRES::getJdbcUrl`), `spring.datasource.username`/`password` to `<app>` and
  `spring.flyway.user`/`password` to `<owner>`. The class is `org.testcontainers.postgresql.PostgreSQLContainer`
  (Testcontainers 2).
- `PostgresWiringIntegrationTest.java` (`extends IntegrationTestBase`, `@SpringBootTest`, a `JdbcClient`):
  `flyway_schema_history` and the first migration's table exist in `public` (owned by `<owner>`);
  `SHOW statement_timeout` on an app connection returns the recorded `5s` (likewise `lock_timeout`,
  `idle_in_transaction_session_timeout`); `current_user` is `<app>`; `CREATE TABLE` fails with
  `permission denied for schema public` (assert on the root cause).
- Every existing `@SpringBootTest` (the skeleton's `PingIntegrationTest.java`) now `extends IntegrationTestBase`:
  once wired, the context does not start without the database.
- When `<db>/migrations/` holds no migration yet, add `V1__create_wiring_check.sql`: a `wiring_check` table
  (`id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY`, `checked_at timestamptz NOT NULL DEFAULT now()`), so the
  test has a first table. Otherwise assert the existing first migration's table.

Run `./gradlew integrationTest` in `<server>`: it fails (no Testcontainers or JDBC yet). Keep the output.

## 2. Dependencies (`build.gradle`)

```groovy
implementation 'org.springframework.boot:spring-boot-starter-jdbc'
implementation 'org.springframework.boot:spring-boot-starter-flyway'
implementation 'org.flywaydb:flyway-database-postgresql'
runtimeOnly 'org.postgresql:postgresql'
testImplementation 'org.testcontainers:testcontainers-postgresql'
```

Versions come from the Boot BOM; `spring-boot-starter-flyway` is Boot 4's Flyway module. The migrations stay in
`<db>/migrations`, the one copy of the schema; the build puts them on the classpath so `bootRun`, the tests and the
boot jar (which the Dockerfile copies) run the same ones:

```groovy
tasks.named('processResources') {
    from('../<db>/migrations') {
        include '**/*.sql', '**/*.sql.conf'
        into 'db/migration'
    }
}
```

`*.sql.conf` carries `executeInTransaction=false` for a migration such as `CREATE INDEX CONCURRENTLY`
(`keel-postgres:migrations`).

## 3. `application.yml`

Under `spring:`, with environment overrides through Spring's relaxed binding (`SPRING_DATASOURCE_URL`,
`SPRING_DATASOURCE_USERNAME`, `SPRING_DATASOURCE_PASSWORD`, `SPRING_FLYWAY_USER`, `SPRING_FLYWAY_PASSWORD`):

```yaml
  datasource:
    url: jdbc:postgresql://localhost:<port>/<database>
    username: <app>                  # DML only: no DDL, no access to flyway_schema_history
    password: local-only-app
    hikari:
      data-source-properties:
        options: "-c statement_timeout=5s -c lock_timeout=2s -c idle_in_transaction_session_timeout=10s"
  flyway:
    user: <owner>                    # owns the schema; keep flyway.table and the schema at their defaults
    password: local-only-owner
    init-sqls: SET lock_timeout = '5s'
    fail-on-missing-locations: true
    postgresql:
      transactional-lock: false      # CREATE INDEX CONCURRENTLY would wait on Flyway's own lock
```

The timeout values are the recorded ones (`statement`, `lock`, `idle_in_transaction`; `migration_lock` for
`init-sqls`). Never set `spring.flyway.table`, `spring.flyway.schemas` or `default-schema`: `01-roles.sql` protects
any `flyway_schema_history` from the app role by name. Flyway runs as `<owner>` on startup; the server never does.

## 4. Green

`./gradlew check` in `<server>` → `BUILD SUCCESSFUL` (Java 25 and a running Docker). Run it in the background and
read the result. If `spotlessCheck` fails, run `./gradlew spotlessApply` and check again.

## 5. Notes and commit

- Add to the `## Project notes` section of `<server>/CLAUDE.md` (project-owned, outside the `keel:` markers):
  wired to `<db>/` as `<app>`, Flyway as `<owner>` from the classpath copy of `../<db>/migrations`;
  `./gradlew bootRun` needs `../dev.sh up` first; the tests need Docker.
- `keel-specs check` from the project root → OK.
- Commit and checkpoint as the caller says (from `/keel-core:add-component`: `feat: wire <db> to <server>`).

## Red flags

| Thought | Reality |
|---------|---------|
| "Connect the app as the owner, it's simpler" | The app role has DML only; the owner runs Flyway and nothing else |
| "Copy the migrations into `src/main/resources`" | Two copies drift; `processResources` reads `<db>/migrations` |
| "Use the container's default database and user" | `01-roles.sql` alters `<database>`: `withDatabaseName` it |
| "Rename Flyway's history table" | Its protection matches `flyway_schema_history` by name |
| "Mock the DataSource in the existing tests" | Every `@SpringBootTest` extends `IntegrationTestBase` |
