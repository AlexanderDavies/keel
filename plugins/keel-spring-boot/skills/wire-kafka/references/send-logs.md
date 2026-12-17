# Sends log no key or value

A Kafka key is an entity id (often a user's) and the value is the payload, so neither belongs in a log line
(`keel-kafka:producers-and-consumers` §1). Spring Kafka logs both by default, in two places.

## In `KafkaConfig.java`

- A bean `ProducerListener<Object, Object> kafkaProducerListener()`: a `LoggingProducerListener` with
  `setIncludeContents(false)`. Boot's template uses it in place of its own, which logs a failed send's key and value.
  Give it to each dead-letter template with `.setProducerListener(...)`: `new KafkaTemplate<>` starts with the
  default, and so does any typed `KafkaTemplate` the app builds itself.
- A static block that sets `KafkaUtils.setProducerRecordFormatter(r -> r.topic())`. `KafkaTemplate`'s DEBUG and
  TRACE lines ("Failed to send", "Sending", "Sent ok") otherwise print `ProducerRecord::toString`, key and value
  included. No partition is chosen before a send, so print the topic alone.
- `DefaultKafkaProducerFactory`'s own TRACE lines print records whatever the formatter: never turn on TRACE for
  `org.springframework.kafka.core` outside a developer's machine.

## In `KafkaWiringIntegrationTest`

`failedSendLogsNoKeyOrValue`, with `@ExtendWith(OutputCaptureExtension.class)` on the class: set
`org.springframework.kafka` to DEBUG through `LoggingSystem` (reset in `finally`), send a probe over the 1 MiB
request limit under a random key with a random marker leading its value, and catch the failure (Kafka refuses it at
once). The captured output contains `RecordTooLargeException` and `Failed to send: `, and neither the key nor the
marker. Without the listener and the formatter it fails on the key.
