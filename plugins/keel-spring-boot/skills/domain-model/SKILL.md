---
name: domain-model
description: Use when editing domain code in the Spring Boot component, such as aggregates, factories, value objects or time handling.
paths: ["server/**"]
---

# Spring Boot server — domain model

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.

## 5. Domain layer

### 5.1 Aggregate root

```java
public abstract class DomainAggregate extends DomainEntity {
    private final List<DomainEventWithHeaders> domainEvents = new ArrayList<>();

    public List<DomainEventWithHeaders> getDomainEvents() { return List.copyOf(domainEvents); }

    protected void publishDomainEvent(DomainEvent event) {
        domainEvents.add(DomainEventWithHeaders.create(event, DomainEventHeaders.createHeaders()));
    }

    public void clearDomainEvents() { domainEvents.clear(); }
}
```

`DomainEvent` is a marker interface. `DomainEntity` carries `version` (§9.2) and `new`/`dirty` flags so
persistence knows insert vs update.

### 5.2 Construction via a factory

```java
public class OrderFactory {
    public Order create(CreateOrderDomainCommand cmd) {
        var order = Order.builder()
            .id(OrderId.create(cmd.customerId()))
            .status(OrderStatus.PENDING)
            .placedAt(cmd.placedAt())
            .createdBy(cmd.actor())
            .build();
        order.flagNew();
        return order;
    }
}

@Builder
public record CreateOrderDomainCommand(
    @NonNull String customerId,
    @NonNull String actor,
    @NonNull Instant placedAt) {}
```

### 5.3 Inner classes for cohesive behaviour

```java
public class Order extends DomainAggregate {
    public final Cancellation cancellation = new Cancellation();

    public class Cancellation {
        public void apply(DomainClock clock, String reason, String actor) {
            if (status == OrderStatus.FULFILLED) {
                throw new IllegalStateException("Cannot cancel a fulfilled order");
            }
            status = OrderStatus.CANCELLED;
            cancelledAt = clock.now();
            updatedBy = actor;
            flagDirty();
            publishDomainEvent(OrderCancelledDomainEvent.builder().orderId(id).reason(reason).build());
        }
    }
}
```

Callers write `order.cancellation.apply(clock, reason, actor)`.

### 5.4 Value objects
Immutable `record`s, validated in the canonical constructor; make illegal states unrepresentable; override
`toString()` for anything sensitive.

```java
public record OrderId(String customerId, UUID orderId) {
    public OrderId {
        Objects.requireNonNull(customerId);
        Objects.requireNonNull(orderId);
    }
    public static OrderId create(String customerId) { return new OrderId(customerId, UUID.randomUUID()); }
}
```

**Derived identifiers** (e.g. a pair id = hash of sorted participant ids) are computed in one factory method;
when a client sends one, **recompute and reject mismatches**.

### 5.5 Domain services
Stateless, annotation-free, for logic spanning aggregates.

### 5.6 `DomainClock` — never `Instant.now()`

```java
public interface DomainClock { Instant now(); }
```

Production bean in config; tests inject a `MutableDomainClock`. The highest-leverage testability pattern.

### 5.7 Entity collections
Wrap child collections in typed classes exposing domain operations, so the collection enforces its own
invariants.

### 5.8 Loading, saving and reading
A change loads the whole root through its repository port, changes it through the root and saves it with its
version (§9.2). Reads that change nothing use projections through a query port (§2.1, §9.3); a projection is a
`record` outside `domain/` with no behaviour, never an aggregate in disguise.

**No domain rule in a query.** When a list needs a decision the domain makes ("can this order be cancelled?"),
either the aggregate stores the outcome as a column it keeps current on every transition (`cancellable boolean`,
set in `Cancellation.apply` and `fulfil`), or the read loads the aggregate and asks it. A SQL `CASE` or `WHERE`
that re-derives the rule (`CASE WHEN status <> 'FULFILLED' THEN true END`) is a second copy that drifts from
the first — the list says "cancellable" and the command refuses. Filtering on a stored value
(`WHERE status = 'PENDING'`) is data, not a rule, and is fine.
