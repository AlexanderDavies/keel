---
name: telemetry
description: Use when writing code or configuration that emits traces, metrics or logs, propagates trace context, or changes the OpenTelemetry Collector pipeline in a Keel project.
---

# OpenTelemetry — telemetry

> Dashboards, SLOs, burn-rate alerts and runbooks: `keel-otel:dashboards-and-alerts`. Spring Boot specifics (Boot
> property prefixes, the Logback appender, MDC, `@Observed`, `TracingAttribute`): `keel-spring-boot:observability`.
> Examples (tail sampling, span links, the outbox's `traceparent`): [references/examples.md](references/examples.md).

## 1. The pipeline: apps, the Collector, the backend

1. **Apps send OTLP to the project's Collector, never to a backend.** The Collector in the `keel-otel` component
   (`obs/` by default) is the one place that knows the backend; swapping Grafana LGTM for another backend changes
   `exporters` in `collector.yaml` and nothing in any app. The shipped exporter is `otlp_http` (never the deprecated
   alias `otlphttp`) to `http://lgtm:4318`, inside the compose project; the backend's OTLP ports are not published.
2. **`collector.yaml` is code**, reviewed like any other. Every pipeline runs, in this order:
   - `memory_limiter` first (`limit_mib: 512`, `spike_limit_mib: 128`, `check_interval: 1s`): refuses data before
     the Collector runs out of memory, so senders back off instead of the process dying;
   - `resource_detection` (the `env` detector, `override: false`): fills what the app did not set from
     `OTEL_RESOURCE_ATTRIBUTES`;
   - `redaction`, the backstop (§7);
   - `batch` last. A new processor (such as `tail_sampling`) goes between `redaction` and `batch`.
   The `health_check` extension stays on: `../dev.sh up` waits on it. After every edit, validate in the pinned image
   (the command is in the component's `README.md`; CI runs the same).
3. **Generated blocks.** Between `keel:begin otel-receivers` / `otel-pipelines` and their `keel:end`, Keel writes one
   receiver per infrastructure client recorded in `.keel/project.json` `shared` (Postgres through its `pg_monitor`-only
   `<app>_monitor` role) and the `metrics/infra` pipeline that reads them. `keel wiring record` and `keel upgrade`
   rewrite them; edit outside the markers.
4. **Local only.** Host ports are bound to `127.0.0.1` (OTLP gRPC 4317, OTLP HTTP 4318, Grafana 3000, or the next
   free ones, recorded in `project.json`); Grafana here lets every visitor in as Admin. Retention is one day and the
   data goes on `../dev.sh down`. Production needs its own Collector and backend; nothing here is a production setup.

## 2. Configuration and resource

- **Standard variables only:** `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_SERVICE_NAME`, `OTEL_RESOURCE_ATTRIBUTES`;
  for the SDK's other settings use the standard `OTEL_*` name where the runtime reads it, and otherwise the
  framework's own property (a Spring Boot server reads only `OTEL_SERVICE_NAME` and `OTEL_RESOURCE_ATTRIBUTES`
  itself: sampling is `management.tracing.sampling.probability`, the export timeout
  `management.opentelemetry.tracing.export.otlp.timeout`). Never a bespoke variable for something the
  specification already names. A Keel server defaults its endpoint to
  `${OTEL_EXPORTER_OTLP_ENDPOINT:${OTLP_HTTP_URL:http://localhost:<obs otlp_http port>}}` (`OTLP_HTTP_URL` keeps
  older projects working).
- **Resource attributes:** `service.name` = the component folder (`server`, `worker`), `service.namespace` = the app
  name, `service.version` from the build, `deployment.environment.name` (`local` here), `service.instance.id`. In
  Prometheus they become the labels `service_name` and `service_namespace`, which every dashboard and alert selects on.

## 3. Names and units

- **OpenTelemetry semantic convention names first.** Where a convention exists, use its name, unit and
  attributes; never invent one: `http.server.request.duration` and `http.client.request.duration` (histograms in
  `s`), `db.client.operation.duration`, `messaging.*`; attributes `http.request.method`, `http.route` (the template,
  never the raw path), `http.response.status_code`, `error.type`, `db.system.name`, `messaging.destination.name`.
- Units are UCUM: `s`, `ms`, `By`, `{request}`. Durations are histograms, never averages or client-side percentiles.
- Prometheus translates names: dots to underscores plus a unit suffix, so `http.server.request.duration` is queried as
  `http_server_request_duration_seconds_bucket` / `_count` / `_sum`.
- Own metrics only where no convention exists: `<app>.<domain>.<thing>` (`order_hub.orders.placed`), a counter or a
  histogram with a unit, attributes from a closed set.

## 4. Context propagation

- **W3C `traceparent`, `tracestate` and `baggage`** cross every hop: inbound and outbound HTTP (instrumented
  clients, never hand-built requests that drop the headers) and message headers (Kafka record headers).
- **The outbox stores `traceparent`** with the row, written in the use case's transaction; the poller publishes with
  that context, so the consumer continues the producer's trace instead of starting one at the poller.
- **Baggage travels to every downstream, third parties included:** routing keys and tenant ids at most; never PII,
  tokens or secrets. Strip it at trust boundaries.

## 5. Sampling

- **Always parent-based:** a span follows its parent's decision, so a trace is kept or dropped whole.
- **Locally 100%** (Spring `management.tracing.sampling.probability: 1.0`; plain SDK
  `OTEL_TRACES_SAMPLER=parentbased_always_on`).
- **Production:** a head ratio (Spring: the same property below 1.0, parent-based; plain SDK
  `parentbased_traceidratio` with `OTEL_TRACES_SAMPLER_ARG`) plus `tail_sampling` in
  the Collector that keeps every error and every slow trace. Tail sampling needs all of a trace's spans at one
  Collector (route by trace id with the `loadbalancing` exporter when there are several).
- Metrics are recorded before sampling: never derive request rates or SLOs from sampled spans.

## 6. Cardinality

- **A cardinality budget per metric:** its series count is the product of each attribute's distinct values. Every
  metric attribute comes from a small closed set (method, route template, status code, outcome).
- **Never** a user id, email, order id, raw URL or path, query string or exception message as a metric attribute.
  Such detail belongs on spans (when it is not PII) or in logs.
- **Exemplars link metrics to traces** when the exporter records them: a histogram bucket carries the trace id of a
  sample request. Micrometer's OTLP registry (a Keel Spring Boot server) records none, so there a trace is reached by
  Tempo search on `service.name` and `http.route` over the alert's or panel's time window; never by adding a
  per-request label.

## 7. Logs, privacy and redaction

- **Every log record carries `trace_id` and `span_id`** (the OpenTelemetry log appender or bridge adds them from the
  current context), with correct severity: `info` for expected outcomes, `warn` for recoverable anomalies, `error`
  with the stack for unexpected failures. Constant message templates with structured key-values; **no payloads**,
  bodies, headers or tokens.
- **Redaction in the app first:** decide what may be recorded where it is recorded (an allow-list of attribute keys,
  ids instead of content). The Collector's `redaction` processor is the **backstop**: it masks secret-named keys
  (the last segment: `authorization`, `cookie`, `set-cookie`, `password`, `passwd`, `secret`, `token`, `api_key`, so
  `http.request.header.authorization` too) and, by value, emails, bearer tokens and card numbers (Visa, Mastercard,
  Amex and Discover prefixes), with `summary: silent` so no extra attribute splits metric series. It cannot recognise
  names, addresses or free text. Add patterns to it; never remove or loosen one to get data through.

## 8. Fail-open and bounded

- Telemetry never takes the app down or slows a request: exporters are asynchronous behind batch processors with
  **bounded queues** (drop when full, never block), export **timeouts** of 10 s at most, and the app starts and serves
  with the Collector absent.
- State every bound, because the defaults are looser. In Spring Boot 4:
  `management.opentelemetry.tracing.export.timeout` (the span processor's wait, default 30 s) and, for traces and
  logs, `...export.otlp.timeout` 10 s and `...export.otlp.connect-timeout` 2 s (default 10 s). Metrics go through
  Micrometer's OTLP sender, fixed at 1 s to connect and 10 s to read: Boot's
  `management.otlp.metrics.export.connect-timeout`/`read-timeout` never reach it.
- Prove fail-open with a test: endpoint unreachable, requests still succeed.
- The Collector is bounded the same way: `memory_limiter` refuses, the exporter has a `timeout`.

## 9. Batches, jobs and consumers: span links

- A consumer that handles a batch of messages starts one span for the batch with a **span link** to each message's
  `traceparent`, or one span per message whose parent is that message's context. Never make the batch a child of
  the first message, and never one giant parent span with thousands of children.
- A scheduled job's run is its own trace; work it does on behalf of a stored request (the outbox poller) continues or
  links the stored context.

## 10. One instrumentation approach

Either the SDK with library bridges (a Keel Spring Boot server: Micrometer Tracing over the OpenTelemetry SDK, the
Micrometer OTLP registry and the Logback appender) or the OpenTelemetry Java agent, **never both**: together they
duplicate spans and metrics and propagate context twice. Never add `-javaagent` to a Keel server.

## Before you finish

1. `collector.yaml` validates in the pinned image (if you touched it).
2. `../dev.sh up`; send a request; in Grafana find its trace (Explore → Tempo, `service.name`), its logs with the same
   `trace_id` (Loki) and its `http_server_request_duration_seconds` series (Prometheus).
3. The component's telemetry and privacy tests pass.
