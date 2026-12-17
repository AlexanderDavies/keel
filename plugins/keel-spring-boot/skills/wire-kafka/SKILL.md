---
name: wire-kafka
description: Use when wiring a Spring Boot component to a Kafka (keel-kafka) component in a Keel project.
---

# Wire a Spring Boot server to Kafka

`<server>` is the Spring Boot folder and `<kafka>` the keel-kafka folder (usually `kafka`). `keel wiring record
<server> --to <kafka>` has already run (from `/keel-core:add-component`); if `keel state` does not show `<server>/`
with "events via `<kafka>/`", run it first. This is an ordinary reviewed change, done test-first, on the current branch.

Read the facts from `.keel/project.json`, never guess them:

| Fact | Where | Example |
|------|-------|---------|
| `<server>` | the folder: the default consumer group | `api` |
| `<app>` | `app_name` (`<app_pkg>`: the same with no `-`, for Avro namespaces) | `orders` |
| `<kafka port>` | `ports.<kafka>.kafka` | `9092` |
| `<registry port>` | `ports.<kafka>.schema_registry` | `8081` |
| `<image>`, `<registry image>` | `stacks.<kafka>.image`, `stacks.<kafka>.registry_image` | `apache/kafka:4.3.2`, `confluentinc/cp-schema-registry:8.3.3` |
| `<pkg>` | `base_pkg` | `com.example.orders` |

If `ports.<kafka>` is absent, stop and report that `<kafka>` was not added through `keel add-component`: never invent
its ports. A worked example (`api` wired to `kafka`, app `orders`) is in Keel's `tests/fixtures/wire-kafka/`. Its
literal values to substitute: `api` (`${KAFKA_CONSUMER_GROUP:api}`), `orders` (`<app>` in the topic
`orders.wiring.probe-sent`, `<app_pkg>` in the namespace `orders.wiring`), the package, the ports `9092` and `8081`,
and `kafka` in every `../kafka`, the Gradle snippets below included (`../<kafka>/schemas`).

## 1. Build (`build.gradle`)

Schemas live only in `../<kafka>/schemas`; classes are generated into `build/`, never committed, by Apache's own
compiler at the runtime's Avro version, skipped with no `.avsc`. Then a `Delete` task clears the old output (a delete
inside `onlyIf` escapes Gradle's up-to-date check, and the stale class survives). Inside `repositories {}`:

```groovy
    maven {
        url = 'https://packages.confluent.io/maven/'
        content { includeGroup 'io.confluent' }   // Confluent's Avro serializer, nothing else
    }
```

At top level right after `repositories {}`, before `dependencies {}` (it defines `avroVersion`):

```groovy
def avroVersion = '1.12.1'
def avroSchemas = file('../kafka/schemas')
def avroOut = layout.buildDirectory.dir('generated/sources/avro/main')
def hasSchemas = { avroSchemas.listFiles({ f -> f.name.endsWith('.avsc') } as FileFilter)?.length > 0 }
configurations {
    avroTools { transitive = false }   // its POM names test jars that don't exist; the jar is self-contained
}
dependencies {
    avroTools "org.apache.avro:avro-tools:${avroVersion}"
}
def dropAvro = tasks.register('dropGeneratedAvro', Delete) {
    description = 'Deletes the generated Avro classes once ../kafka/schemas has no .avsc.'
    delete avroOut
    onlyIf('../kafka/schemas has no .avsc') { !hasSchemas() }
}
def generateAvro = tasks.register('generateAvro', JavaExec) {
    description = 'Generates Java classes from ../kafka/schemas.'
    dependsOn dropAvro
    inputs.dir(avroSchemas).optional().withPathSensitivity(PathSensitivity.RELATIVE)
    outputs.dir(avroOut)
    classpath = configurations.avroTools
    mainClass = 'org.apache.avro.tool.Main'
    args = ['compile', '-string', 'schema', avroSchemas.path, avroOut.get().asFile.path]
    onlyIf('../kafka/schemas has an .avsc') { hasSchemas() }
    doFirst { avroOut.get().asFile.deleteDir() }   // only the current schemas' classes
}
sourceSets.main.java.srcDir(generateAvro.map { avroOut.get() })
tasks.named('checkstyleMain') { source = 'src/main/java' }   // generated code is not ours to style
```

and in `dependencies` (the starter and Testcontainers versions from the Boot BOM):

```groovy
    implementation 'org.springframework.boot:spring-boot-starter-kafka'
    implementation "org.apache.avro:avro:${avroVersion}"
    implementation 'io.confluent:kafka-avro-serializer:8.3.3'
    testImplementation 'org.springframework.boot:spring-boot-testcontainers'
    testImplementation 'org.testcontainers:testcontainers-kafka'
    testImplementation 'org.testcontainers:testcontainers-junit-jupiter'
```

Generated classes carry `@AvroGenerated`, which JaCoCo skips, so coverage is unchanged; their namespace
(`<app_pkg>.events`) is outside `<pkg>`, so ArchUnit ignores them.

## 2. Red: the wiring test

`<server>/src/integrationTest/java/<pkg path>/KafkaWiringIntegrationTest.java` (`extends IntegrationTestBase` if any):

- `@SpringBootTest(properties = "spring.kafka.consumer.properties.specific.avro.reader=false")`: the probe is a
  `GenericRecord` from a test schema with no generated class, so only this test's context reads values generically;
  the app's listeners keep `specific.avro.reader: true`. Never set it in `application.yml`.
- One `Network`; `new KafkaContainer("<image>").withListener("kafka:19092")` (`org.testcontainers.kafka`); a
  `GenericContainer` of `<registry image>` with `SCHEMA_REGISTRY_HOST_NAME` and
  `SCHEMA_REGISTRY_KAFKASTORE_BOOTSTRAP_SERVERS` = `PLAINTEXT://kafka:19092`, waiting on `GET /subjects` (30 s),
  `dependsOn` the broker, started in a static block. `@BeforeAll` creates `<app>.wiring.probe-sent` and its `.dlq`
  (the app never creates topics) and registers `<topic>-value` (the app never registers). A `@DynamicPropertySource`
  sets `spring.kafka.bootstrap-servers` and `spring.kafka.properties.schema.registry.url`.
- A nested `@TestConfiguration` `@KafkaListener` throws for the key `fails` (counting) and queues the rest.
- The app's `KafkaTemplate` sends `p-1`: it arrives with a `traceparent` header. It sends `fails`, and a raw producer
  sends the bytes `{1, 2, 3}` as `undecodable`. Reading both topics as bytes: the undecodable record is on `.dlq`
  byte for byte with `kafka_dlt-exception-fqcn` ending `DeserializationException`; `fails` is on `.dlq` with the
  same bytes as on the topic and `kafka_dlt-exception-cause-fqcn` `IllegalStateException`, after exactly 3 deliveries.
- Every wait is `Duration.ofSeconds(30)`; a timeout fails with `Missing after 30 s: ` and what was missing.

Run `./gradlew integrationTest` in `<server>`: it fails (no group id, no Avro serializer yet). Keep the output.

## 3. `application.yml`

Under `spring:` (after `threads:`), as the fixture's `application.yml`: `bootstrap-servers:
${KAFKA_BOOTSTRAP_SERVERS:localhost:<kafka port>}`, `schema.registry.url:
${SCHEMA_REGISTRY_URL:http://localhost:<registry port>}`; producer `acks: all`, `enable.idempotence: true`,
`max.block.ms: 10000`, `delivery.timeout.ms: 30000`, `request.timeout.ms: 10000` (below delivery, or sends fail),
`auto.register.schemas: false`, `use.latest.version: false`, String keys, `KafkaAvroSerializer` values; consumer
`group-id: ${KAFKA_CONSUMER_GROUP:<server>}`, `enable-auto-commit: false`, `auto-offset-reset: earliest`,
`isolation-level: read_committed`, `ErrorHandlingDeserializer` over `KafkaAvroDeserializer`, `specific.avro.reader:
true`; `listener.ack-mode: record`, `observation-enabled: true` on `listener` and `template`.

## 4. The error handler

`<pkg>/common/config/KafkaConfig.java`: a `DefaultErrorHandler(recoverer, backOff)` bean. `new
ExponentialBackOff(200L, 2.0)` with `setMaxAttempts(2)`: Spring counts retries, so three deliveries in all. The
`DeadLetterPublishingRecoverer` resolves `(r, e) -> new TopicPartition(r.topic() + ".dlq", r.partition())` and has two
templates, both built from `KafkaProperties.buildProducerProperties()`: `byte[].class` with a `ByteArraySerializer`
(undecodable records are republished as their raw bytes) and `Object.class` with the Avro serializer and
`value.subject.name.strategy` = a nested `DeadLetterSubjects` that maps `<topic>.dlq` to `<topic>-value`. Without it
the Avro template looks up `<topic>.dlq-value`, which nothing registers, the dead letter is never written and the
partition retries forever; the same without `<topic>.dlq` (no topic is auto-created), so never `--no-dlq` a topic a
wired consumer reads. No keys or values in logs: [send-logs](references/send-logs.md). Green: the test passes.

## 5. Check, notes and commit

- `./gradlew check` in `<server>` → `BUILD SUCCESSFUL` (Java 25 and a running Docker), with and without a schema in
  `../<kafka>/schemas`. `PingIntegrationTest` stays green with no broker: nothing in the app needs Kafka to start. If
  `spotlessCheck` fails, run `./gradlew spotlessApply` and check again.
- Add to the `## Project notes` section of `<server>/CLAUDE.md` (outside the `keel:` markers): events go through
  `../<kafka>`; topics are declared in `../<kafka>/topics.sh` and schemas live in `../<kafka>/schemas`, never here;
  the local ports, the three variables, `../dev.sh up`; three deliveries then `.dlq`; the test needs Docker.
- `keel-specs check` → OK. Commit as the caller says (`/keel-core:add-component`: `feat: wire <server> to <kafka>`).

## Red flags

| Thought | Reality |
|---------|---------|
| "Copy the `.avsc` into the server" | `../<kafka>/schemas` is the one copy; the build generates from it |
| "Turn on `auto.register.schemas` to make the test pass" | Only `<kafka>` registers; the test registers its probe itself |
| "`setMaxAttempts(3)` means three tries" | It counts retries: 2 retries = 3 deliveries |
