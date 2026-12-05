# Persistence — examples

Examples for the persistence skill. The schema they assume is `keel-postgres:schema-and-data`'s: `orders` with
`id uuid DEFAULT uuidv7()` (the id leaves the service), `owner_sub`, `version bigint`, `created_at timestamptz` and
the index `ON orders (owner_sub, created_at DESC, id DESC)`; `order_line` with `order_id uuid` referencing it
(indexed). In the domain, `OrderId.orderId()` is that `uuid`.

## A read through a query port (§9.3)

The query side, in `usecase/query/` and `port/output/` (layout: `keel-spring-boot:architecture` §2.1):

```java
// usecase/query/
public record OrderSummary(UUID id, String status, long totalMinor, String currency, OffsetDateTime createdAt) {}
public record OrderCursor(OffsetDateTime createdAt, UUID id) {}
public record OrderSummaryPage(List<OrderSummary> items, Optional<OrderCursor> next) {}

@RequiredArgsConstructor
public class ListCustomerOrdersUseCase {
    private static final int MAX_LIMIT = 100;
    private final OrderQueryPort orderQueryPort;          // never OrderRepositoryPort

    public OrderSummaryPage list(String actorSub, @Nullable OrderCursor after, int limit) {
        return orderQueryPort.listForOwner(actorSub, after, Math.min(limit, MAX_LIMIT));
    }
}

// port/output/
public interface OrderQueryPort {
    OrderSummaryPage listForOwner(String ownerSub, @Nullable OrderCursor after, int limit);
}
```

The adapter, in `adapter/output/database/`, with `JdbcClient` and the SQL in a `*Queries` holder:

```java
final class OrderQueries {
    static final String LIST_FOR_OWNER_FIRST = """
        SELECT id, status, total_minor, currency, created_at
        FROM orders
        WHERE owner_sub = :ownerSub
        ORDER BY created_at DESC, id DESC
        LIMIT :limit""";
    static final String LIST_FOR_OWNER_AFTER = """
        SELECT id, status, total_minor, currency, created_at
        FROM orders
        WHERE owner_sub = :ownerSub
          AND (created_at, id) < (:lastCreatedAt, :lastId)
        ORDER BY created_at DESC, id DESC
        LIMIT :limit""";
}

@Component
@RequiredArgsConstructor
public class PostgresOrderQueryAdapter implements OrderQueryPort {
    private final JdbcClient jdbcClient;

    @Override
    public OrderSummaryPage listForOwner(String ownerSub, @Nullable OrderCursor after, int limit) {
        var statement = jdbcClient
            .sql(after == null ? OrderQueries.LIST_FOR_OWNER_FIRST : OrderQueries.LIST_FOR_OWNER_AFTER)
            .param("ownerSub", ownerSub)
            .param("limit", limit + 1);                   // one extra row says whether a next page exists
        if (after != null) {
            statement = statement.param("lastCreatedAt", after.createdAt()).param("lastId", after.id());
        }
        List<OrderSummary> rows = statement.query(OrderSummary.class).list();
        if (rows.size() <= limit) {
            return new OrderSummaryPage(rows, Optional.empty());
        }
        var items = List.copyOf(rows.subList(0, limit));
        var last = items.getLast();
        return new OrderSummaryPage(items, Optional.of(new OrderCursor(last.createdAt(), last.id())));
    }
}
```

- Two statements, not one with `(:lastCreatedAt IS NULL OR …)`: the `OR` stops the planner using the index
  range for the cursor.
- `timestamptz` maps to `OffsetDateTime` on both sides with the Postgres driver; `Instant` is not a JDBC type.
- The REST mapper encodes `OrderCursor` as the opaque `nextCursor` (base64url JSON) and decodes it on the way
  in, rejecting a malformed one with a 400 (`keel-spring-boot:api-and-errors` §8.5).

## The same read with Spring Data JPA (§9.3)

Use an **interface projection** that declares the sort keys: Spring Data JPA 4 selects only its properties as a
`Tuple` and reads the keyset (`createdAt`, `id`) from that tuple by name (`JpaMetamodelEntityInformation.getKeyset`
handles tuples and entities). A record (DTO) projection would make each result the record, a path that keyset
extraction does not cover, so map to the record after scrolling.

```java
interface OrderSummaryView {                              // the adapter's, in adapter/output/database/
    UUID getId();
    String getStatus();
    long getTotalMinor();
    String getCurrency();
    OffsetDateTime getCreatedAt();
}

interface OrderSummaryJpaRepository extends Repository<OrderEntity, UUID> {
    Window<OrderSummaryView> findFirst20ByOwnerSubOrderByCreatedAtDescIdDesc(String ownerSub, ScrollPosition position);
}

Window<OrderSummary> page = repository
    .findFirst20ByOwnerSubOrderByCreatedAtDescIdDesc(ownerSub, ScrollPosition.keyset())   // first page
    .map(v -> new OrderSummary(v.getId(), v.getStatus(), v.getTotalMinor(), v.getCurrency(), v.getCreatedAt()));
if (page.hasNext()) {
    var position = (KeysetScrollPosition) page.positionAt(page.size() - 1);
    // position.getKeys() → {createdAt, id}: encode as the cursor; rebuild with ScrollPosition.forward(keys)
}
```

`Window.map` keeps the positions, so the port still returns the `usecase/query/` record.

`Pageable`/`PageRequest` is offset paging plus a `count(*)` per page: not for lists that grow.

## No N+1 (§9.5)

```java
// One query for the lines of every order on the page, not one per order.
List<OrderLineRow> lines = jdbcClient
    .sql("SELECT order_id, sku, quantity FROM order_line WHERE order_id = ANY(:orderIds)")
    .param("orderIds", orderIds.toArray(UUID[]::new))    // an array: a List would expand to ?, ?, ?
    .query(OrderLineRow.class)
    .list();
Map<UUID, List<OrderLineRow>> byOrder = lines.stream().collect(groupingBy(OrderLineRow::orderId));

// Many rows written in one batch.
SqlParameterSource[] batch = order.lines().stream()
    .map(line -> new MapSqlParameterSource()
        .addValue("orderId", order.getId().orderId())
        .addValue("sku", line.sku())
        .addValue("quantity", line.quantity()))
    .toArray(SqlParameterSource[]::new);
namedParameterJdbcTemplate.batchUpdate(OrderQueries.INSERT_LINE, batch);
```

Checked with pgjdbc 42.7.10 on `postgres:18.7`: a `UUID[]` binds as `uuid[]` for `= ANY(:ids)`; a `List` fails
with a SQL grammar error. Add `reWriteBatchedInserts=true` to the JDBC URL so the driver sends a batch of inserts
as multi-row statements.

## A write that saves the whole root (§9.2)

```java
@Override
public void save(Order order) {
    if (order.isNew()) {
        jdbcClient.sql(OrderQueries.INSERT).params(orderRowMapper.toRow(order)).update();
    } else {
        int updated = jdbcClient.sql(OrderQueries.UPDATE_WITH_VERSION)
            .params(orderRowMapper.toRow(order))          // :version is the version the root was loaded with
            .update();
        if (updated == 0) {
            throw new OptimisticLockingFailure(order.getId());
        }
        order.incrementVersion();                         // matches the row, so a second save in the same flow works
    }
    replaceLines(order);                                  // children saved with the root, batched
}

// OrderQueries
static final String UPDATE_WITH_VERSION = """
    UPDATE orders
    SET status = :status, total_minor = :totalMinor, currency = :currency, version = version + 1
    WHERE id = :id AND version = :version""";
```
