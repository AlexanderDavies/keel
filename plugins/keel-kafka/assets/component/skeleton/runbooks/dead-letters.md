# Dead letters

Alert `kafka-dead-letters` in `obs/grafana/alerting/infra.yaml` (generated when this component reports to `obs`): a
`<topic>.dlq` topic received messages (`kafka_partition_current_offset_ratio` rose). A consumer could not decode a
record, or failed to handle it after its retries, and set it aside. Nothing was lost: the original bytes are on the
dead-letter topic, with the reason in its headers.

## What to do

All commands run from this folder.

1. Read the dead letters with their headers (`kafka_dlt-exception-fqcn`, `kafka_dlt-exception-message`,
   `kafka_dlt-original-topic`, `kafka_dlt-original-partition`, `kafka_dlt-original-offset`):

   ```
   docker compose exec broker /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server broker:29092 \
     --topic <topic>.dlq --from-beginning --timeout-ms 10000 \
     --property print.headers=true --property print.key=true --property print.offset=true
   ```

2. Find the cause: `DeserializationException` means the bytes don't match the registered schema (a producer bypassing
   the serializer, or a schema registered out of band); any other exception is a handler failure: look up its trace
   in Grafana by the record's `traceparent` header.
3. Fix the cause first (deploy the handler fix, or correct the producer). Replaying before that only sends the
   messages back to the dead-letter topic.
4. Replay: copy the dead letters back to the original topic with their keys, so each lands on the same partition and
   keeps its order per key. Handlers are idempotent, so a message that was in fact handled is harmless.

   ```
   docker compose exec broker sh -c '/opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server broker:29092 \
     --topic <topic>.dlq --from-beginning --timeout-ms 10000 --property print.key=true \
     --property key.separator="|" --value-deserializer org.apache.kafka.common.serialization.ByteArrayDeserializer |
     /opt/kafka/bin/kafka-console-producer.sh --bootstrap-server broker:29092 --topic <topic> \
     --property parse.key=true --property key.separator="|"'
   ```

   The console tools carry text lines, so this round-trips text-safe bytes only; Avro values with binary content
   need a small replay tool (consume `byte[]` from `<topic>.dlq`, produce the same key and bytes to `<topic>`).
   Record the replayed range: dead letters are kept 14 days, and nothing marks a message as replayed.

## Notes

<!-- Project-owned: what caused it last time, and how it was replayed. -->
