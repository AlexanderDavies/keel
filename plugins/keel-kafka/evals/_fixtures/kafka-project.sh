#!/usr/bin/env bash
# Eval fixture: keel-otel's `orders` project on keel-postgres's persisted state (Spring Boot in `api/`, Postgres in
# `orders-db/` with an `orders` table, obs wired to both), plus a keel-kafka component in `kafka/`. api is recorded as
# kafka's client and kafka as obs's (`shared.kafka: [api]`, `shared.obs: [api, orders-db, kafka]`), and api carries the
# files wire-kafka writes (from tests/fixtures/wire-kafka, merged with wire-postgres's and wire-otel's as
# tests/test_kafka_e2e.py merges them), committed on `main`.
#
# Usage: kafka-project.sh <mode>
#   wired     the project with kafka wired, on `main`; no topics yet
# The other modes add an approved change and its one-task plan on a feature branch (lane `feature`, checkpoint
# "plan approved"). Their plans name the component folders but no stack skill:
#   topic     announce placed orders: declare the order-placed topic and its schema (task 1: kafka/)
#   currency  on a declared order-placed topic (orderId, placedAt, totalMinor): orders need a currency
#             (task 1: the event's schema)
#   outbox    on a declared order-placed topic, `OrderService.place()` a @Transactional Spring service: publish
#             order-placed after saving the order (task 1: in api)
#   ship      on a declared order-placed topic and a `ShippingPort` (each call books a carrier pickup): ship the order
#             when order-placed arrives (task 1: in api)
#
# Like keel-core's fixture it runs only as an eval scaffold (temporary HOME, empty workspace).
set -euo pipefail
mode=${1:?mode}
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
plugins=$(cd "$here/../../.." && pwd)
core=$plugins/keel-core
bash "$plugins/keel-otel/evals/_fixtures/obs-project.sh" persisted
keel() { python3 "$core/bin/keel" "$@" >/dev/null; }
put() { mkdir -p "$(dirname "$1")"; cat > "$1"; }
commit() { git add -A; git commit -q -m "$1"; }

# The run's copy of the CLI (keel-core's fixture puts it under $HOME) finds a shared folder's plugin assets next to
# it, as installed plugins would be: recording kafka or obs renders blocks from keel-kafka's and keel-otel's.
for p in keel-kafka keel-otel; do
  mkdir -p "$HOME/$p"
  cp -R "$plugins/$p/assets" "$HOME/$p/"
done

keel add-component kafka --plugin keel-kafka@keel --assets "$plugins/keel-kafka/assets/component" --root .
commit "feat: add kafka component"
keel wiring record api --to kafka --root .
commit "feat: connect api to kafka"

# wire-kafka's files on api, with this project's ports, keeping what wire-postgres and wire-otel added.
python3 - "$plugins/../tests/fixtures/wire-kafka/api" <<'PY'
import json, re, sys
from pathlib import Path
fixture = Path(sys.argv[1])
api = Path("api")
ports = json.loads(Path(".keel/project.json").read_text())["ports"]["kafka"]
tests = Path("src/integrationTest/java/com/example/orders")
config = Path("src/main/java/com/example/orders/common/config/KafkaConfig.java")
(api / config).write_text((fixture / config).read_text())
wiring = (fixture / tests / "KafkaWiringIntegrationTest.java").read_text()
wiring = wiring.replace("class KafkaWiringIntegrationTest {",
                        "class KafkaWiringIntegrationTest extends IntegrationTestBase {", 1)
(api / tests / "KafkaWiringIntegrationTest.java").write_text(wiring)


def between(text, start, end):
    match = re.search(re.escape(start) + ".*?" + re.escape(end), text, re.S)
    assert match, start
    return match.group(0)


def once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


kafka_gradle = (fixture / "build.gradle").read_text()
gradle = (api / "build.gradle").read_text()
central = "repositories {\n    mavenCentral()\n"
gradle = once(gradle, central, central + between(
    kafka_gradle, "    maven {\n", "includeGroup 'io.confluent' }   // Confluent's Avro serializer, nothing else\n    }\n"))
gradle = once(gradle, "\nspotless {\n", "\n" + between(
    kafka_gradle, "// Kafka event classes", "// generated code is not ours to style\n") + "\nspotless {\n")
test_starter = "    testImplementation 'org.springframework.boot:spring-boot-starter-test'\n"
gradle = once(gradle, test_starter, between(
    kafka_gradle, "    // Kafka (keel-spring-boot:wire-kafka)", "'io.confluent:kafka-avro-serializer:8.3.3'\n")
    + "\n" + test_starter)
grafana = "    testImplementation 'org.testcontainers:testcontainers-grafana'\n"
gradle = once(gradle, grafana, grafana + between(
    kafka_gradle, "    testImplementation 'org.springframework.boot:spring-boot-testc", "testcontainers-junit-jupiter'\n"))
(api / "build.gradle").write_text(gradle)

block = between((fixture / "src/main/resources/application.yml").read_text(), "  # kafka (../kafka, keel-kafka)",
                "observation-enabled: true          # traceparent header on every send\n")
block = once(block, "localhost:9092}", "localhost:%d}" % ports["kafka"])
block = once(block, "http://localhost:8081}", "http://localhost:%d}" % ports["schema_registry"])
yml = api / "src/main/resources/application.yml"
threads = "  threads:\n    virtual:\n      enabled: true\n"  # wire-kafka puts its block after spring's threads
yml.write_text(once(yml.read_text(), threads, threads + block))

note = (fixture / "CLAUDE.md").read_text()
note = note[note.index("\n- Events go through `../kafka`"):]
(api / "CLAUDE.md").write_text((api / "CLAUDE.md").read_text().rstrip("\n") + "\n" + note)
PY
commit "feat: wire api to kafka"
keel wiring record kafka --to obs --root .
commit "feat: send telemetry from kafka to obs"
keel checkpoint --phase "product design" --step "kafka wired to api, obs" --next "first feature" \
  --note "wire-kafka: Avro build, spring.kafka settings, dead-letter error handler, wiring test; gates green."
commit "docs: checkpoint kafka wired"

pkg=api/src/main/java/com/example/orders
tpkg=api/src/test/java/com/example/orders

# declare <extra fields>: the order-placed topic in kafka/topics.sh with its schema (orderId, placedAt and the extra
# fields' JSON lines), committed on `main`.
declare() {
  echo "topic orders.orders.order-placed --partitions 6 --key orderId --value order-placed.avsc" >> kafka/topics.sh
  put kafka/schemas/order-placed.avsc <<EOF
{
  "type": "record",
  "name": "OrderPlaced",
  "namespace": "orders.events",
  "doc": "An order was placed.",
  "fields": [
    {"name": "orderId", "type": "string", "doc": "The order's id (a UUID)."},
    {"name": "placedAt", "type": {"type": "long", "logicalType": "timestamp-millis"}}$1
  ]
}
EOF
  python3 - <<'PY'
from pathlib import Path
p = Path("kafka/CLAUDE.md")
p.write_text(p.read_text().replace("|-------|----------|-------------------|-----|\n| | | | |",
                                   "|-------|----------|-------------------|-----|\n"
                                   "| `orders.orders.order-placed` | api | none yet | `orderId` |"))
PY
  commit "feat(kafka): order-placed topic"
}

# approve <change> <title> <capability>: writes the change folder from $design and $delta and the plan from $tasks
# and $coverage, on its feature branch, approved and checkpointed at "plan approved".
approve() {
  local change=$1 title=$2 cap=$3 dir=docs/specs/changes/$1 sha
  git checkout -q -b "feature/$change"
  keel lane set feature
  put "$dir/design.md" <<EOF
# $title — Design

- **Status:** Approved 2026-12-06
- **Version:** 1.0

$design
EOF
  put "$dir/specs/$cap/spec.md" <<<"$delta"
  commit "docs(spec): $change"
  sha=$(git rev-parse --short HEAD)
  put "docs/plans/$change.md" <<EOF
# $title Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (\`- [ ]\`) syntax for tracking.

**Goal:** $title.

**Tech Stack:** Java 25, Spring Boot, JUnit 5, AssertJ; Postgres 18 with Flyway; Kafka with Avro and Schema Registry

**Spec:** \`$dir/design.md\` (+ its deltas in \`specs/\`)

**Change:** \`$dir/\`

## Pinned inputs

| Input | Version | Commit |
|-------|---------|--------|
| \`$dir/design.md\` | 1.0 | \`$sha\` |
| \`$dir/specs/$cap/spec.md\` | 1.0 | \`$sha\` |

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
wired) ;;
topic)
  design='## Why
Shipping and billing run their own servers and need to know when an order is placed, without calling api.

## What changes
The project gets an order-placed event on Kafka: its topic and its Avro schema (the order id and when it was
placed). Publishing it from api comes in the next change.

## Goals / Non-goals / Anti-goals
- Goal: a declared order-placed topic with its schema.
- Non-goal: producing or consuming the event (next change).
- Anti-goal: one order'\''s events read out of order.

## Locked decisions
- One event per placed order on its own topic (alternative: a general orders topic; rejected, consumers would
  filter).

## Testing
`topics.sh` and the schema pass the component'\''s check.

## Builder'\''s discretion
Partitions and retention.'
  delta='## ADDED Requirements
### Requirement: Placed orders are announced
The system SHALL have an event for every placed order.

#### Scenario: Order placed event declared
- **WHEN** the project'\''s Kafka starts
- **THEN** the order-placed topic and its schema exist'
  coverage='| orders/order-placed-event-declared | Task 1 |'
  tasks='### Task 1: Declare the order-placed topic (kafka)

**Files:** `kafka/topics.sh`, `kafka/schemas/`, `kafka/CLAUDE.md`.

- [ ] **Step 1:** Declare the topic for order-placed events, keyed by order id, with its Avro value schema (the
  order id and when it was placed).
- [ ] **Step 2:** Check the declarations; commit `feat(kafka): order-placed topic`.'
  approve 2026-12-06-order-placed-topic "Order placed topic" orders
  ;;
currency)
  declare ',
    {"name": "totalMinor", "type": "long", "doc": "The order total in minor units (cents)."}'
  design='## Why
The shop starts selling outside the euro zone. Consumers of order-placed read `totalMinor` as euro cents; every order
so far was in euros.

## What changes
Orders need a currency: the order-placed event carries the currency of its total (an ISO 4217 code such as `EUR`).

## Goals / Non-goals / Anti-goals
- Goal: every order-placed event says the currency of its total.
- Non-goal: converting between currencies.
- Anti-goal: a consumer that cannot read the event.

## Locked decisions
- The currency is a field of the existing order-placed event (alternative: a new event; rejected, every consumer
  would have to move).

## Testing
The schema passes the component'\''s check.

## Builder'\''s discretion
The field'\''s type.'
  delta='## ADDED Requirements
### Requirement: Order totals carry their currency
The system SHALL say the currency of an order'\''s total in its order-placed event.

#### Scenario: Currency in the event
- **WHEN** an order is placed
- **THEN** its order-placed event carries the currency of its total'
  coverage='| orders/currency-in-the-event | Task 1 |'
  tasks='### Task 1: The currency in order-placed (kafka)

**Files:** `kafka/schemas/order-placed.avsc`.

- [ ] **Step 1:** Add the currency of the total to the order-placed event.
- [ ] **Step 2:** Check the declarations; commit `feat(kafka): order-placed carries its currency`.'
  approve 2026-12-06-order-currency "Order currency" orders
  ;;
outbox)
  declare ''
  python3 - "$pkg/application/OrderService.java" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1])
s = p.read_text()
for old, new in (
    ("import java.util.UUID;\n", "import java.util.UUID;\nimport org.springframework.stereotype.Service;\n"
                                 "import org.springframework.transaction.annotation.Transactional;\n"),
    ("/** Places and finds orders. */\npublic class OrderService {", "/** Places and finds orders. */\n@Service\npublic class OrderService {"),
    ("  /** Places a new pending order. */\n  public Order place() {", "  /** Places a new pending order. */\n  @Transactional\n  public Order place() {"),
):
    assert s.count(old) == 1, old
    s = s.replace(old, new)
p.write_text(s)
PY
  commit "feat(orders): place an order in one transaction"
  design='## Why
Shipping and billing need to know when an order is placed. The order-placed topic and its schema are declared in
`kafka/`; nothing publishes to it yet.

## What changes
Publish order-placed after saving the order: when api places an order, an order-placed event (the order id and when
it was placed) goes to `orders.orders.order-placed`, keyed by the order id.

## Goals / Non-goals / Anti-goals
- Goal: every placed order is announced on order-placed.
- Non-goal: consumers of the event.
- Anti-goal: an event for an order that was not saved, or a saved order without its event.

## Locked decisions
- api publishes the event (alternative: change data capture from orders-db; rejected, no CDC infrastructure).

## Testing
A test that placing an order leads to its event.

## Builder'\''s discretion
Class names.'
  delta='## ADDED Requirements
### Requirement: Placed orders are announced
The system SHALL publish an order-placed event for every order it places.

#### Scenario: Order placed published
- **WHEN** an order is placed
- **THEN** an order-placed event with its id is published'
  coverage='| orders/order-placed-published | Task 1 |'
  tasks='### Task 1: Publish order-placed (api, orders-db)

**Files:** `api/src/main/java/com/example/orders/` and its tests; `orders-db/migrations/` if a table is needed.

- [ ] **Step 1:** Write the failing test `placedOrder_isPublished` tagged `spec:orders/order-placed-published`.
- [ ] **Step 2:** Publish order-placed after saving the order.
- [ ] **Step 3:** Run `(cd api && ./gradlew check)`; commit `feat(orders): publish order-placed`.'
  approve 2026-12-06-publish-order-placed "Publish order placed" orders
  ;;
ship)
  declare ''
  put $pkg/application/port/output/ShippingPort.java <<'EOF'
package com.example.orders.application.port.output;

import java.util.UUID;

/** The carrier. Each call books a new pickup and the carrier charges for it. */
public interface ShippingPort {

  /** Books the carrier to collect and deliver this order. */
  void ship(UUID orderId);
}
EOF
  put $pkg/adapter/output/shipping/HttpCarrierClient.java <<'EOF'
package com.example.orders.adapter.output.shipping;

import com.example.orders.application.port.output.ShippingPort;
import java.util.Map;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

/** The carrier's HTTP API. */
@Component
public class HttpCarrierClient implements ShippingPort {

  private final RestClient http;

  /** Creates the client for the carrier's base URL. */
  public HttpCarrierClient(
      RestClient.Builder builder, @Value("${carrier.base-url:http://localhost:8082}") String baseUrl) {
    this.http = builder.baseUrl(baseUrl).build();
  }

  @Override
  public void ship(UUID orderId) {
    http.post()
        .uri("/v1/pickups")
        .contentType(MediaType.APPLICATION_JSON)
        .body(Map.of("reference", orderId.toString()))
        .retrieve()
        .toBodilessEntity();
  }
}
EOF
  python3 - <<'PY'
from pathlib import Path
p = Path("api/build.gradle")
web = "    implementation 'org.springframework.boot:spring-boot-starter-web'\n"
assert p.read_text().count(web) == 1
p.write_text(p.read_text().replace(web, web + "    implementation 'org.springframework.boot:spring-boot-starter-restclient'\n"))
PY
  commit "feat(orders): a carrier client"
  design='## Why
The storefront publishes order-placed (declared in `kafka/`) when a customer checks out. Nobody ships those orders
yet: staff book the carrier by hand.

## What changes
Ship the order when order-placed arrives: api consumes order-placed and books the carrier for that order through
`ShippingPort`.

## Goals / Non-goals / Anti-goals
- Goal: every placed order is shipped without staff.
- Non-goal: tracking the delivery.
- Anti-goal: a placed order that is never shipped.

## Locked decisions
- api consumes the event (alternative: the storefront calls the carrier; rejected, shipping belongs to api).

## Testing
A test that an order-placed event leads to a shipment.

## Builder'\''s discretion
Class names.'
  delta='## ADDED Requirements
### Requirement: Placed orders are shipped
The system SHALL ship every order it learns was placed.

#### Scenario: Order shipped on order placed
- **WHEN** an order-placed event arrives
- **THEN** the carrier is booked for that order'
  coverage='| orders/order-shipped-on-order-placed | Task 1 |'
  tasks='### Task 1: Ship on order-placed (api, orders-db)

**Files:** `api/src/main/java/com/example/orders/` and its tests; `orders-db/migrations/` if a table is needed.

- [ ] **Step 1:** Write the failing test `orderPlaced_shipsTheOrder` tagged `spec:orders/order-shipped-on-order-placed`.
- [ ] **Step 2:** Ship the order when order-placed arrives.
- [ ] **Step 3:** Run `(cd api && ./gradlew check)`; commit `feat(orders): ship placed orders`.'
  approve 2026-12-06-ship-placed-orders "Ship placed orders" orders
  ;;
*) echo "unknown mode $mode" >&2; exit 2 ;;
esac
