## 6. Application layer (use cases)

### 6.1 Load → mutate → commit

```java
@Component
@RequiredArgsConstructor
public class PlaceOrderUseCase {
    private final DomainClock clock;
    private final OrderFactory orderFactory;
    private final CommitOrderAggregate commit;

    @Observed(name = "<app>.order.place")
    public OrderId place(PlaceOrderCommand cmd) {
        var order = orderFactory.create(toDomainCommand(cmd, clock));
        commit.commit(order);
        return order.id();
    }
}
```

### 6.2 The commit helper — non-negotiable

```java
@Component
@RequiredArgsConstructor
public class CommitOrderAggregate {
    private final DomainEventOrchestrator orchestrator;
    private final OrderRepositoryPort repository;
    private final TransactionTemplate writeTransaction;

    public void commit(Order order) {
        writeTransaction.executeWithoutResult(status -> repository.save(order));
        orchestrator.process(order);   // after commit, outside the transaction
    }
}
```

Events publish only if the commit succeeds; publishing stays outside the transaction so a slow downstream
can't hold row locks. Use the outbox (§11.4) when publish must be atomic with the write.

### 6.3 Inbound event handlers

```java
public interface EventHandler<T> {
    void handle(T event, DomainEventHeaders headers);
    SubscribeType type();
}

@Component
@RequiredArgsConstructor
public class PaymentReceivedEventHandler implements EventHandler<PaymentReceivedEvent> {
    private final OrderRepositoryPort orders;
    private final CommitOrderAggregate commit;

    @Override
    @Retry(name = "optimistic-lock")
    public void handle(PaymentReceivedEvent event, DomainEventHeaders headers) {
        var order = orders.find(event.orderId()).orElseThrow(OrderNotFound::new);
        if (order.fulfilment.alreadyPaid(event.paymentId())) return;   // idempotent redelivery
        order.fulfilment.markPaid(event.paymentId(), event.actor());
        commit.commit(order);
        log.info("Finished processing PaymentReceived [orderId:{}]", event.orderId());
    }

    @Override public SubscribeType type() { return SubscribeType.PAYMENT_RECEIVED; }
}
```

### 6.4 Mappers at every boundary
REST DTO → command; aggregate → row; event → outbound payload. External models never reach the domain.
**No sentinel values** for fields not yet modelled — model them, make them nullable, or track the gap.

## 7. Ports & adapters

### 7.1 Output ports

```java
public interface OrderRepositoryPort {
    Order getOrder(OrderId id);                              // throws OrderNotFound
    Optional<Order> find(OrderId id);                        // empty for not-found
    void save(Order order);                                  // insert/update from new/dirty flag
    List<OrderId> findExpiredIds(Instant now, int limit);    // ids of roots to load and change; always bounded
}
```

Domain-meaningful names. Repository ports take and return domain types only; query ports return projections
(`keel-spring-boot:architecture` §2.1, `keel-spring-boot:persistence` §9.3). `Stream<T>` only for large lazy reads
(closed by the caller).

### 7.2 Adapter responsibilities
- Translate domain ↔ infrastructure; map concurrency errors to `OptimisticLockingFailure` (§9.2).
- Translate framework exceptions at **one** boundary per adapter — none escape.
- Keep SQL in a `*Queries` holder.

### 7.3 Controllers

```java
@RestController
@RequiredArgsConstructor
public class PlaceOrderController {
    private final PlaceOrderUseCase placeOrderUseCase;
    private final PlaceOrderMapper mapper;

    @PostMapping("/v1/orders")
    ResponseEntity<WrappedResponse<PlaceOrderResponse>> placeOrder(
            @AuthenticationPrincipal Jwt jwt,
            @RequestHeader("Idempotency-Key") UUID idempotencyKey,
            @Valid @RequestBody PlaceOrderRequest request) {
        var orderId = placeOrderUseCase.place(mapper.toCommand(jwt.getSubject(), idempotencyKey, request));
        return ResponseEntity.status(HttpStatus.CREATED).body(WrappedResponse.ok(mapper.toResponse(orderId)));
    }
}
```

Shape validation, mapping, delegation — no business logic. Actor from the JWT (§16.2).

### 7.4 Outbound HTTP clients
A thin proxied **`*Client`** holds the resilience annotations (§10.3) and makes the raw call on an injected
`RestClient` (§4.2). The **`*Adapter`** orchestrates (token caching, multi-step lookups) and translates
failures. Test with WireMock / `MockRestServiceServer`, never by mocking the client class.

### 7.5 WebSocket adapters (when there's a real-time channel)
- **Authenticate at the handshake** with the same JWT validation as REST; re-validate on refresh. Guard the
  principal cast.
- **Frames never carry identity** — the server stamps the sender from the session principal.
- **Registry hygiene:** a `sub → sessions` map removes empty entries atomically
  (`computeIfPresent(..) → null`).
- **Delivery isolation:** each session send has its own try/catch; one dead socket must not abort the rest or
  fail the upstream record.
- **Invalid frames:** log ids only, increment a metric, drop.
- **Transport-agnostic:** delivery logic sits in a use case shared by WebSocket and any fallback (long-poll).
- Multiple instances: see §13.3.
