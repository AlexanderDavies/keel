# Telemetry examples

Sketches for `keel-otel:telemetry`; adapt names to the project. Spring Boot wiring itself (properties, beans, the
Logback appender) is in `keel-spring-boot:observability`.

## Tail sampling in a production Collector

Not for the local `obs/` stack, which keeps every trace. The processor sits between `redaction` and `batch`, in the
traces pipeline only:

```yaml
processors:
  tail_sampling:
    decision_wait: 10s
    num_traces: 50000
    policies:
      - name: errors
        type: status_code
        status_code: {status_codes: [ERROR]}
      - name: slow
        type: latency
        latency: {threshold_ms: 500}
      - name: baseline
        type: probabilistic
        probabilistic: {sampling_percentage: 10}

service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, resource_detection, redaction, tail_sampling, batch]
      exporters: [otlp_http]
```

A trace is kept when any policy keeps it. With more than one Collector, a first tier with the `loadbalancing`
exporter (`routing_key: traceID`) sends all of a trace's spans to the same second-tier Collector.

## The outbox carries `traceparent`

Write the current context with the row, in the use case's transaction:

```sql
ALTER TABLE outbox ADD COLUMN traceparent text CHECK (length(traceparent) <= 55);
```

```java
// In the transaction that saves the aggregate.
var carrier = new HashMap<String, String>();
W3CTraceContextPropagator.getInstance().inject(Context.current(), carrier, Map::put);
outbox.insert(event, carrier.get("traceparent"));
```

The poller restores it as the parent of its publish span, so the producer's trace continues into Kafka and the
consumer (the Kafka instrumentation injects the publish span's `traceparent` into the record headers):

```java
static final TextMapGetter<Map<String, String>> MAP = new TextMapGetter<>() {
    public Iterable<String> keys(Map<String, String> carrier) { return carrier.keySet(); }
    public String get(Map<String, String> carrier, String key) { return carrier == null ? null : carrier.get(key); }
};

Context parent = row.traceparent() == null ? Context.root()
    : W3CTraceContextPropagator.getInstance().extract(Context.root(), Map.of("traceparent", row.traceparent()), MAP);
Span span = tracer.spanBuilder("send " + topic).setSpanKind(SpanKind.PRODUCER).setParent(parent).startSpan();
try (Scope ignored = span.makeCurrent()) {
    kafkaTemplate.send(topic, row.key(), row.payload()).get(5, TimeUnit.SECONDS);
} finally {
    span.end();
}
```

## A batch consumer links, it does not parent

```java
static final TextMapGetter<Headers> HEADERS = new TextMapGetter<>() {
    public Iterable<String> keys(Headers headers) {
        var keys = new ArrayList<String>();
        headers.forEach(h -> keys.add(h.key()));
        return keys;
    }
    public String get(Headers headers, String key) {
        Header header = headers == null ? null : headers.lastHeader(key);
        return header == null ? null : new String(header.value(), StandardCharsets.UTF_8);
    }
};

void onBatch(List<ConsumerRecord<String, OrderPlaced>> records) {
    var builder = tracer.spanBuilder("process " + topic).setSpanKind(SpanKind.CONSUMER)
        .setAttribute("messaging.batch.message_count", records.size());
    for (var record : records) {
        var linked = Span.fromContext(propagator.extract(Context.root(), record.headers(), HEADERS)).getSpanContext();
        if (linked.isValid()) builder.addLink(linked);
    }
    Span span = builder.startSpan();
    try (Scope ignored = span.makeCurrent()) {
        handle(records);
    } finally {
        span.end();
    }
}
```

`propagator` is `openTelemetry.getPropagators().getTextMapPropagator()`. Each producer's trace now shows the batch
that handled its message, and the batch span shows every message it took, without one trace swallowing the others.

## Metric attributes within budget

| Attribute | Values | Fine? |
|-----------|--------|-------|
| `http.route` | `/orders/{id}` and the other route templates | Yes: one per route |
| `http.response.status_code` | the codes the service returns | Yes |
| `outcome` | `placed`, `rejected`, `failed` | Yes: a closed set |
| `url.path` | `/orders/8f14e45f…` | No: one series per order; it belongs on the span |
| `user.id`, `user.email` | one per user | No: unbounded, and personal data |
