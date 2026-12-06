# Dead letters

Alert `{{component}}-dead-letters` in the telemetry component's `grafana/alerting/infra.yaml` (`obs/` by default;
generated when this component reports to it): a `<topic>.dlq` topic received messages
(`kafka_partition_current_offset_ratio` rose). A consumer could not decode a record, or failed to handle it after its
retries, and set it aside. Nothing was lost: the original bytes are on the dead-letter topic, with the reason in its
headers.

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
4. Replay, byte for byte. Values are in the Confluent Avro wire format (a 0 byte, a 4-byte schema id, then Avro
   binary), so the console tools above are for inspection only: they treat each value as a line of text, and piping
   them into `kafka-console-producer.sh` corrupts the messages. Keel ships no replay tool; replay with a small one of
   your own that, for each record of `<topic>.dlq` in the range you choose:
   - reads key and value as `byte[]` (`ByteArrayDeserializer` for both, its own consumer group, manual commits);
   - sends the same key bytes and value bytes to `<topic>` (`ByteArraySerializer` for both), so each record lands on
     the same partition as the original and keeps its order per key;
   - copies the record's headers except the `kafka_dlt-*` ones (so `traceparent` and the producer's own headers go
     back as they were);
   - waits for each send to be acknowledged before committing its offset on the dead-letter topic.

   ```java
   for (ConsumerRecord<byte[], byte[]> dead : consumer.poll(Duration.ofSeconds(5))) {
       var replay = new ProducerRecord<>(topic, null, dead.key(), dead.value());
       dead.headers().forEach(h -> { if (!h.key().startsWith("kafka_dlt-")) replay.headers().add(h); });
       producer.send(replay).get();
   }
   consumer.commitSync();
   ```

   Run it only after the cause is fixed. Handlers are idempotent, so a message that was in fact handled is harmless.
   Record the replayed range: dead letters are kept 14 days, and nothing marks a message as replayed.

## Notes

<!-- Project-owned: what caused it last time, and how it was replayed. -->
