---
name: wire-otel
description: Use when wiring a Spring Boot component to an OpenTelemetry (keel-otel) component in a Keel project.
---

# Wire a Spring Boot server to obs

`<server>` is the Spring Boot folder and `<obs>` the keel-otel folder (usually `obs`).
`keel wiring record <server> --to <obs>` has already run (from `/keel-core:add-component`); if `keel state` does not
show `<server>/` with "telemetry to `<obs>/`", run it first. This is an ordinary reviewed change, done test-first,
on the current branch.

Read the facts from `.keel/project.json`, never guess them:

| Fact | Where | Example |
|------|-------|---------|
| `<server>` | the folder: it is `service.name` | `api` |
| `<app>` | `app_name`: it is `service.namespace` | `orders` |
| `<otlp_http>` | `ports.obs.otlp_http` (`ports.<obs>.otlp_http`) | `4318` |
| `<grafana>` | `ports.<obs>.grafana` | `3000` |
| `<image>` | `stacks.<obs>.backend_image` | `grafana/otel-lgtm:0.42.0` |
| `<pkg>` | `base_pkg` | `com.example.orders` |

If `ports.<obs>` is absent, stop and report that `<obs>` was not added through `keel add-component`: never invent
its ports.

The ports are allocated per project (the next one not already recorded in this project's `ports`), so never assume
`4318`: each server follows its own project's recorded port. To move one by hand: "Moving an `obs` port" in the
keel-otel README. A worked example (`api` wired to `obs`, app `orders`) is in Keel's
`tests/fixtures/wire-otel/`. Its literal values to substitute: `api` (in `${OTEL_SERVICE_NAME:api}`, the test's
`SERVICE = "api"` and the `CLAUDE.md` note), `orders`, the package, OTLP port `4318`, Grafana port `3000`, and the
server port `8080` (`${SERVER_PORT:8080}`).

## 1. Red: the wiring test

Add the Testcontainers Grafana module to `<server>/build.gradle` (version from the Boot BOM):

```groovy
testImplementation 'org.testcontainers:testcontainers-grafana'
```

Write `<server>/src/integrationTest/java/<pkg path>/TelemetryWiringIntegrationTest.java`
(`@SpringBootTest(webEnvironment = RANDOM_PORT)`):

- If the server is wired to Postgres (`IntegrationTestBase.java` exists), the class `extends IntegrationTestBase`:
  the context does not start without the database.
- One container per run: `static final LgtmStackContainer LGTM = new LgtmStackContainer("<image>")`, started in a
  static block (`org.testcontainers.grafana.LgtmStackContainer`, Testcontainers 2).
- A `@DynamicPropertySource` adds the property `OTEL_EXPORTER_OTLP_ENDPOINT` = `LGTM::getOtlpHttpUrl`, and
  `management.otlp.metrics.export.step` = `1s`. `application.yml` reads the variable through a `${…}` placeholder,
  which resolves against the whole Spring environment, so a test property of that name redirects all three signals
  and outranks an exported shell variable. The 1 s step (default 10 s) keeps the wait short.
- Send one `GET /v1/ping` (`java.net.http.HttpClient`); take the trace id from the `X-Trace-Id` response header (the
  skeleton's `CorrelationFilter` sets it to the OpenTelemetry trace id).
- Poll every 500 ms, for at most `Duration.ofSeconds(30)`, until all of these hold; each request's timeout is
  the lesser of 5 s and the time left, so the bound is hard. On timeout fail with `Missing after 30 s: ` and the name
  of every check still missing:
  - Tempo: `getTempoUrl()` + `/api/traces/<trace id>` answers 200 and
    `$..resource.attributes[?(@.key == 'service.name')].value.stringValue` contains `<server>`;
  - Prometheus: `getPrometheusHttpUrl()` + `/api/v1/query?query=` (URL-encoded)
    `http_server_request_duration_seconds_count{service_name="<server>"}` has a non-empty `data.result`;
  - the same for `http_server_request_duration_seconds_bucket{service_name="<server>", le="0.5"}`: the bucket
    `obs`'s latency alerts query (it also proves the `slo` buckets bind).
- Then the trace found (kept from the Tempo check) has a resource with `deployment.environment.name` = `local`
  and a `service.version` that is set (no `@`).
- Select by the `service_name` label only; never test for exemplars (Boot's OTLP meter registry sends none).

`com.jayway.jsonpath.JsonPath` comes with `spring-boot-starter-test`. Run `./gradlew integrationTest` in `<server>`:
it fails with `Missing after 30 s: Prometheus sample for http_server_request_duration_seconds_count…` (the server
still emits `http.server.requests`). Keep the output.

## 2. The convention bean

In `<pkg>/common/config/ObservabilityConfig.java`:

```java
@Bean
public OpenTelemetryServerRequestObservationConvention serverRequestObservationConvention() {
  return new OpenTelemetryServerRequestObservationConvention();
}
```

(`org.springframework.http.server.observation`, Spring Web 7). Boot's `WebMvcObservationAutoConfiguration` uses it,
and the meter becomes the semantic-convention `http.server.request.duration` that `obs` queries.

## 3. `application.yml` and the version

The skeleton already reads `${OTEL_EXPORTER_OTLP_ENDPOINT:${OTLP_HTTP_URL:http://localhost:4318}}` in all three
endpoints (`/v1/metrics`, `/v1/traces`, `/v1/logs`). Replace `4318` in each with `<otlp_http>`. Under
`management.opentelemetry.resource-attributes`, below `service.name` and `service.namespace`, add:

```yaml
      service.version: "@version@"      # the Gradle project version, filled in by processResources
      deployment.environment.name: local
```

and fill the token from the build (an Ant-style token, so Spring's `${…}` placeholders are untouched; the `inputs`
line reruns the task when the version changes; a second `processResources` block beside `wire-postgres`'s is fine):

```groovy
tasks.named('processResources') {
    inputs.property('version', version)
    filesMatching('application.yml') {
        filter(org.apache.tools.ant.filters.ReplaceTokens, tokens: [version: version])
    }
}
```

An older server (`service.name: ${spring.application.name}`, endpoints on `OTLP_HTTP_URL` alone) lacks the rest;
make it match the skeleton: `service.name: ${OTEL_SERVICE_NAME:<server>}`, `service.namespace: <app>`, the nested
endpoint default above, `base-time-unit: seconds`, the `slo` buckets (with units) on both `http.server.requests` and
`http.server.request.duration`, no `percentiles-histogram`, and the export bounds (`timeout` and
`connect-timeout` on both exporters, the span processor's `timeout`; keel-otel:telemetry §8).

## 4. Green

`./gradlew check` in `<server>` → `BUILD SUCCESSFUL` (Java 25 and a running Docker). Run it in the background and
read the result. `PingIntegrationTest.java` still points OTLP at a closed port and passes: telemetry fails open. Its
`properties` set both `OTEL_EXPORTER_OTLP_ENDPOINT` and `OTLP_HTTP_URL` to `http://localhost:1` (a test property
outranks an exported shell variable); an older server's sets only `OTLP_HTTP_URL`: add the other. If
`spotlessCheck` fails, run `./gradlew spotlessApply` and check again.

## 5. Notes and commit

- Add to the `## Project notes` section of `<server>/CLAUDE.md` (project-owned, outside the `keel:` markers):
  telemetry goes to `../<obs>` over OTLP at `http://localhost:<otlp_http>` (`OTEL_EXPORTER_OTLP_ENDPOINT` overrides);
  Grafana at `http://localhost:<grafana>`, `service.name` `<server>`; `../dev.sh up` starts it; requests succeed
  without it; `TelemetryWiringIntegrationTest` needs Docker.
- `keel-specs check` from the project root → OK.
- Commit and checkpoint as the caller says (from `/keel-core:add-component`, its own commit after the record's:
  `feat: wire <server> to <obs>`).

## Red flags

| Thought | Reality |
|---------|---------|
| "4318 is the OTLP port" | Each project records its own `obs` ports; use `ports.<obs>.otlp_http` |
| "Query `http_server_requests_seconds`" | Every test, dashboard and alert uses `http_server_request_duration_seconds` |
| "Filter on `job` or `service`" | The label is `service_name` (and `service_namespace`) |
| "Sleep 30 s, then assert" | Poll with a 30 s bound and name what is missing |
| "Point the server at Tempo or Prometheus directly" | Apps send OTLP to the Collector only; the test's LGTM is the stand-in |
| "Drop the fail-open test, it fights the new one" | Both stay: one proves delivery, the other that a dead Collector costs nothing |
