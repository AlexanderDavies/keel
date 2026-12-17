# {{component}}

Spring Boot 4 / Java 25 service for {{AppName}}, scaffolded by Keel (`keel-spring-boot`). See `CLAUDE.md` for the
rules and the skills that carry them.

| Task | Command |
|------|---------|
| Run | `./gradlew bootRun` → `GET http://localhost:{{port_http}}/v1/ping` |
| Full gate | `./gradlew check` (format, Checkstyle, unit + ArchUnit, integration, JaCoCo ≥ 90%) |
| Package | `./gradlew clean bootJar && docker build -t {{component}}:$(git rev-parse --short=12 HEAD) .` |

Requires Java 25. Docker is needed once a component adds Testcontainers.

Telemetry (traces, metrics, logs) is exported over OTLP HTTP to `OTEL_EXPORTER_OTLP_ENDPOINT` (falling back to
`OTLP_HTTP_URL`, then `http://localhost:4318`; wiring to `obs` sets the default to its recorded port). Its
`service.name` is the folder name, `{{component}}` (`OTEL_SERVICE_NAME` overrides it). The response `traceId` /
`X-Trace-Id` is the OpenTelemetry trace id. With no collector running, requests are unaffected.
A local collector and dashboards come with the observability component (`keel-otel`).
