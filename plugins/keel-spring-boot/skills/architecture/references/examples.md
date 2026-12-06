## 1. Architectural principles

### 1.1 Hexagonal (Ports & Adapters)
- The domain has **zero infrastructure dependencies** — no Spring, Jackson, JDBC, `@Component`, or
  `CompletableFuture` in public signatures. Plain Java + SLF4J. Enforced by ArchUnit (§2.4).
- **Dependency direction:** domain ← use cases (depend on ports) ← adapters (implement ports).
- Driving adapters: REST controllers, WebSocket handlers, queue listeners, scheduled jobs.
- Driven adapters: repositories, HTTP clients, event publishers.
- **Ports are owned by the inner layers; adapters implement them in the outer layer.**

### 1.2 DDD — rich, not anemic
- Domain objects carry behaviour; methods enforce invariants; callers tell, don't ask.
- No setters for rule-bearing state. Aggregates transition their own children.
- **Inner classes on the aggregate** group cohesive behaviour (§5.3).

### 1.3 TDD is the inner loop
Every production change is preceded by a failing test. The primary surface is integration tests on real
infrastructure in containers; domain logic is also unit-TDD'd (§18).

### 1.4 BDD is the documentation layer
Karate features sit on top of the TDD loop as living documentation: use-case features and user-journey
features (§18.11). Gherkin doubles as context for future AI sessions.

### 1.5 Domain events decouple side effects
Aggregates publish events; side effects run **after** the aggregate is durably saved (§6.2); a new side effect
never edits the aggregate (§11).

### 1.6 Reliability and observability are architecture
Every outbound dependency has an explicit failure policy (§10) and every flow is traceable (§15) from the first
feature.

## 2. Project layout & naming

### 2.1 Layout

```
server/
├── build.gradle                 # source sets, quality gates, pinned versions
├── config/checkstyle/
├── scripts/smoke.sh             # end-to-end smoke against dev.sh
├── Dockerfile                   # §20.1
├── src/
│   ├── main/
│   │   ├── java/<base-pkg>/
│   │   │   ├── domain/            # Pure domain
│   │   │   ├── port/output/       # Output port interfaces
│   │   │   ├── adapter/
│   │   │   │   ├── input/         # rest/, websocket/, messaging/, scheduled/
│   │   │   │   └── output/        # database/, externalapi/, kafka/
│   │   │   ├── usecase/           # Application services (commands)
│   │   │   │   └── query/         # Query use cases + projection records
│   │   │   ├── domain/event/      # Event orchestrator + processors (infra-aware)
│   │   │   └── common/            # config/, exception/, observability/
│   │   └── resources/application.yml
│   ├── test/                      # Unit tests + ArchUnit
│   ├── integrationTest/           # @SpringBootTest + Testcontainers + WireMock (§18)
│   └── componentTest/             # Karate BDD (§18.11)
└── README.md
```

Migrations live in the wired Postgres component's `migrations/` and are consumed by the server's Flyway — never
copied (§9.1).
Avro schemas live in the Kafka component's `schemas/`; the server generates classes from `../kafka/schemas` at build
time and commits none (§11.5).

### 2.2 Packages

```
<base-pkg>
├── domain           # Pure business logic
├── port.output      # Output ports
├── adapter.input    # Driving adapters
├── adapter.output   # Driven adapters
├── usecase          # Application services (commands)
├── usecase.query    # Query use cases, projection records
├── domain.event     # Event orchestration (uses Spring)
└── common           # Config, exceptions, observability
```

### 2.3 File-suffix conventions — **enforce these**

| Type | Suffix | Example |
|------|--------|---------|
| Output port | `Port` | `OrderRepositoryPort` |
| Query port | `QueryPort` | `OrderQueryPort` |
| Adapter | `Adapter` | `PostgresOrderRepositoryAdapter`, `PostgresOrderQueryAdapter` |
| Outbound HTTP client | `Client` | `PaymentsClient` |
| Use case | `UseCase` | `PlaceOrderUseCase` |
| REST controller | `Controller` | `PlaceOrderController` |
| WebSocket handler | `WebSocketHandler` | `OrderUpdatesWebSocketHandler` |
| Scheduled job | `Job` | `ExpireOrdersJob` |
| Domain event | `DomainEvent` | `OrderPlacedDomainEvent` |
| Event processor | `EventProcessor` | `OrderPlacedNotificationEventProcessor` |
| Inbound event handler | `EventHandler` | `PaymentReceivedEventHandler` |
| Command | `Command` | `PlaceOrderCommand` |
| Mapper | `Mapper` | `PlaceOrderMapper` |
| Factory | `Factory` | `OrderFactory` |
| Domain service | `DomainService` | `ValidateOrderDomainService` |
| SQL holder | `Queries` | `OrderQueries` |
| Typed config | `Properties` | `PaymentsClientProperties` |
| Integration test | `IntegrationTest` | `PlaceOrderIntegrationTest` |

Name fields after their role: `placeOrderUseCase`, not `useCase`.

### 2.4 Boundary enforcement — ArchUnit

```java
@AnalyzeClasses(packagesOf = Application.class)
class ArchitectureBoundaryTest {

    @ArchTest
    static final ArchRule domainIsIsolated =
        noClasses().that().resideInAPackage("..domain..")
            .and().resideOutsideOfPackage("..domain.event..")
            .should().dependOnClassesThat()
            .resideInAnyPackage("org.springframework..", "jakarta..", "com.fasterxml..",
                                "tools.jackson..", "org.hibernate..")
            .because("domain must be pure Java");

    @ArchTest
    static final ArchRule useCasesDoNotDependOnAdapters =
        noClasses().that().resideInAPackage("..usecase..")
            .should().dependOnClassesThat().resideInAPackage("..adapter..");
}
```

## 4. Dependency injection & composition

### 4.1 Constructor injection only
Every collaborator is a constructor parameter (`@RequiredArgsConstructor` on `final` fields). No field
injection, no `@Autowired` setters, no `new` of a collaborator inside the class that uses it, no static
accessors.

### 4.2 Configured beans for infrastructure clients

Clients are built **once** from typed properties (§17.1) with explicit timeouts, then injected:

```java
@Configuration
@EnableConfigurationProperties(PaymentsClientProperties.class)
class PaymentsClientConfig {
    @Bean
    RestClient paymentsRestClient(RestClient.Builder builder, PaymentsClientProperties props) {
        var factory = new JdkClientHttpRequestFactory(
            HttpClient.newBuilder().connectTimeout(props.connectTimeout()).build());
        factory.setReadTimeout(props.readTimeout());
        return builder.baseUrl(props.baseUrl().toString()).requestFactory(factory).build();
    }
}
```

Never `RestClient.create()` inside an adapter — it can't be configured, observed, or tested. The injected
`RestClient.Builder` is Boot's, observed (so `traceparent` propagates); in Boot 4 it comes from
`org.springframework.boot:spring-boot-starter-restclient`, which the web starter does not include.

### 4.3 Composition rules
- Domain classes (factories, domain services) are plain Java, registered as beans in a `common/config`
  `@Configuration` so the domain stays annotation-free.
- `DomainClock`, ID generators, and randomness are beans so tests can replace them (§5.6).
- Multiple implementations of one port are selected by configuration, never by `instanceof` in callers.
