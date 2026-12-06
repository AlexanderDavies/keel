---
name: architecture
description: Use when editing the structure of the Spring Boot component, such as package layout, naming, layer boundaries, ArchUnit rules or dependency injection.
paths: ["server/**"]
---

# Spring Boot server — architecture

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.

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

Migrations live in the wired Postgres component's `migrations/` and are consumed by the server's Flyway — never
copied (§9.1).

**The read side** (CQRS in its light form: same database, same tables, no read store; §9.3). Aggregates are
consistency boundaries for change, not shapes for display, so a read that changes nothing has its own path:

| Piece | Lives in | Example |
|-------|----------|---------|
| Query use case | `usecase/query/` | `ListCustomerOrdersUseCase` |
| Projection: a `record`, no behaviour | `usecase/query/` | `OrderSummary` |
| Query port, returning projections | `port/output/` | `OrderQueryPort` |
| Query adapter | `adapter/output/database/` | `PostgresOrderQueryAdapter` |

- Projections never live in `domain/` and are never returned by a repository port.
- `OrderRepositoryPort` loads and saves aggregates only — no list, search or count methods.
- A command use case never uses a query port; a query use case never uses a repository port.
- `port.output` depends on `usecase.query` (the query port returns its projections); a later package-cycle rule
  must allow that edge, or the projections move beside the port.

### 2.2 Packages

### 2.3 File-suffix conventions — **enforce these**

| Type | Suffix | Example |
|------|--------|---------|
| Output port | `Port` | `OrderRepositoryPort` |
| Query port | `QueryPort` | `OrderQueryPort` |
| Adapter | `Adapter` | `PostgresOrderRepositoryAdapter`, `PostgresOrderQueryAdapter` |
| Outbound HTTP client | `Client` | `PaymentsClient` |
| Use case | `UseCase` | `PlaceOrderUseCase`, `ListCustomerOrdersUseCase` |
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

`ArchitectureBoundaryTest` (in `./gradlew test`) fails when a domain class depends on Spring, Jakarta, Jackson or
Hibernate. ArchUnit reads compiled classes, so an unused import is invisible to it; Spotless removes those instead.

With the first query port, add to `ArchitectureBoundaryTest`:

```java
@ArchTest
static final ArchRule queriesDoNotUseRepositories =
    noClasses().that().resideInAPackage("..usecase.query..")
        .should().dependOnClassesThat().haveSimpleNameEndingWith("RepositoryPort")
        .allowEmptyShould(true).because("reads go through a query port");

@ArchTest
static final ArchRule commandsDoNotUseQueryPorts =
    noClasses().that().resideInAPackage("..usecase..").and().resideOutsideOfPackage("..usecase.query..")
        .should().dependOnClassesThat().haveSimpleNameEndingWith("QueryPort")
        .allowEmptyShould(true).because("a change loads the aggregate through its repository");
```

## 4. Dependency injection & composition

### 4.1 Constructor injection only
Every collaborator is a constructor parameter (`@RequiredArgsConstructor` on `final` fields). No field
injection, no `@Autowired` setters, no `new` of a collaborator inside the class that uses it, no static
accessors.

### 4.2 Configured beans for infrastructure clients

Clients are built **once** from typed properties (§17.1) with explicit timeouts, then injected:

Never `RestClient.create()` inside an adapter — it can't be configured, observed, or tested. Build from Boot's
`RestClient.Builder` (observed, so `traceparent` propagates); in Boot 4 it comes from
`org.springframework.boot:spring-boot-starter-restclient`, which the web starter does not include.

### 4.3 Composition rules
- Domain classes (factories, domain services) are plain Java, registered as beans in a `common/config`
  `@Configuration` so the domain stays annotation-free.
- `DomainClock`, ID generators, and randomness are beans so tests can replace them (§5.6).
- Multiple implementations of one port are selected by configuration, never by `instanceof` in callers.


## More detail

- Full text with code examples: [references/examples.md](references/examples.md)
- Operating principles: [references/operating-principles.md](references/operating-principles.md)
- Anti patterns: [references/anti-patterns.md](references/anti-patterns.md)
- Checklists: [references/checklists.md](references/checklists.md)
