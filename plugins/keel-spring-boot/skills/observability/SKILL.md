---
name: observability
description: Use when editing logs, metrics, traces, alerts or telemetry in the Spring Boot component.
paths: ["server/**"]
---

# Spring Boot server — observability

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.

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
- `management.metrics.distribution.percentiles-histogram.http.server.requests=true`.
- JVM, Hikari, Kafka-client, Resilience4j, and job metrics.
- Never a user id, email, or unbounded value as a label.

### 15.5 Pipeline & local stack
- Micrometer OTLP registry (metrics), Micrometer Tracing over the OTel SDK (spans), OTel Logback appender
  (logs) → one OTLP endpoint. Locally `grafana/otel-lgtm` in `obs/` via `dev.sh`; in production a Collector.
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
- Every alert links a runbook in `docs/runbooks/<alert>.md`: what it means, how to confirm, how to mitigate.
- Dashboards in `obs/dashboards/` as code.
