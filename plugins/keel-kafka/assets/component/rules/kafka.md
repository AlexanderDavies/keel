---
paths: ["{{component}}/**"]
---

<!-- keel:begin kafka-rules -->
# Kafka rules digest

- Topics are code, declared only in `{{component}}/topics.sh` with partitions, retention and cleanup; the broker never auto-creates one. Removing a line never deletes the topic.
- Names are `{{app_name}}.<domain>.<event>`: lower kebab-case parts, no `_`, the event a past-tense fact (`order-placed`). Every topic gets `<topic>.dlq` unless `--no-dlq`; add `.retry` topics only when a consumer uses them.
- Key by the entity whose order matters (`--key orderId`); order holds only within a partition. Size partitions up front: raising them later moves keys. Never key by personal data.
- One Avro schema per topic value in `{{component}}/schemas/`, the only copy; servers generate classes from it. Producers never register schemas (`auto.register.schemas=false`); `../dev.sh up` and CI do.
- Every subject is `BACKWARD_TRANSITIVE`, checked by `dev.sh up` against the local registry and by CI against the schema's git history.
- Evolve by adding fields with defaults; never rename or retype a field. A breaking change is a new topic (or versioned event name) plus a migration.
- `lib/topics-lib.sh` is Keel's and `keel upgrade` replaces it; run `sh lib/topics-lib.sh check {{app_name}}` after editing `topics.sh` or `schemas/`.

Load before editing (Skill tool, `keel-kafka:<skill>`):

- Topics, schemas: `keel-kafka:topics-and-schemas`
- Producers, consumers: `keel-kafka:producers-and-consumers`

Full rules: the keel-kafka skills (listed in {{component}}/CLAUDE.md).
<!-- keel:end kafka-rules -->
