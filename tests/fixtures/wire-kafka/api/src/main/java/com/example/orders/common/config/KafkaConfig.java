package com.example.orders.common.config;

import io.confluent.kafka.schemaregistry.ParsedSchema;
import io.confluent.kafka.serializers.AbstractKafkaSchemaSerDeConfig;
import io.confluent.kafka.serializers.subject.strategy.SubjectNameStrategy;
import java.util.LinkedHashMap;
import java.util.Map;
import org.apache.kafka.clients.producer.ProducerConfig;
import org.apache.kafka.common.TopicPartition;
import org.apache.kafka.common.serialization.ByteArraySerializer;
import org.springframework.boot.kafka.autoconfigure.KafkaProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.kafka.core.DefaultKafkaProducerFactory;
import org.springframework.kafka.core.KafkaOperations;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.kafka.listener.DeadLetterPublishingRecoverer;
import org.springframework.kafka.listener.DefaultErrorHandler;
import org.springframework.util.backoff.ExponentialBackOff;

/**
 * A record whose handler fails is delivered three times in all (200 ms, then 400 ms apart), then
 * published to {@code <topic>.dlq} on the same partition with the reason in {@code kafka_dlt-*}
 * headers. A record that cannot be deserialized is not retried: its original bytes go to the
 * dead-letter topic at once.
 */
@Configuration
public class KafkaConfig {

  /** Retries after the first delivery: three deliveries in all. */
  static final int RETRIES = 2;

  @Bean
  DefaultErrorHandler kafkaErrorHandler(KafkaProperties properties) {
    Map<String, Object> raw = new LinkedHashMap<>(properties.buildProducerProperties());
    raw.put(ProducerConfig.VALUE_SERIALIZER_CLASS_CONFIG, ByteArraySerializer.class);
    Map<String, Object> avro = new LinkedHashMap<>(properties.buildProducerProperties());
    avro.put(AbstractKafkaSchemaSerDeConfig.VALUE_SUBJECT_NAME_STRATEGY, DeadLetterSubjects.class);
    Map<Class<?>, KafkaOperations<?, ?>> templates = new LinkedHashMap<>();
    templates.put(byte[].class, new KafkaTemplate<>(new DefaultKafkaProducerFactory<>(raw)));
    templates.put(Object.class, new KafkaTemplate<>(new DefaultKafkaProducerFactory<>(avro)));
    DeadLetterPublishingRecoverer recoverer =
        new DeadLetterPublishingRecoverer(
            templates, (r, e) -> new TopicPartition(r.topic() + ".dlq", r.partition()));
    ExponentialBackOff backOff = new ExponentialBackOff(200L, 2.0);
    backOff.setMaxAttempts(RETRIES);
    return new DefaultErrorHandler(recoverer, backOff);
  }

  /**
   * A dead letter is written with its topic's own schema: {@code <topic>.dlq} uses the subject
   * {@code <topic>-value}, since only {@code ../kafka} registers schemas and it registers no {@code
   * .dlq} subject.
   */
  public static final class DeadLetterSubjects implements SubjectNameStrategy {
    @Override
    public void configure(Map<String, ?> configs) {}

    @Override
    public String subjectName(String topic, boolean isKey, ParsedSchema schema) {
      String source = topic.endsWith(".dlq") ? topic.substring(0, topic.length() - 4) : topic;
      return source + (isKey ? "-key" : "-value");
    }
  }
}
