## 18. Testing — TDD on real infrastructure

### 18.1 Why integration tests first
They exercise controller → use case → port → adapter → infrastructure and catch schema drift, serialisation,
transaction, retry, pool, and propagation bugs that mocks hide. With singleton containers they stay fast. The
domain still gets exhaustive unit tests.

### 18.2 The loop
1. **Red:** a failing `@SpringBootTest` driving the outermost boundary, asserting response + DB state +
   outbound event/call.
2. **Green:** minimum code; unit-TDD new domain rules inside this step.
3. **Refactor**, still green.
4. **Next:** error paths, concurrency, resilience.

### 18.3 Containers

| Dependency | Container | Notes |
|------------|-----------|-------|
| Postgres | `PostgreSQLContainer` | Real Flyway migrations |
| Kafka + Schema Registry | `KafkaContainer` (`apache/kafka:4.3.2`) + a `GenericContainer` on `confluentinc/cp-schema-registry:8.3.3`, on one `Network` | Real topics, Avro, consumer, dead letters |
| Keycloak | `KeycloakContainer` (`quay.io/keycloak/keycloak:26.8.2`, Testcontainers Keycloak module) | Imports `../iam/realm/*.json`; real tokens through the token helper `wire-keycloak` adds |
| Object storage | MinIO / LocalStack | Real SDK |
| HTTP downstream | `WireMockContainer` | One per downstream |

### 18.4 WireMock as a container

```java
@SpringBootTest(webEnvironment = RANDOM_PORT)
@ActiveProfiles("integration-test")
class PlaceOrderIntegrationTest extends IntegrationTestBase {

    @Test
    void validOrder_isCharged_persistedAndPublished() {
        PAYMENTS.stubFor(post(urlEqualTo("/charge"))
            .willReturn(okJson("""
                { "chargeId": "ch_123", "status": "AUTHORISED" }
                """)));

        client.post().uri("/v1/orders")
            .headers(h -> { h.setBearerAuth(tokenFor("alice")); h.set("Idempotency-Key", KEY); })
            .body(samplePlaceOrderPayload())
            .exchange()
            .expectStatus().isCreated();

        assertThat(orders.findLatestForCustomer(subOf("alice")).orElseThrow().status())
            .isEqualTo(OrderStatus.PLACED);
        PAYMENTS.verify(postRequestedFor(urlEqualTo("/charge"))
            .withRequestBody(matchingJsonPath("$.amount", equalTo("100.00")))
            .withHeader("traceparent", matching(".+")));
        await().atMost(Duration.ofSeconds(5)).untilAsserted(() ->
            assertThat(kafkaConsumer.poll("<app>.orders.events"))
                .anySatisfy(rec -> assertThat(rec.key()).isEqualTo(subOf("alice"))));
    }

    @Test
    void paymentsReturns5xxRepeatedly_returns503_noOrderPersisted() {
        PAYMENTS.stubFor(post(urlEqualTo("/charge")).willReturn(serverError().withBody("internal detail")));

        client.post().uri("/v1/orders")
            .headers(h -> { h.setBearerAuth(tokenFor("alice")); h.set("Idempotency-Key", KEY); })
            .body(samplePlaceOrderPayload())
            .exchange()
            .expectStatus().isEqualTo(503)
            .expectBody()
            .jsonPath("$.errors[0].code").isEqualTo("DEPENDENCY_UNAVAILABLE")
            .jsonPath("$.errors[0].message").value(m -> assertThat(m.toString()).doesNotContain("internal detail"));

        PAYMENTS.verify(3, postRequestedFor(urlEqualTo("/charge")));
        assertThat(orders.findLatestForCustomer(subOf("alice"))).isEmpty();
    }
}
```

### 18.5 Singleton containers

```java
abstract class IntegrationTestBase {
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("postgres:16-alpine");
    static final Network NETWORK = Network.newNetwork();
    static final KafkaContainer KAFKA = new KafkaContainer("apache/kafka:4.3.2")    // org.testcontainers.kafka
        .withNetwork(NETWORK).withListener("kafka:19092");
    static final GenericContainer<?> REGISTRY = new GenericContainer<>("confluentinc/cp-schema-registry:8.3.3")
        .withNetwork(NETWORK).withExposedPorts(8081)
        .withEnv("SCHEMA_REGISTRY_HOST_NAME", "registry")
        .withEnv("SCHEMA_REGISTRY_KAFKASTORE_BOOTSTRAP_SERVERS", "PLAINTEXT://kafka:19092")
        .waitingFor(Wait.forHttp("/subjects")).dependsOn(KAFKA);
    static final KeycloakContainer KEYCLOAK = new KeycloakContainer("quay.io/keycloak/keycloak:26.8.2")
        .withCopyFileToContainer(MountableFile.forHostPath("../iam/realm/<app>-realm.json"),
                                 "/opt/keycloak/data/import/<app>-realm.json")
        .withCopyFileToContainer(MountableFile.forHostPath("../iam/realm/<app>-users-0.json"),
                                 "/opt/keycloak/data/import/<app>-users-0.json");
    static final WireMockContainer PAYMENTS = new WireMockContainer("wiremock/wiremock:3.9.1");

    static { Startables.deepStart(POSTGRES, KAFKA, REGISTRY, KEYCLOAK, PAYMENTS).join(); }

    @DynamicPropertySource
    static void props(DynamicPropertyRegistry r) {
        r.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        r.add("spring.datasource.username", POSTGRES::getUsername);
        r.add("spring.datasource.password", POSTGRES::getPassword);
        r.add("spring.kafka.bootstrap-servers", KAFKA::getBootstrapServers);
        r.add("spring.kafka.properties.schema.registry.url",
              () -> "http://" + REGISTRY.getHost() + ":" + REGISTRY.getMappedPort(8081));
        r.add("spring.security.oauth2.resourceserver.jwt.issuer-uri",
              () -> KEYCLOAK.getAuthServerUrl() + "/realms/<app>");
        r.add("spring.security.oauth2.resourceserver.jwt.jwk-set-uri",
              () -> KEYCLOAK.getAuthServerUrl() + "/realms/<app>/protocol/openid-connect/certs");
        r.add("app.payments.base-url", PAYMENTS::getBaseUrl);
    }

    @Autowired protected RestTestClient client;
    @Autowired protected OrderRepositoryPort orders;
    @Autowired protected KafkaTestConsumer kafkaConsumer;
}
```

### 18.6 Reset between tests

| Resource | Reset |
|----------|-------|
| Database | `TRUNCATE` all tables in `@AfterEach` |
| Kafka | Fresh consumer group per class |
| WireMock | `resetAll()` — stubs **and** request journal |
| Circuit breakers | Reset to `CLOSED` in `@AfterEach` |
| Outbox / lock tables | `TRUNCATE` |

### 18.7 Rules — non-negotiable
1. Red first.
2. Assert outcomes (response, row, event), not call sequences.
3. Real infrastructure in containers.
4. `@MockBean` only for clock, randomness, secret manager, OS identity.
5. Mocking a repository, listener, or HTTP client is a smell — use a container.
6. Pinned-thread tracing on in the test JVM.
7. Slow suite → suspect pool exhaustion or pinning first.
8. Assert sensitive values are **absent** from outbound payloads and error bodies.
9. Auth tests use real IdP-issued tokens.

### 18.8 Integration vs unit

| Coverage | Integration | Unit |
|----------|-------------|------|
| Routing, validation, auth | ✓ | |
| Orchestration, SQL, serialisation | ✓ | |
| Retry, breaker, lock, transaction | ✓ | |
| Events, headers, downstream contract | ✓ | |
| Resilience aspect wiring & order | ✓ (context test) | |
| Domain invariants, value objects, algorithms | | ✓ exhaustive |

Don't duplicate across tiers.

### 18.9 Pitfalls — refuse them
- Mocking the database "for speed" — tune the container instead.
- Skipping the test for a new branch.
- Stale WireMock stubs — `resetAll()`.
- CI-only failures — start containers in the base class.
- Not asserting the request body — contract drift goes silent.
- Opaque failures — messages, container logs, and captured requests should reveal the bug in a minute.

### 18.10 Naming & scenario tags
`state_action_outcome` (root §7.5). Every test that proves a spec scenario carries its tag, so
`specs.py coverage` can find it:

```java
@Test @Tag("spec:order-placement/replayed-request-returns-the-same-order")
void sameIdempotencyKey_twice_oneOrderExists() { ... }
```

Karate scenarios carry the same as a Gherkin tag: `@spec:order-placement/replayed-request-returns-the-same-order`.
