# Slice 3 part 2 spike — keel-otel (2026-12-06)

Checks the four facts the OTel design ([2026-12-06-slice-3-otel-design.md](../design/2026-12-06-slice-3-otel-design.md),
"Spike first") left open, against the libraries the Spring Boot skeleton resolves (Spring Boot 4.0.6, Spring Web 7.0.7,
Testcontainers 2.0.5) and real images on Docker Desktop (macOS). Throwaway files only; nothing kept.

| Question | Finding |
|----------|---------|
| (a) HTTP server metric name | The component emits Micrometer's `http.server.requests` today. Spring Web 7.0.7 ships `OpenTelemetryServerRequestObservationConvention`, and Boot 4.0.6's `WebMvcObservationAutoConfiguration` uses a `ServerRequestObservationConvention` bean when one is defined (no property switch exists). Declaring Spring's own convention as a bean emits the semantic-convention `http.server.request.duration`. |
| (b) Testcontainers Grafana module | `org.testcontainers:testcontainers-grafana:2.0.5`, class `org.testcontainers.grafana.LgtmStackContainer`, exposes `getOtlpHttpUrl()`, `getOtlpGrpcUrl()`, `getTempoUrl()`, `getPrometheusHttpUrl()`, `getLokiUrl()` and `getGrafanaHttpUrl()`. |
| (c) Collector to a Postgres component | Works: Collector `otel/opentelemetry-collector-contrib:0.166.0` in its own compose project with `extra_hosts: ["host.docker.internal:host-gateway"]` scraped `postgres:18.7` (another compose project, host port 55432) as a `pg_monitor` login role; 37 metric names, including `postgresql_backends` and `postgresql_commits_total`, reached Prometheus in `grafana/otel-lgtm:0.42.0` through a separate `metrics/infra` pipeline. Linux was not tested here; `host-gateway` is the documented Linux mapping, and the Docker e2e must cover it in CI. |
| (d) Waiting on a Collector with no shell | The contrib image defines no health check, and Compose reports such a service healthy as soon as it starts (as found in part 1). A health check on the `otel-lgtm` service, `curl -sf http://collector:13133/ && curl -sf http://localhost:3000/api/health`, gates `up --wait` on both: `up --wait` returned after both were ready (about 30 s with images cached). |

Also seen: Collector 0.166.0 warns that the exporter alias `otlphttp` is deprecated in favour of `otlp_http`; both
pass `otelcol-contrib validate`, which runs offline in the image (`validate --config=<file>`). The `postgresql`
receiver warns that feature gate `receiver.postgresql.separateSchemaAttr` is off; it is harmless locally.
