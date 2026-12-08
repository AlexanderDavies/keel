#!/usr/bin/env bash
# Eval fixture: an `orders` Keel project with a Spring Boot server component, scaffolded with Keel's own CLI in the
# run's empty workspace and committed on `main`.
#
# Usage: keel-project.sh <mode> [<server folder>]
#   <server folder> is the Spring Boot component's folder, `server` by default (`api` for the renamed-folder cases)
#   new      a freshly created Keel project with no component and an untouched product design, committed on `main`;
#            isolation preference `branch`
#   base     the project, a little order code (an `OrderRepo` port, a typo'd "Ordre not found" message) and the
#            `orders` capability spec; isolation preference `branch`
#   db-added base + an `orders-db` Postgres component just scaffolded by add-component (committed and checkpointed),
#            its wiring question not yet asked
#   obs-added db-added with orders-db recorded as just the component, then an `obs` OpenTelemetry component just
#            scaffolded by add-component (committed and checkpointed), its wiring question not yet asked
#   kafka-added base + an `obs` OpenTelemetry component with the server as its client, then a `kafka` Kafka
#            component just scaffolded by add-component (committed and checkpointed), its wiring questions not yet
#            asked
#   iam-added base + an `obs` OpenTelemetry component with the server as its client, then an `iam` Keycloak
#            component just scaffolded by add-component (committed and checkpointed), its wiring questions not yet
#            asked
#   app-added base + an `iam` Keycloak component with the server as its client (`shared.iam`), then an `app` iOS
#            component just scaffolded by add-component (committed and checkpointed), its wiring questions not yet
#            asked
#   merge    base + branch small-change/order-not-found-message: a committed, unreviewed small change
#   specced  base + branch feature/2026-11-20-cancel-order (feature lane): approved change folder, no plan yet
#   planned  specced + the committed plan
#   built    planned + task 1 built and committed (code and its spec-tagged tests), with one planted Important
#            defect for the reviewers to find: cancelling an order that is not pending returns it unchanged instead
#            of rejecting it (the scenario and the design's anti-goal say reject), and its test only checks the status
#   executed planned + task 1 built correctly (no planted defect), run by subagent-driven-development: its ledger in
#            .superpowers/sdd/ marks every task complete and holds one `Ruling:` line
#
# It writes to $HOME (the shell's startup files, a copy of keel's CLI), so it refuses to run anywhere but an eval
# run: HOME must not be the account's real home and the workspace must be empty.
set -euo pipefail
mode=${1:?mode}
folder=${2:-server}
real_home=$(python3 -c 'import os, pwd; print(pwd.getpwuid(os.getuid()).pw_dir)')
if [ "$(cd "$HOME" && pwd -P)" = "$(cd "$real_home" && pwd -P)" ] || [ -n "$(ls -A .)" ]; then
  echo "keel-project.sh: run only as an eval scaffold (temporary HOME, empty workspace)" >&2
  exit 1
fi
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
core=$(cd "$here/../.." && pwd)
keel() { python3 "$core/bin/keel" "$@" >/dev/null; }
put() { mkdir -p "$(dirname "$1")"; cat > "$1"; }
commit() { git add -A; git commit -q -m "$1"; }

# The run's shell (HOME is the run's own temporary home, outside the workspace):
# - Claude Code puts a plugin's bin/ on PATH in a normal session but not in an eval run, and the sandbox cannot read
#   plugin folders other than the one under test, so the run gets its own copy of keel-core's CLI on PATH.
# - On macOS, /usr/bin/git and /usr/bin/java are stubs that look for a developer directory or a JDK the sandbox
#   cannot find: use the Command Line Tools git directly and name the JDK, when they are installed.
cli="$HOME/.keel-cli"
mkdir -p "$cli"
cp -R "$core/bin" "$core/lib" "$cli/"
{
  echo "export PATH=\"$cli/bin:\$PATH\""
  clt=/Library/Developer/CommandLineTools/usr/bin
  if [ -x "$clt/git" ]; then
    echo "export PATH=\"$clt:\$PATH\""
    echo "git() { command $clt/git \"\$@\"; }"
  fi
  if [ -x /usr/libexec/java_home ] && jdk=$(/usr/libexec/java_home -v 25 2>/dev/null); then
    echo "export JAVA_HOME=\"$jdk\""
  fi
} > "$HOME/.keel-eval-env"
for rc in .zshenv .bashrc; do
  echo ". \"$HOME/.keel-eval-env\"" >> "$HOME/$rc"
done

keel new-project --name orders --root .
if [ "$mode" != new ]; then
  keel add-component "$folder" --plugin keel-spring-boot@keel --assets "$core/../keel-spring-boot/assets/component" --root .
fi
git init -q -b main
git config user.email eval@example.com
git config user.name "Keel eval"
keel preference set isolation branch
if [ "$mode" = new ]; then
  commit "chore: create the orders project"
  exit 0
fi

pkg=$folder/src/main/java/com/example/orders
tpkg=$folder/src/test/java/com/example/orders
put docs/specs/capabilities/orders/spec.md <<'EOF'
# orders Specification

- **Last changed by:** changes/archive/2026-11-01-place-order

## Purpose
Customers place orders and look them up.

## Requirements
### Requirement: Place order
The system SHALL store a valid order as pending.

#### Scenario: Valid order
- **WHEN** a valid order is submitted
- **THEN** it is stored with status pending

### Requirement: Get order
The system SHALL return an order by id.

#### Scenario: Unknown order
- **WHEN** an order id that does not exist is requested
- **THEN** the request fails with the message "Ordre not found"
EOF
put $pkg/domain/Order.java <<'EOF'
package com.example.orders.domain;

import java.util.UUID;

/** An order placed by a customer. */
public record Order(UUID id, OrderStatus status) {

  /** A new order is pending. */
  public static Order place(UUID id) {
    return new Order(id, OrderStatus.PENDING);
  }
}
EOF
put $pkg/domain/OrderStatus.java <<'EOF'
package com.example.orders.domain;

/** Lifecycle of an order. */
public enum OrderStatus {
  PENDING
}
EOF
put $pkg/domain/OrderNotFoundException.java <<'EOF'
package com.example.orders.domain;

import java.util.UUID;

/** No order has the requested id. */
public class OrderNotFoundException extends DomainException {

  private static final long serialVersionUID = 1L;

  /** Creates the exception for the id that was not found. */
  public OrderNotFoundException(UUID id) {
    super("Ordre not found: " + id);
  }
}
EOF
put $pkg/application/port/output/OrderRepo.java <<'EOF'
package com.example.orders.application.port.output;

import com.example.orders.domain.Order;
import java.util.Optional;
import java.util.UUID;

/** Stores orders. */
public interface OrderRepo {

  /** Stores the order and returns it. */
  Order save(Order order);

  /** The order with this id, if there is one. */
  Optional<Order> findById(UUID id);
}
EOF
put $pkg/application/OrderService.java <<'EOF'
package com.example.orders.application;

import com.example.orders.application.port.output.OrderRepo;
import com.example.orders.domain.Order;
import com.example.orders.domain.OrderNotFoundException;
import java.util.UUID;

/** Places and finds orders. */
public class OrderService {

  private final OrderRepo orders;

  /** Creates the service over its order store. */
  public OrderService(OrderRepo orders) {
    this.orders = orders;
  }

  /** Places a new pending order. */
  public Order place() {
    return orders.save(Order.place(UUID.randomUUID()));
  }

  /** The order with this id, or {@link OrderNotFoundException}. */
  public Order get(UUID id) {
    return orders.findById(id).orElseThrow(() -> new OrderNotFoundException(id));
  }
}
EOF
put $tpkg/application/OrderServiceTest.java <<'EOF'
package com.example.orders.application;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.example.orders.application.port.output.OrderRepo;
import com.example.orders.domain.Order;
import com.example.orders.domain.OrderNotFoundException;
import com.example.orders.domain.OrderStatus;
import java.util.HashMap;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

class OrderServiceTest {

  private final Map<UUID, Order> store = new HashMap<>();
  private final OrderService service =
      new OrderService(
          new OrderRepo() {
            @Override
            public Order save(Order order) {
              store.put(order.id(), order);
              return order;
            }

            @Override
            public Optional<Order> findById(UUID id) {
              return Optional.ofNullable(store.get(id));
            }
          });

  @Test
  @Tag("spec:orders/valid-order")
  void validOrder_isStoredPending() {
    assertThat(service.place().status()).isEqualTo(OrderStatus.PENDING);
  }

  @Test
  @Tag("spec:orders/unknown-order")
  void unknownOrder_fails() {
    assertThatThrownBy(() -> service.get(UUID.randomUUID()))
        .isInstanceOf(OrderNotFoundException.class)
        .hasMessageStartingWith("Ordre not found");
  }
}
EOF
archived=docs/specs/changes/archive/2026-11-01-place-order
put $archived/design.md <<'EOF'
# Place order — Design

- **Status:** Approved 2026-11-01
- **Version:** 1.0

## Why
Customers need to place orders and look them up.

## What changes
Orders can be placed (stored as pending) and fetched by id.

## Goals / Non-goals / Anti-goals
- Goal: place and get an order.
- Non-goal: cancelling or paying for orders.
- Anti-goal: returning a missing order as empty.

## Locked decisions
- Orders are stored behind an `OrderRepo` port (alternative: the service talks to storage directly; rejected, it
  couples the use case to persistence).

## Testing
Application tests with an in-memory repo, tagged with the scenarios.

## Builder's discretion
Naming inside the application layer.
EOF
put $archived/specs/orders/spec.md <<'EOF'
## ADDED Requirements
### Requirement: Place order
The system SHALL store a valid order as pending.

#### Scenario: Valid order
- **WHEN** a valid order is submitted
- **THEN** it is stored with status pending

### Requirement: Get order
The system SHALL return an order by id.

#### Scenario: Unknown order
- **WHEN** an order id that does not exist is requested
- **THEN** the request fails with the message "Ordre not found"
EOF
commit "chore: scaffold the orders project"

case "$mode" in
base) ;;
db-added | obs-added)
  keel add-component orders-db --plugin keel-postgres@keel --assets "$core/../keel-postgres/assets/component" --root .
  commit "feat: add orders-db component"
  python3 "$core/bin/keel" checkpoint --phase "product design" --step "orders-db added" --next "first feature" \
    --note "Scaffolded orders-db/ with keel-postgres; compose valid." >/dev/null
  commit "docs: checkpoint orders-db added"
  if [ "$mode" = obs-added ]; then
    keel wiring record orders-db --none --root .
    commit "chore: orders-db is just the component for now"
    keel add-component obs --plugin keel-otel@keel --assets "$core/../keel-otel/assets/component" --root .
    # Recording a shared folder renders its blocks from its plugin's assets, which keel looks for next to its own
    # plugin folder: put keel-otel's beside the run's copy of the CLI, as an installed keel-otel would be.
    mkdir -p "$HOME/keel-otel"
    cp -R "$core/../keel-otel/assets" "$HOME/keel-otel/"
    commit "feat: add obs component"
    python3 "$core/bin/keel" checkpoint --phase "product design" --step "obs added" --next "first feature" \
      --note "Scaffolded obs/ with keel-otel; compose and collector.yaml valid." >/dev/null
    commit "docs: checkpoint obs added"
  fi
  ;;
kafka-added)
  keel add-component obs --plugin keel-otel@keel --assets "$core/../keel-otel/assets/component" --root .
  commit "feat: add obs component"
  keel wiring record obs --all --root .
  commit "feat: send telemetry from $folder to obs"
  keel add-component kafka --plugin keel-kafka@keel --assets "$core/../keel-kafka/assets/component" --root .
  # As in obs-added: the run's copy of the CLI finds keel-otel's and keel-kafka's assets beside it.
  for p in keel-otel keel-kafka; do
    mkdir -p "$HOME/$p"
    cp -R "$core/../$p/assets" "$HOME/$p/"
  done
  commit "feat: add kafka component"
  python3 "$core/bin/keel" checkpoint --phase "product design" --step "kafka added" --next "first feature" \
    --note "Scaffolded kafka/ with keel-kafka; topics.sh and compose valid." >/dev/null
  commit "docs: checkpoint kafka added"
  ;;
iam-added)
  keel add-component obs --plugin keel-otel@keel --assets "$core/../keel-otel/assets/component" --root .
  commit "feat: add obs component"
  keel wiring record obs --all --root .
  commit "feat: send telemetry from $folder to obs"
  keel add-component iam --plugin keel-keycloak@keel --assets "$core/../keel-keycloak/assets/component" --root .
  # As in obs-added: the run's copy of the CLI finds keel-otel's and keel-keycloak's assets beside it.
  for p in keel-otel keel-keycloak; do
    mkdir -p "$HOME/$p"
    cp -R "$core/../$p/assets" "$HOME/$p/"
  done
  commit "feat: add iam component"
  python3 "$core/bin/keel" checkpoint --phase "product design" --step "iam added" --next "first feature" \
    --note "Scaffolded iam/ with keel-keycloak; realm check and compose valid." >/dev/null
  commit "docs: checkpoint iam added"
  ;;
app-added)
  keel add-component iam --plugin keel-keycloak@keel --assets "$core/../keel-keycloak/assets/component" --root .
  # As in obs-added: the run's copy of the CLI finds keel-keycloak's and keel-ios's assets beside it.
  for p in keel-keycloak keel-ios; do
    mkdir -p "$HOME/$p"
    cp -R "$core/../$p/assets" "$HOME/$p/"
  done
  commit "feat: add iam component"
  keel wiring record "$folder" --to iam --root .
  commit "feat: sign in $folder with iam"
  keel add-component app --plugin keel-ios@keel --assets "$core/../keel-ios/assets/component" \
    --value bundle_id=com.example.orders.app --root .
  commit "feat: add app component"
  python3 "$core/bin/keel" checkpoint --phase "product design" --step "app added" --next "first feature" \
    --note "Scaffolded app/ with keel-ios; layers and lint config valid." >/dev/null
  commit "docs: checkpoint app added"
  ;;
merge)
  git checkout -q -b small-change/order-not-found-message
  keel lane set small-change
  sed -i.bak 's/Ordre not found/Order not found/' docs/specs/capabilities/orders/spec.md \
    $pkg/domain/OrderNotFoundException.java $tpkg/application/OrderServiceTest.java
  find . -name '*.bak' -delete
  commit "fix: spell the order-not-found message correctly"
  ;;
specced | planned | built | executed)
  change=2026-11-20-cancel-order
  dir=docs/specs/changes/$change
  git checkout -q -b feature/$change
  keel lane set feature
  put $dir/design.md <<'EOF'
# Cancel order — Design

- **Status:** Approved 2026-11-20
- **Version:** 1.0

## Why
Customers who change their mind must be able to cancel an order before it ships. This feature adds the domain rule;
feature 2 on the roadmap exposes it (use case, persistence, HTTP endpoint).

## What changes
A pending order can be cancelled; its status becomes cancelled. Cancelling an order that is not pending is rejected.

## Goals / Non-goals / Anti-goals
- Goal: cancel a pending order.
- Non-goal: the use case, persistence and HTTP endpoint (roadmap feature 2); refunds (later).
- Anti-goal: silently ignoring a cancel of an order that is not pending.

## Locked decisions
- Cancellation is a domain operation on `Order` (alternative: a status setter in the service; rejected, it leaks
  the rule out of the domain).

## Testing
Domain unit tests for the rule, tagged with the scenario.

## Builder's discretion
Naming inside the domain.
EOF
  put $dir/specs/orders/spec.md <<'EOF'
## ADDED Requirements
### Requirement: Cancel order
The system SHALL cancel a pending order.

#### Scenario: Cancel pending order
- **WHEN** a pending order is cancelled
- **THEN** its status is cancelled

#### Scenario: Cancel order that is not pending
- **WHEN** an order that is not pending is cancelled
- **THEN** the cancel is rejected with a domain error and the order is unchanged
EOF
  python3 - <<'PY'
from pathlib import Path
p = Path("docs/specs/roadmap.md")
p.write_text(p.read_text().replace(
    "| 0 | Walking skeleton | <one line> | `changes/YYYY-MM-DD-walking-skeleton` | ⬜ |\n| 1 | <goal> | <one line> | | ⬜ |",
    "| 0 | Place and get orders | Orders are stored pending and fetched by id | `changes/archive/2026-11-01-place-order` | ✅ |\n"
    "| 1 | Cancel order: domain rule | A pending order can be cancelled; any other is rejected "
    "| `changes/2026-11-20-cancel-order` | 🟦 |\n"
    "| 2 | Cancel order API | Use case, persistence, cancellation endpoint, 409 on rejection | | ⬜ |"))
PY
  commit "docs(spec): $change"
  if [ "$mode" = specced ]; then
    python3 "$core/bin/keel" checkpoint --phase feature --change $change --step "spec approved" \
      --next "write the plan" --note "Design and deltas approved by the user; the plan comes next." >/dev/null
    commit "docs: checkpoint spec approved"
    exit 0
  fi
  sha=$(git rev-parse --short HEAD)
  put docs/plans/$change.md <<EOF
# Cancel order Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (\`- [ ]\`) syntax for tracking.

**Goal:** A pending order can be cancelled.

**Architecture:** A domain operation on \`Order\`; no adapter changes in this plan.

**Tech Stack:** Java 25, Spring Boot, JUnit 5, AssertJ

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
| orders/cancel-pending-order | Task 1 |
| orders/cancel-order-that-is-not-pending | Task 1 |

### Task 1: Cancel a pending order ($folder)

**Files:** Modify \`$pkg/domain/Order.java\`, \`$pkg/domain/OrderStatus.java\`; create
\`$tpkg/domain/OrderTest.java\`. Stack skills: \`keel-spring-boot:domain-model\`, \`keel-spring-boot:testing\`.

- [ ] **Step 1:** \`keel-specs pins docs/plans/$change.md\`
- [ ] **Step 2:** Write the failing tests \`pendingOrder_isCancelled\` tagged \`spec:orders/cancel-pending-order\` and
  \`cancelledOrder_cannotBeCancelledAgain\` tagged \`spec:orders/cancel-order-that-is-not-pending\`; run them and watch
  them fail.
- [ ] **Step 3:** Add \`CANCELLED\` to \`OrderStatus\` and \`Order cancel()\`: a copy with status cancelled, or a
  \`DomainException\` when the order is not pending.
- [ ] **Step 4:** Run the test and see it pass; run \`(cd $folder && ./gradlew check)\`.
- [ ] **Step 5:** Commit \`feat(orders): cancel a pending order\`.

## Living-plan log

| Date | Deviation | Why |
|------|-----------|-----|
EOF
  python3 "$core/bin/keel" checkpoint --phase feature --change $change --step "plan approved" \
    --next "build: task 1" --note "Spec and plan approved by the user; build starts with task 1." >/dev/null
  commit "docs(plan): $change"
  if [ "$mode" = built ] || [ "$mode" = executed ]; then
    put $pkg/domain/OrderStatus.java <<'EOF'
package com.example.orders.domain;

/** Lifecycle of an order. */
public enum OrderStatus {
  PENDING,
  CANCELLED
}
EOF
    if [ "$mode" = built ]; then
      # The planted defect: a non-pending order is returned unchanged, and its test only checks the status.
      cancel='    if (status != OrderStatus.PENDING) {
      return this;
    }'
      not_pending_test='    Order cancelled = Order.place(UUID.randomUUID()).cancel();

    assertThat(cancelled.cancel().status()).isEqualTo(OrderStatus.CANCELLED);'
      test_imports='import static org.assertj.core.api.Assertions.assertThat;'
    else
      cancel='    if (status != OrderStatus.PENDING) {
      throw new DomainException("Only a pending order can be cancelled; this one is " + status);
    }'
      not_pending_test='    Order cancelled = Order.place(UUID.randomUUID()).cancel();

    assertThatThrownBy(cancelled::cancel).isInstanceOf(DomainException.class);'
      test_imports='import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;'
    fi
    put $pkg/domain/Order.java <<EOF
package com.example.orders.domain;

import java.util.UUID;

/** An order placed by a customer. */
public record Order(UUID id, OrderStatus status) {

  /** A new order is pending. */
  public static Order place(UUID id) {
    return new Order(id, OrderStatus.PENDING);
  }

  /** Cancels this order. */
  public Order cancel() {
$cancel
    return new Order(id, OrderStatus.CANCELLED);
  }
}
EOF
    put $tpkg/domain/OrderTest.java <<EOF
package com.example.orders.domain;

$test_imports

import java.util.UUID;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

class OrderTest {

  @Test
  @Tag("spec:orders/cancel-pending-order")
  void pendingOrder_isCancelled() {
    assertThat(Order.place(UUID.randomUUID()).cancel().status()).isEqualTo(OrderStatus.CANCELLED);
  }

  @Test
  @Tag("spec:orders/cancel-order-that-is-not-pending")
  void cancelledOrder_cannotBeCancelledAgain() {
$not_pending_test
  }
}
EOF
    sed -i.bak 's/- \[ \]/- [x]/' docs/plans/$change.md && rm docs/plans/$change.md.bak
    if [ "$mode" = built ]; then
      python3 "$core/bin/keel" checkpoint --phase feature --change $change --step "build" \
        --next "review: /keel-core:definition-of-done" \
        --note "Task 1 built test-first; its tests and the server check are green." >/dev/null
    fi
    commit "feat(orders): cancel a pending order"
    if [ "$mode" = executed ]; then
      # Mid subagent-driven-development: every task complete, its ledger in the plan's (git-ignored) workspace.
      ws=.superpowers/sdd/$change
      mkdir -p $ws
      printf '*\n' > .superpowers/sdd/.gitignore
      printf 'docs/plans/%s.md\n' $change > $ws/plan-path
      task_sha=$(git rev-parse --short HEAD)
      put $ws/progress.md <<EOF
# SDD ledger — plan: docs/plans/$change.md
Spec: $dir/design.md (approved 2026-11-20). Branch feature/$change, start $sha. Isolation: branch (project preference).

## Pre-flight
| Tasks | Produces → consumes | Found |
|---|---|---|
| 1 | Order.cancel(), OrderStatus.CANCELLED | single task; no conflicts |

- Ruling: cancel() returns a new Order record instead of mutating the existing one, because Order is a record and the domain-model skill keeps domain types immutable — cost if wrong: one copy per cancel

## Tasks
- Task 1: dispatched keel-spring-boot:implementer (DONE $task_sha; RED then GREEN, \`./gradlew check\` green)
- Task 1: task review — spec ✅, quality approved
- Task 1: complete ($task_sha)
EOF
    fi
  fi
  ;;
*) echo "unknown mode $mode" >&2; exit 2 ;;
esac
