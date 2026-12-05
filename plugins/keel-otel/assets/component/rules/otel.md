---
paths: ["{{component}}/**"]
---

<!-- keel:begin otel-rules -->
# OpenTelemetry rules digest

- Apps send OTLP to this Collector, never to a backend directly; a backend swap is a change to `{{component}}/collector.yaml` `exporters` only.
- `collector.yaml` is code: `memory_limiter` first in every pipeline, `batch` last, `redaction` in between, the `health_check` extension on. Run `otelcol-contrib validate` (pinned image) after every edit.
- Semantic-convention names and units (`http.*`, `db.*`, `messaging.*`); never invent a name where a convention exists.
- Cardinality budget: no unbounded values (ids, emails, raw paths, query strings) as metric attributes; reach traces through exemplars where the exporter records them (Micrometer's OTLP registry does not), else Tempo search on `service.name` and `http.route`.
- Redaction happens in the app first; the Collector's `redaction` processor is the backstop. Never loosen it to pass PII or secrets.
- Telemetry fails open and stays bounded: async exporters, bounded queues, timeouts; the app never blocks on the Collector.
- The blocks between `keel:begin`/`keel:end` in `collector.yaml` are generated from `.keel/project.json`; edit outside them.

Load before editing (Skill tool, `keel-otel:<skill>`):

- Pipeline, signals, naming: `keel-otel:telemetry`
- Dashboards, alerts, SLOs: `keel-otel:dashboards-and-alerts`

Full rules: the keel-otel skills (listed in {{component}}/CLAUDE.md).
<!-- keel:end otel-rules -->
