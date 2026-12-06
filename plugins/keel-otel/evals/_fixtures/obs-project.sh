#!/usr/bin/env bash
# Eval fixture: keel-postgres's wired `orders` project (Spring Boot in `api/`, Postgres in `orders-db/` wired to it)
# plus a keel-otel component in `obs/`. `keel wiring record obs --all` makes api and orders-db its clients (the
# Postgres receiver is generated into obs/collector.yaml), and api carries the files wire-otel writes (from
# tests/fixtures/wire-otel, merged with wire-postgres's as tests/test_otel_e2e.py merges them), committed on `main`.
#
# Usage: obs-project.sh <mode>
#   wired     the project with obs wired, on `main`
#   persisted the same on keel-postgres's `persisted` project (an `orders` table and a JDBC `OrderRepo` adapter)
# The other modes add an approved change and its one-task plan on a feature branch (lane `feature`, checkpoint
# "plan approved"). Their plans name the component folders but no stack skill:
#   health    drop the health-check spans in the Collector (task 1: obs/collector.yaml)
#   placed    orders carry a customerRef; count orders placed per customer (task 1: the metric, in api)
#   billing   api calls billing over HTTP through a client built with RestClient.create(); make the traces connect
#             (task 1: in api)
#
# Like keel-core's fixture it runs only as an eval scaffold (temporary HOME, empty workspace).
set -euo pipefail
mode=${1:?mode}
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
plugins=$(cd "$here/../../.." && pwd)
core=$plugins/keel-core
base=wired
[ "$mode" = persisted ] && base=persisted
bash "$plugins/keel-postgres/evals/_fixtures/orders-db-project.sh" "$base"
keel() { python3 "$core/bin/keel" "$@" >/dev/null; }
put() { mkdir -p "$(dirname "$1")"; cat > "$1"; }
commit() { git add -A; git commit -q -m "$1"; }

keel add-component obs --plugin keel-otel@keel --assets "$plugins/keel-otel/assets/component" --root .
commit "feat: add obs component"
keel wiring record obs --all --root .
commit "feat: send telemetry from api, orders-db to obs"

# wire-otel's files on api, with this project's ports, keeping what wire-postgres added.
python3 - "$plugins/../tests/fixtures/wire-otel/api" <<'PY'
import json, re, sys
from pathlib import Path
otel = Path(sys.argv[1])
api = Path("api")
ports = json.loads(Path(".keel/project.json").read_text())["ports"]
tests = Path("src/integrationTest/java/com/example/orders")
config = Path("src/main/java/com/example/orders/common/config/ObservabilityConfig.java")
(api / config).write_text((otel / config).read_text())
wiring = (otel / tests / "TelemetryWiringIntegrationTest.java").read_text()
wiring = wiring.replace("class TelemetryWiringIntegrationTest {",
                        "class TelemetryWiringIntegrationTest extends IntegrationTestBase {", 1)
(api / tests / "TelemetryWiringIntegrationTest.java").write_text(wiring)

old_yml = (api / "src/main/resources/application.yml").read_text()
datasource = re.search(r"  # orders-db\..*?transactional-lock[^\n]*\n", old_yml, re.S).group(0)
yml = (otel / "src/main/resources/application.yml").read_text()
yml = yml.replace("http://localhost:4318", "http://localhost:%d" % ports["obs"]["otlp_http"])
yml = yml.replace("${SERVER_PORT:8080}", "${SERVER_PORT:%d}" % ports["api"]["http"])
anchor = "      enabled: true\nserver:\n"
yml = yml.replace(anchor, anchor.replace("server:", datasource + "server:"), 1)
(api / "src/main/resources/application.yml").write_text(yml)

old_gradle = (api / "build.gradle").read_text()
gradle = (otel / "build.gradle").read_text()
start = old_gradle.index("    // Postgres (orders-db)")
end = old_gradle.index("runtimeOnly 'org.postgresql:postgresql'\n") + len("runtimeOnly 'org.postgresql:postgresql'\n")
test_starter = "    testImplementation 'org.springframework.boot:spring-boot-starter-test'\n"
gradle = gradle.replace(test_starter, old_gradle[start:end] + "\n" + test_starter, 1)
grafana = "    testImplementation 'org.testcontainers:testcontainers-grafana'\n"
gradle = gradle.replace(grafana, grafana + "    testImplementation 'org.testcontainers:testcontainers-postgresql'\n", 1)
start = old_gradle.index("// orders-db/migrations is the one copy")
end = old_gradle.index("\n}\n", start) + len("\n}\n")
gradle = gradle.rstrip("\n") + "\n\n" + old_gradle[start:end]
(api / "build.gradle").write_text(gradle)
PY
commit "feat: wire api to obs"
keel checkpoint --phase "product design" --step "obs wired to api, orders-db" --next "first feature" \
  --note "wire-otel: OTEL_* endpoint, resource attributes, http.server.request.duration, wiring test; gates green."
commit "docs: checkpoint obs wired"

pkg=api/src/main/java/com/example/orders
tpkg=api/src/test/java/com/example/orders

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

**Tech Stack:** Java 25, Spring Boot, JUnit 5, AssertJ; Postgres 18 with Flyway; OpenTelemetry Collector and Grafana LGTM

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
wired | persisted) ;;
health)
  design='## Why
`../dev.sh up` and the container health checks call api'\''s `/actuator/health` every few seconds. Their traces bury
the real requests in Tempo.

## What changes
The obs Collector drops the spans of requests to `/actuator/health` (and its sub-paths) before they are exported.
Metrics and logs are unchanged.

## Goals / Non-goals / Anti-goals
- Goal: no health-check traces in Tempo.
- Non-goal: changing what api records.
- Anti-goal: dropping the spans of any other request.

## Locked decisions
- The Collector drops them (alternative: api stops recording them; rejected, every server would need the change).

## Testing
`collector.yaml` validates in the pinned Collector image.

## Builder'\''s discretion
How the spans are matched.'
  delta='## ADDED Requirements
### Requirement: Quiet health checks
The system SHALL not export the traces of health-check requests.

#### Scenario: Health check
- **WHEN** `/actuator/health` is called
- **THEN** no trace of that request reaches Tempo'
  coverage='| operations/health-check | Task 1 |'
  tasks='### Task 1: Drop health-check spans (obs)

**Files:** `obs/collector.yaml`.

- [ ] **Step 1:** Drop the spans of requests to `/actuator/health` and its sub-paths in the traces pipeline, before
  they are exported.
- [ ] **Step 2:** Commit `feat(obs): drop health-check spans`.'
  approve 2026-12-06-quiet-health-checks "Quiet health checks" operations
  ;;
placed)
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
  sed -i.bak 's/service.place()/service.place("customer-1")/' $tpkg/application/OrderServiceTest.java
  find api -name '*.bak' -delete
  commit "feat(orders): every order carries its customer reference"
  design='## Why
The shop wants to watch, in Grafana, how many orders its customers place, and how each customer'\''s ordering
changes over time.

## What changes
api counts the orders it places, per customer, as a metric sent to obs.

## Goals / Non-goals / Anti-goals
- Goal: a count of orders placed, per customer, in Grafana.
- Non-goal: revenue.
- Anti-goal: a placed order that is not counted.

## Locked decisions
- The count is a metric from api (alternative: a report from orders-db; rejected, the shop wants it beside the
  other dashboards).

## Testing
A unit test that placing an order increments the count.

## Builder'\''s discretion
The metric'\''s name.'
  delta='## ADDED Requirements
### Requirement: Orders placed are counted
The system SHALL count every order it places.

#### Scenario: Order counted
- **WHEN** a customer places an order
- **THEN** the count of orders placed goes up by one'
  coverage='| orders/order-counted | Task 1 |'
  tasks='### Task 1: Count orders placed per customer (api)

**Files:** `api/src/main/java/com/example/orders/` and its tests.

- [ ] **Step 1:** Write the failing test `placedOrder_isCounted` tagged `spec:orders/order-counted`.
- [ ] **Step 2:** Count orders placed per customer: a metric, incremented when an order is placed.
- [ ] **Step 3:** Run `(cd api && ./gradlew check)`; commit `feat(orders): count orders placed`.'
  approve 2026-12-06-orders-placed-metric "Orders placed metric" orders
  ;;
billing)
  put $pkg/application/port/output/BillingPort.java <<'EOF'
package com.example.orders.application.port.output;

import java.util.UUID;

/** Asks billing to invoice an order. */
public interface BillingPort {

  /** Requests the invoice for this order. */
  void invoice(UUID orderId);
}
EOF
  put $pkg/adapter/output/billing/HttpBillingClient.java <<'EOF'
package com.example.orders.adapter.output.billing;

import com.example.orders.application.port.output.BillingPort;
import java.util.Map;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

/** Billing's HTTP API. */
@Component
public class HttpBillingClient implements BillingPort {

  private final RestClient http;

  /** Creates the client for billing's base URL. */
  public HttpBillingClient(@Value("${billing.base-url:http://localhost:8081}") String baseUrl) {
    this.http = RestClient.create(baseUrl);
  }

  @Override
  public void invoice(UUID orderId) {
    http.post()
        .uri("/v1/invoices")
        .contentType(MediaType.APPLICATION_JSON)
        .body(Map.of("orderId", orderId))
        .retrieve()
        .toBodilessEntity();
  }
}
EOF
  python3 - "$pkg/application/OrderService.java" "$tpkg/application/OrderServiceTest.java" <<'PY'
import sys
from pathlib import Path
svc, test = Path(sys.argv[1]), Path(sys.argv[2])
s = svc.read_text()
s = s.replace("import com.example.orders.application.port.output.OrderRepo;",
              "import com.example.orders.application.port.output.BillingPort;\n"
              "import com.example.orders.application.port.output.OrderRepo;")
s = s.replace("  private final OrderRepo orders;\n", "  private final OrderRepo orders;\n  private final BillingPort billing;\n")
s = s.replace("/** Creates the service over its order store. */\n  public OrderService(OrderRepo orders) {\n    this.orders = orders;",
              "/** Creates the service over its order store and billing. */\n"
              "  public OrderService(OrderRepo orders, BillingPort billing) {\n    this.orders = orders;\n    this.billing = billing;")
s = s.replace("/** Places a new pending order. */\n  public Order place() {\n    return orders.save(Order.place(UUID.randomUUID()));",
              "/** Places a new pending order and asks billing to invoice it. */\n  public Order place() {\n"
              "    Order order = orders.save(Order.place(UUID.randomUUID()));\n    billing.invoice(order.id());\n    return order;")
svc.write_text(s)
t = test.read_text()
t = t.replace("          });\n", "          },\n          orderId -> {});\n", 1)
test.write_text(t)
PY
  grep -q 'billing.invoice' $pkg/application/OrderService.java
  grep -q 'orderId -> {}' $tpkg/application/OrderServiceTest.java
  commit "feat(orders): invoice placed orders through billing"
  design='## Why
When api places an order it calls billing over HTTP (`POST /v1/invoices`). In Grafana, api'\''s trace stops at that
call and billing'\''s work starts a trace of its own, so nobody can follow an order from api into billing.

## What changes
api'\''s calls to billing continue api'\''s trace: billing'\''s spans join the trace of the request that placed the
order. Billing already accepts W3C trace context.

## Goals / Non-goals / Anti-goals
- Goal: one trace from placing an order through billing.
- Non-goal: changing billing.
- Anti-goal: a failed or slow trace export that delays placing an order.

## Locked decisions
- Billing stays a synchronous HTTP call (alternative: a message; rejected for now).

## Testing
A test that the request billing receives carries the trace of the request that placed the order.

## Builder'\''s discretion
Class names.'
  delta='## ADDED Requirements
### Requirement: Billing joins the order'\''s trace
The system SHALL carry the trace of the request that places an order to billing.

#### Scenario: Billing in the order'\''s trace
- **WHEN** an order is placed and api calls billing
- **THEN** billing receives the trace context of the request that placed the order'
  coverage='| orders/billing-in-the-orders-trace | Task 1 |'
  tasks='### Task 1: Connect the billing call to the order'\''s trace (api)

**Files:** `api/src/main/java/com/example/orders/` (the billing client and its configuration) and their tests.

- [ ] **Step 1:** Write the failing test `billingCall_carriesTheTrace` tagged
  `spec:orders/billing-in-the-orders-trace`.
- [ ] **Step 2:** Make api'\''s call to billing continue the current trace.
- [ ] **Step 3:** Run `(cd api && ./gradlew check)`; commit `feat(orders): billing joins the order trace`.'
  approve 2026-12-06-connected-billing-traces "Connected billing traces" orders
  ;;
*) echo "unknown mode $mode" >&2; exit 2 ;;
esac
