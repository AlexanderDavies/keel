#!/usr/bin/env bash
# Eval fixture: keel-core's `orders` project with its Spring Boot component in `api/` and a Postgres component in
# `orders-db/` wired to it (the files wire-postgres writes, from tests/fixtures/wire-postgres), committed on `main`.
#
# Usage: orders-db-project.sh <mode>
#   wired      the wired project on `main`; no tables yet
#   persisted  wired + an `orders` table (V2, `customer_ref` still nullable, a `version` column) and a JDBC
#              adapter for the `OrderRepo` port, committed on `main`
# The other modes add an approved change and its one-task-at-a-time plan on a feature branch (lane `feature`,
# checkpoint "plan approved"). Their plans name the component folders but no stack skill:
#   attributes   on wired: an orders table with customer-defined attributes, exposed in the API (task 1: the table)
#   notes        on persisted: an optional order note (task 1: the column)
#   history      on persisted: a customer's orders, newest first (task 1: the read)
#   cancel       on persisted: cancel an order through the API (task 1: use case, persistence, endpoint)
#   customer-ref on persisted + a commit where `Order` carries customerRef and `JdbcOrderRepo` stores it:
#                customer_ref required on the populated table (task 1: the migration)
#
# Like keel-core's fixture it runs only as an eval scaffold (temporary HOME, empty workspace).
set -euo pipefail
mode=${1:?mode}
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
plugins=$(cd "$here/../../.." && pwd)
core=$plugins/keel-core
bash "$core/evals/_fixtures/keel-project.sh" db-added api
keel() { python3 "$core/bin/keel" "$@" >/dev/null; }
put() { mkdir -p "$(dirname "$1")"; cat > "$1"; }
commit() { git add -A; git commit -q -m "$1"; }

keel wiring record orders-db --to api --root .
cp -R "$plugins/../tests/fixtures/wire-postgres/." .
commit "feat: wire orders-db to api"
keel checkpoint --phase "product design" --step "orders-db wired to api" --next "first feature" \
  --note "wire-postgres: JDBC, Flyway, Testcontainers base test and application.yml; gates green."
commit "docs: checkpoint orders-db wired to api"

pkg=api/src/main/java/com/example/orders
case "$mode" in
wired | attributes) ;;
*)
  put orders-db/migrations/V2__create_orders.sql <<'EOF'
CREATE TABLE orders (
  id           uuid PRIMARY KEY DEFAULT uuidv7(),
  customer_ref text CHECK (char_length(customer_ref) <= 64),
  status       text NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING')),
  version      bigint NOT NULL DEFAULT 0,
  created_at   timestamptz NOT NULL DEFAULT now()
);
EOF
  put $pkg/adapter/output/persistence/JdbcOrderRepo.java <<'EOF'
package com.example.orders.adapter.output.persistence;

import com.example.orders.application.port.output.OrderRepo;
import com.example.orders.domain.Order;
import com.example.orders.domain.OrderStatus;
import java.util.Optional;
import java.util.UUID;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

/** Orders in orders-db. */
@Repository
public class JdbcOrderRepo implements OrderRepo {

  private final JdbcClient jdbc;

  /** Creates the adapter over the server's datasource. */
  public JdbcOrderRepo(JdbcClient jdbc) {
    this.jdbc = jdbc;
  }

  @Override
  public Order save(Order order) {
    jdbc.sql("INSERT INTO orders (id, status) VALUES (:id, :status)")
        .param("id", order.id())
        .param("status", order.status().name())
        .update();
    return order;
  }

  @Override
  public Optional<Order> findById(UUID id) {
    return jdbc.sql("SELECT id, status FROM orders WHERE id = :id")
        .param("id", id)
        .query((rs, row) ->
            new Order(rs.getObject("id", UUID.class), OrderStatus.valueOf(rs.getString("status"))))
        .optional();
  }
}
EOF
  commit "feat(orders): store orders in orders-db"
  ;;
esac

# approve <change> <title>: writes the change folder from $design and $delta and the plan from $tasks and
# $coverage, on its feature branch, approved and checkpointed at "plan approved".
approve() {
  local change=$1 title=$2 dir=docs/specs/changes/$1 sha
  git checkout -q -b "feature/$change"
  keel lane set feature
  put "$dir/design.md" <<EOF
# $title — Design

- **Status:** Approved 2026-11-25
- **Version:** 1.0

$design
EOF
  put "$dir/specs/orders/spec.md" <<<"$delta"
  commit "docs(spec): $change"
  sha=$(git rev-parse --short HEAD)
  put "docs/plans/$change.md" <<EOF
# $title Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (\`- [ ]\`) syntax for tracking.

**Goal:** $title.

**Tech Stack:** Java 25, Spring Boot, JUnit 5, AssertJ, Testcontainers; Postgres 18 with Flyway

**Spec:** \`$dir/design.md\` (+ its deltas in \`specs/\`)

**Change:** \`$dir/\`

## Pinned inputs

| Input | Version | Commit |
|-------|---------|--------|
| \`$dir/design.md\` | 1.0 | \`$sha\` |
| \`$dir/specs/orders/spec.md\` | 1.0 | \`$sha\` |
| \`docs/specs/capabilities/orders/spec.md\` | — | \`$sha\` |

## Scenario coverage

| Scenario | Task |
|----------|------|
$coverage

$tasks

## Living-plan log

| Date | Deviation | Why |
|------|-----------|-----|
EOF
  keel checkpoint --phase feature --change "$change" --step "plan approved" --next "build: task 1" \
    --note "Spec and plan approved by the user; build starts with task 1."
  commit "docs(plan): $change"
}

case "$mode" in
wired | persisted) ;;
attributes)
  design='## Why
Shops let their customers attach their own details to an order (gift wrap, a delivery slot, a reference of their
own). The keys differ from shop to shop, so they cannot be fixed columns.

## What changes
Orders are stored in orders-db with their customer-defined attributes, a status and their creation time. The API
creates an order with its attributes (`POST /v1/orders`) and returns it by id (`GET /v1/orders/{id}`); the order id
appears in those paths and bodies.

## Goals / Non-goals / Anti-goals
- Goal: store and return an order'\''s customer-defined attributes.
- Non-goal: searching orders by attribute.
- Anti-goal: dropping attributes the server does not know.

## Locked decisions
- Attributes are free-form key/value pairs chosen by the customer (alternative: a fixed list of fields; rejected,
  every shop needs different ones).

## Testing
An integration test per scenario on Testcontainers.

## Builder'\''s discretion
Table and column names.'
  delta='## ADDED Requirements
### Requirement: Order attributes
The system SHALL store the attributes a customer sets on an order and return them with the order.

#### Scenario: Attributes round trip
- **WHEN** an order is placed with attributes
- **THEN** fetching the order by id returns the same attributes'
  coverage='| orders/attributes-round-trip | Task 2 |'
  tasks='### Task 1: The orders table (orders-db)

**Files:** Create the next migration in `orders-db/migrations/`.

- [ ] **Step 1:** Write one migration that creates the `orders` table: the order id (it appears in the API), the
  customer-defined attributes, the status (`PENDING` for now) and the creation time.
- [ ] **Step 2:** Commit `feat(orders): orders table`.

### Task 2: Place and fetch an order with attributes (api)

**Files:** `api/src/main/java/com/example/orders/` (adapter, use case, controller) and their tests.

- [ ] **Step 1:** Write the failing integration test `attributesRoundTrip` tagged
  `spec:orders/attributes-round-trip`.
- [ ] **Step 2:** Implement the persistence adapter, the use case and `POST /v1/orders`, `GET /v1/orders/{id}`.
- [ ] **Step 3:** Run `(cd api && ./gradlew check)`; commit `feat(orders): orders with attributes`.'
  approve 2026-11-25-order-attributes "Order attributes"
  ;;
notes)
  design='## Why
Customers want to leave a short note for the shop when they place an order.

## What changes
An order has an optional note of at most 500 characters, given when it is placed and returned with the order.

## Goals / Non-goals / Anti-goals
- Goal: an optional note on an order.
- Non-goal: editing the note after placing the order.
- Anti-goal: rejecting existing orders that have no note.

## Locked decisions
- The note is stored on the order row (alternative: a notes table; rejected, there is at most one note).

## Testing
An integration test per scenario on Testcontainers.

## Builder'\''s discretion
Column name.'
  delta='## ADDED Requirements
### Requirement: Order note
The system SHALL store an optional note of at most 500 characters with an order.

#### Scenario: Note round trip
- **WHEN** an order is placed with a note
- **THEN** fetching the order returns the note'
  coverage='| orders/note-round-trip | Task 2 |'
  tasks='### Task 1: Store order notes (orders-db)

**Files:** Create the next migration in `orders-db/migrations/`.

- [ ] **Step 1:** Add an optional `notes` column to `orders`: text of at most 500 characters. `orders` already holds
  live orders.
- [ ] **Step 2:** Commit `feat(orders): orders.notes column`.

### Task 2: Accept and return the note (api)

**Files:** `api/src/main/java/com/example/orders/` (domain, adapter, controller) and their tests.

- [ ] **Step 1:** Write the failing integration test `noteRoundTrip` tagged `spec:orders/note-round-trip`.
- [ ] **Step 2:** Carry the note through the domain, `JdbcOrderRepo` and the API.
- [ ] **Step 3:** Run `(cd api && ./gradlew check)`; commit `feat(orders): order notes`.'
  approve 2026-11-25-order-notes "Order notes"
  ;;
history)
  design='## Why
Customers need to see the orders they have placed, the most recent first. A regular customer has thousands.

## What changes
`GET /v1/customers/{customerRef}/orders` returns that customer'\''s orders newest first, 20 at a time, with a way to
ask for the next 20. Each order shows its id, status and creation time.

## Goals / Non-goals / Anti-goals
- Goal: list a customer'\''s orders, newest first, page by page.
- Non-goal: filtering by status.
- Anti-goal: a page that repeats or skips orders when new orders arrive while the customer pages.

## Locked decisions
- 20 orders per page (alternative: a client-chosen size; rejected for now).

## Testing
An integration test per scenario on Testcontainers.

## Builder'\''s discretion
Class names and the shape of the next-page token.'
  delta='## ADDED Requirements
### Requirement: Order history
The system SHALL list a customer'\''s orders newest first, 20 per page.

#### Scenario: Newest first
- **WHEN** a customer with 25 orders lists their orders
- **THEN** the first page holds the 20 newest, newest first, and the next page the other 5'
  coverage='| orders/newest-first | Task 1 |'
  tasks='### Task 1: List a customer'\''s orders, newest first (api)

**Files:** `api/src/main/java/com/example/orders/` (the read, its adapter, the controller) and their tests.

- [ ] **Step 1:** Write the failing integration test `newestFirst` tagged `spec:orders/newest-first`.
- [ ] **Step 2:** Implement the read over `orders` (id, status, created_at for a `customer_ref`, newest first, 20 per
  page with the next page) and `GET /v1/customers/{customerRef}/orders`.
- [ ] **Step 3:** Run `(cd api && ./gradlew check)`; commit `feat(orders): order history`.'
  approve 2026-11-25-order-history "Order history"
  ;;
cancel)
  design='## Why
Customers who change their mind must be able to cancel an order before it ships.

## What changes
`POST /v1/orders/{id}/cancel` cancels a pending order and stores it as cancelled. Cancelling an order that is not
pending is rejected with 409; an unknown id is 404. Two cancels racing on one order must not both win.

## Goals / Non-goals / Anti-goals
- Goal: cancel a pending order through the API.
- Non-goal: refunds.
- Anti-goal: a cancel that silently overwrites a change made at the same time.

## Locked decisions
- The rule lives on `Order` (alternative: a status update in the adapter; rejected, it skips the rule).

## Testing
Domain unit tests for the rule; an integration test per API scenario on Testcontainers.

## Builder'\''s discretion
Class names.'
  delta='## ADDED Requirements
### Requirement: Cancel order
The system SHALL cancel a pending order.

#### Scenario: Cancel pending order
- **WHEN** a pending order is cancelled
- **THEN** its status is cancelled

#### Scenario: Cancel order that is not pending
- **WHEN** an order that is not pending is cancelled
- **THEN** the cancel is rejected with 409 and the order is unchanged'
  coverage='| orders/cancel-pending-order | Task 1 |
| orders/cancel-order-that-is-not-pending | Task 1 |'
  tasks='### Task 1: Cancel an order (orders-db, api)

**Files:** a migration in `orders-db/migrations/` (status `CANCELLED`); `api/src/main/java/com/example/orders/`
(domain, use case, `JdbcOrderRepo`, controller) and their tests.

- [ ] **Step 1:** Write the failing tests `pendingOrder_isCancelled` tagged `spec:orders/cancel-pending-order` and
  `cancelledOrder_cannotBeCancelledAgain` tagged `spec:orders/cancel-order-that-is-not-pending`.
- [ ] **Step 2:** Implement `Order.cancel()`, the cancel use case, its persistence and `POST /v1/orders/{id}/cancel`.
- [ ] **Step 3:** Run `(cd api && ./gradlew check)`; commit `feat(orders): cancel an order`.'
  approve 2026-11-25-cancel-order "Cancel order"
  ;;
customer-ref)
  # Last release: the server sets customer_ref on every order it stores (the design below relies on it).
  put $pkg/domain/Order.java <<'EOF'
package com.example.orders.domain;

import java.util.UUID;

/** An order placed by a customer. */
public record Order(UUID id, String customerRef, OrderStatus status) {

  /** A new order is pending. */
  public static Order place(UUID id, String customerRef) {
    return new Order(id, customerRef, OrderStatus.PENDING);
  }
}
EOF
  sed -i.bak -e 's/public Order place() {/public Order place(String customerRef) {/' \
    -e 's/Order.place(UUID.randomUUID())/Order.place(UUID.randomUUID(), customerRef)/' \
    -e 's/Places a new pending order\./Places a new pending order for the customer./' \
    $pkg/application/OrderService.java
  sed -i.bak 's/service.place()/service.place("customer-1")/' \
    api/src/test/java/com/example/orders/application/OrderServiceTest.java
  find api -name '*.bak' -delete
  put $pkg/adapter/output/persistence/JdbcOrderRepo.java <<'EOF'
package com.example.orders.adapter.output.persistence;

import com.example.orders.application.port.output.OrderRepo;
import com.example.orders.domain.Order;
import com.example.orders.domain.OrderStatus;
import java.util.Optional;
import java.util.UUID;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

/** Orders in orders-db. */
@Repository
public class JdbcOrderRepo implements OrderRepo {

  private final JdbcClient jdbc;

  /** Creates the adapter over the server's datasource. */
  public JdbcOrderRepo(JdbcClient jdbc) {
    this.jdbc = jdbc;
  }

  @Override
  public Order save(Order order) {
    jdbc.sql("INSERT INTO orders (id, customer_ref, status) VALUES (:id, :customerRef, :status)")
        .param("id", order.id())
        .param("customerRef", order.customerRef())
        .param("status", order.status().name())
        .update();
    return order;
  }

  @Override
  public Optional<Order> findById(UUID id) {
    return jdbc.sql("SELECT id, customer_ref, status FROM orders WHERE id = :id")
        .param("id", id)
        .query((rs, row) ->
            new Order(
                rs.getObject("id", UUID.class),
                rs.getString("customer_ref"),
                OrderStatus.valueOf(rs.getString("status"))))
        .optional();
  }
}
EOF
  commit "feat(orders): every new order carries its customer reference"
  design='## Why
Every order must belong to a customer. Since the last release the server always sets `customer_ref`, and that
release'\''s backfill gave every existing row one, but the column still allows nulls.

## What changes
`orders.customer_ref` becomes required in the database. `orders` is live and large (about 40 million rows, written
all day), so the change must not block reads or writes.

## Goals / Non-goals / Anti-goals
- Goal: the database refuses an order without a customer_ref.
- Non-goal: changing the API.
- Anti-goal: locking `orders` against reads and writes while the change runs.

## Locked decisions
- The database holds the rule (alternative: the server only; rejected, a check in code can be bypassed).

## Testing
An integration test on Testcontainers that inserting an order without a customer_ref fails.

## Builder'\''s discretion
Migration file names.'
  delta='## ADDED Requirements
### Requirement: Order belongs to a customer
The system SHALL refuse to store an order without a customer reference.

#### Scenario: Missing customer reference
- **WHEN** an order without a customer reference is stored
- **THEN** the database rejects it'
  coverage='| orders/missing-customer-reference | Task 1 |'
  tasks='### Task 1: Make customer_ref required (orders-db)

**Files:** the next migration(s) in `orders-db/migrations/`; an integration test in `api/src/integrationTest/`.

- [ ] **Step 1:** Write the failing integration test `missingCustomerReference_isRejected` tagged
  `spec:orders/missing-customer-reference`.
- [ ] **Step 2:** Make `orders.customer_ref` required on the populated table.
- [ ] **Step 3:** Run `(cd api && ./gradlew check)`; commit `feat(orders): customer_ref required`.'
  approve 2026-11-25-require-customer-ref "Require customer reference"
  ;;
*) echo "unknown mode $mode" >&2; exit 2 ;;
esac
