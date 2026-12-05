---
name: observability
description: Use when editing logs, metrics, traces, alerts or telemetry in the Spring Boot component.
paths: ["server/**"]
---

# Spring Boot server — observability

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.
> This skill holds the Spring Boot specifics. The general rules (the Collector, `OTEL_*` variables, semantic
> conventions, propagation, sampling, cardinality, logs, redaction, fail-open, span links) are in
> `keel-otel:telemetry`; dashboards, SLOs, burn-rate alerts and runbooks in `keel-otel:dashboards-and-alerts`.

## 15. Observability

Couple to Micrometer and OpenTelemetry, never a vendor SDK.

### 15.1 Correlation filter

```java
public class CorrelationFilter extends OncePerRequestFilter {
    private static final Pattern SAFE_ID = Pattern.compile("^[A-Za-z0-9-]{1,64}$");

    @Override
    protected void doFilterInternal(HttpServletRequest req, HttpServletResponse res, FilterChain chain)
            throws ServletException, IOException {
        try {
            var traceId = currentOtelTraceId();
            MDC.put("traceId", traceId);
            res.setHeader("X-Trace-Id", traceId);
            Optional.ofNullable(req.getHeader("X-App-Version"))
                .filter(v -> SAFE_ID.matcher(v.replace(".", "-")).matches())
                .ifPresent(v -> MDC.put("appVersion", v));
            chain.doFilter(req, res);
        } finally {
            MDC.clear();
        }
    }
}
```

Accept inbound header values only if short and safe. Copy MDC into tasks you submit to your own executors.

### 15.2 Structured logging
JSON over OTLP; ids from MDC (`traceId`, `userId`, `aggregateId`, `useCase`); `info` for expected outcomes,
`warn` for recoverable anomalies, `error` with stack for unexpected failures; "Finished processing X [id:…]"
at the end of async work.

### 15.3 Tracing attributes
A `TracingAttribute` enum of business keys; adapters set them; vendor swaps change only the implementation.

### 15.4 Metrics
- Business counters (`<app>.orders.placed`); `@Observed` use-case timers by outcome.
- HTTP server duration: the skeleton emits Micrometer's `http.server.requests`
  with explicit buckets (`management.metrics.distribution.slo.<meter>`, OTel boundaries including 500 ms; units are
  required, a bare number means milliseconds) and `management.otlp.metrics.export.base-time-unit: seconds`, so the
  dashboards and latency alerts get `le="0.5"`. Wiring the server to `obs`
  (`keel-spring-boot:wire-otel`) declares Spring's `OpenTelemetryServerRequestObservationConvention` bean, which
  switches it to the semantic-convention `http.server.request.duration` that `obs`'s dashboards and alerts query.
- JVM, Hikari, Kafka-client, Resilience4j, and job metrics.
- Never a user id, email, or unbounded value as a label (the cardinality budget, `keel-otel:telemetry`).

### 15.5 Pipeline & local stack
- Micrometer OTLP registry (metrics), Micrometer Tracing over the OTel SDK (spans), OTel Logback appender
  (logs) → one OTLP endpoint: the project's Collector in `obs/` (`keel-otel`), never a backend directly. Standard
  `OTEL_EXPORTER_OTLP_ENDPOINT` / `OTEL_SERVICE_NAME` override the defaults.
- One connected trace per flow: ingest → use case → JDBC → Kafka → consumer → delivery.
- **Fail-open** verified: Collector down → requests still succeed.
- **`TelemetryPrivacyIntegrationTest`** asserts no content, tokens, or PII in logs, spans, or labels. Never
  weaken it to pass a build.
- **Boot 4:** OTel export needs `spring-boot-opentelemetry` and `spring-boot-micrometer-tracing-opentelemetry`;
  prefixes differ (`management.otlp.metrics.export.*` vs `management.opentelemetry.tracing|logging.export.otlp.*`);
  the Logback appender version must match the managed `opentelemetry-api` (else `NoSuchMethodError` on
  exception logs).

### 15.6 Alerts, SLOs, runbooks
- Define SLOs for the critical user journeys (availability, p95 latency) in the spec that ships them.
- Alert on symptoms: error rate, latency, breaker open, DLQ growth, consumer lag, job not succeeding.
- Dashboards, burn-rate alert rules and their runbooks are files in `obs/` (`grafana/dashboards/`,
  `grafana/alerting/`, `runbooks/<alert>.md`), provisioned at startup: `keel-otel:dashboards-and-alerts`.
