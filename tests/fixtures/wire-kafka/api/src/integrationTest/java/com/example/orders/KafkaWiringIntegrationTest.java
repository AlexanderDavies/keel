package com.example.orders;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.catchThrowable;
import static org.assertj.core.api.Assertions.fail;

import io.confluent.kafka.schemaregistry.avro.AvroSchema;
import io.confluent.kafka.schemaregistry.client.CachedSchemaRegistryClient;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.stream.Stream;
import org.apache.avro.Schema;
import org.apache.avro.generic.GenericData;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.admin.AdminClient;
import org.apache.kafka.clients.admin.NewTopic;
import org.apache.kafka.clients.consumer.ConsumerConfig;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.apache.kafka.clients.consumer.KafkaConsumer;
import org.apache.kafka.clients.producer.KafkaProducer;
import org.apache.kafka.clients.producer.ProducerConfig;
import org.apache.kafka.clients.producer.ProducerRecord;
import org.apache.kafka.common.header.Header;
import org.apache.kafka.common.serialization.ByteArrayDeserializer;
import org.apache.kafka.common.serialization.ByteArraySerializer;
import org.apache.kafka.common.serialization.StringDeserializer;
import org.apache.kafka.common.serialization.StringSerializer;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.logging.LogLevel;
import org.springframework.boot.logging.LoggingSystem;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.test.system.CapturedOutput;
import org.springframework.boot.test.system.OutputCaptureExtension;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.containers.Network;
import org.testcontainers.containers.wait.strategy.Wait;
import org.testcontainers.kafka.KafkaContainer;

/**
 * Proves the wiring against the images {@code ../kafka} runs: the app's template sends an Avro
 * record that its listener container receives with a {@code traceparent} header; a record the
 * listener keeps failing is delivered three times, then dead-lettered with its original bytes and
 * the reason; undecodable bytes are dead-lettered at once, byte for byte. The probe sends a {@code
 * GenericRecord} built from a test schema, so this context alone reads values generically ({@code
 * specific.avro.reader=false}): the app's own listeners read the classes generated from {@code
 * ../kafka/schemas}. A send Kafka refuses is logged by topic and cause only, never its key or
 * value.
 */
@ExtendWith(OutputCaptureExtension.class)
@SpringBootTest(properties = "spring.kafka.consumer.properties.specific.avro.reader=false")
class KafkaWiringIntegrationTest {

  static final String TOPIC = "orders.wiring.probe-sent";
  static final String DLQ = TOPIC + ".dlq";
  static final Duration WAIT = Duration.ofSeconds(30);
  static final Network NETWORK = Network.newNetwork();
  static final KafkaContainer KAFKA =
      new KafkaContainer("apache/kafka:4.3.2").withNetwork(NETWORK).withListener("kafka:19092");
  static final GenericContainer<?> REGISTRY =
      new GenericContainer<>("confluentinc/cp-schema-registry:8.3.3")
          .withNetwork(NETWORK)
          .withExposedPorts(8081)
          .withEnv("SCHEMA_REGISTRY_HOST_NAME", "registry")
          .withEnv("SCHEMA_REGISTRY_KAFKASTORE_BOOTSTRAP_SERVERS", "PLAINTEXT://kafka:19092")
          .waitingFor(Wait.forHttp("/subjects").forStatusCode(200).withStartupTimeout(WAIT))
          .dependsOn(KAFKA);
  static final Schema SCHEMA =
      new Schema.Parser()
          .parse(
              "{\"type\":\"record\",\"name\":\"ProbeSent\",\"namespace\":\"orders.wiring\","
                  + "\"fields\":[{\"name\":\"id\",\"type\":\"string\"}]}");
  static final BlockingQueue<ConsumerRecord<String, Object>> RECEIVED = new LinkedBlockingQueue<>();
  static final AtomicInteger FAILING_DELIVERIES = new AtomicInteger();

  static {
    REGISTRY.start();
  }

  @Autowired KafkaTemplate<Object, Object> template;

  @BeforeAll
  static void topicsAndSchema() throws Exception {
    try (AdminClient admin =
        AdminClient.create(Map.of("bootstrap.servers", KAFKA.getBootstrapServers()))) {
      admin
          .createTopics(List.of(new NewTopic(TOPIC, 1, (short) 1), new NewTopic(DLQ, 1, (short) 1)))
          .all()
          .get(WAIT.toSeconds(), TimeUnit.SECONDS);
    }
    new CachedSchemaRegistryClient(registryUrl(), 10)
        .register(TOPIC + "-value", new AvroSchema(SCHEMA));
  }

  static String registryUrl() {
    return "http://" + REGISTRY.getHost() + ":" + REGISTRY.getMappedPort(8081);
  }

  @DynamicPropertySource
  static void kafka(DynamicPropertyRegistry registry) {
    registry.add("spring.kafka.bootstrap-servers", KAFKA::getBootstrapServers);
    registry.add(
        "spring.kafka.properties.schema.registry.url", KafkaWiringIntegrationTest::registryUrl);
  }

  @TestConfiguration
  static class Probe {
    @KafkaListener(topics = TOPIC)
    void on(ConsumerRecord<String, Object> record) {
      if ("fails".equals(record.key())) {
        FAILING_DELIVERIES.incrementAndGet();
        throw new IllegalStateException("probe failure");
      }
      RECEIVED.add(record);
    }
  }

  @Test
  void recordsRoundTripWithTraceContextAndFailuresGoToTheDeadLetterTopic() throws Exception {
    template.send(TOPIC, "p-1", probe("p-1")).get(WAIT.toSeconds(), TimeUnit.SECONDS);
    ConsumerRecord<String, Object> got = RECEIVED.poll(WAIT.toSeconds(), TimeUnit.SECONDS);
    if (got == null) {
      fail("Missing after 30 s: the probe record on " + TOPIC);
    }
    assertThat(((GenericRecord) got.value()).get("id")).hasToString("p-1");
    assertThat(got.headers().lastHeader("traceparent")).as("traceparent header").isNotNull();

    template.send(TOPIC, "fails", probe("fails")).get(WAIT.toSeconds(), TimeUnit.SECONDS);
    try (KafkaProducer<String, byte[]> raw =
        new KafkaProducer<>(
            Map.of(
                ProducerConfig.BOOTSTRAP_SERVERS_CONFIG, KAFKA.getBootstrapServers(),
                ProducerConfig.KEY_SERIALIZER_CLASS_CONFIG, StringSerializer.class,
                ProducerConfig.VALUE_SERIALIZER_CLASS_CONFIG, ByteArraySerializer.class))) {
      raw.send(new ProducerRecord<>(TOPIC, "undecodable", new byte[] {1, 2, 3}))
          .get(WAIT.toSeconds(), TimeUnit.SECONDS);
    }

    Map<String, ConsumerRecord<String, byte[]>> read =
        read(TOPIC + "/fails", DLQ + "/fails", DLQ + "/undecodable");
    ConsumerRecord<String, byte[]> undecodable = read.get(DLQ + "/undecodable");
    assertThat(undecodable.value()).containsExactly(1, 2, 3);
    assertThat(header(undecodable, "kafka_dlt-exception-fqcn"))
        .endsWith("DeserializationException");
    ConsumerRecord<String, byte[]> failed = read.get(DLQ + "/fails");
    assertThat(failed.value()).isEqualTo(read.get(TOPIC + "/fails").value());
    assertThat(header(failed, "kafka_dlt-exception-cause-fqcn"))
        .isEqualTo(IllegalStateException.class.getName());
    assertThat(FAILING_DELIVERIES).as("deliveries of a failing record").hasValue(3);
  }

  @Test
  void failedSendLogsNoKeyOrValue(CapturedOutput output) {
    String key = "key-" + UUID.randomUUID();
    String marker = "value-" + UUID.randomUUID();
    // Over the producer's 1 MiB request limit, so Kafka refuses it at once.
    GenericRecord oversized = probe(marker + "x".repeat(2 * 1024 * 1024));
    LoggingSystem logging = LoggingSystem.get(getClass().getClassLoader());
    logging.setLogLevel("org.springframework.kafka", LogLevel.DEBUG);
    try {
      catchThrowable(
          () -> template.send(TOPIC, key, oversized).get(WAIT.toSeconds(), TimeUnit.SECONDS));
    } finally {
      logging.setLogLevel("org.springframework.kafka", null);
    }

    assertThat(output.getAll())
        .as("the listener and Spring Kafka's DEBUG line log the failure")
        .contains("RecordTooLargeException")
        .contains("Failed to send: ");
    assertThat(output.getAll()).doesNotContain(key).doesNotContain(marker);
  }

  private static GenericRecord probe(String id) {
    GenericRecord value = new GenericData.Record(SCHEMA);
    value.put("id", id);
    return value;
  }

  private static String header(ConsumerRecord<String, byte[]> record, String name) {
    Header header = record.headers().lastHeader(name);
    assertThat(header).as(name + " header on " + record.key()).isNotNull();
    return new String(header.value(), StandardCharsets.UTF_8);
  }

  /** Reads both topics as bytes until every {@code <topic>/<key>} has arrived, for at most 30 s. */
  private static Map<String, ConsumerRecord<String, byte[]>> read(String... wanted) {
    Map<String, ConsumerRecord<String, byte[]>> found = new HashMap<>();
    try (KafkaConsumer<String, byte[]> consumer =
        new KafkaConsumer<>(
            Map.of(
                ConsumerConfig.BOOTSTRAP_SERVERS_CONFIG,
                KAFKA.getBootstrapServers(),
                ConsumerConfig.GROUP_ID_CONFIG,
                "wiring-probe-reader",
                ConsumerConfig.AUTO_OFFSET_RESET_CONFIG,
                "earliest",
                ConsumerConfig.KEY_DESERIALIZER_CLASS_CONFIG,
                StringDeserializer.class,
                ConsumerConfig.VALUE_DESERIALIZER_CLASS_CONFIG,
                ByteArrayDeserializer.class))) {
      consumer.subscribe(List.of(TOPIC, DLQ));
      long deadline = System.nanoTime() + WAIT.toNanos();
      while (!found.keySet().containsAll(List.of(wanted)) && System.nanoTime() < deadline) {
        long left = Math.max(1, (deadline - System.nanoTime()) / 1_000_000);
        for (ConsumerRecord<String, byte[]> record :
            consumer.poll(Duration.ofMillis(Math.min(1000, left)))) {
          found.put(record.topic() + "/" + record.key(), record);
        }
      }
    }
    List<String> missing = Stream.of(wanted).filter(k -> !found.containsKey(k)).toList();
    if (!missing.isEmpty()) {
      fail("Missing after 30 s: " + missing);
    }
    return found;
  }
}
