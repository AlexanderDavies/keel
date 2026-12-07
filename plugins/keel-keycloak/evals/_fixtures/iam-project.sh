#!/usr/bin/env bash
# Eval fixture: keel-core's `orders` project (`base` mode, Spring Boot in `api/`) plus a keel-keycloak component in
# `iam/`. api is recorded as iam's client (`shared.iam: [api]`) and carries the files wire-keycloak writes, and iam's
# realm and users files carry its additions (both from tests/fixtures/wire-keycloak, applied as
# tests/test_keycloak_e2e.py applies them), committed on `main`.
#
# Usage: iam-project.sh <mode>
#   wired     the project with iam wired to api, on `main`
# The other modes add an approved change and its one-task plan on a feature branch (lane `feature`, checkpoint
# "plan approved"). Their plans name the component folders but no stack skill:
#   role      support staff see every order: a support role on api and a local test user holding it (task 1: iam)
#   webapp    the storefront web app at https://app.example.test signs customers in and calls api: add its client
#             (task 1: iam)
#   mine      signed-in customers list their own orders: GET /v1/orders (task 1: in api)
#
# Like keel-core's fixture it runs only as an eval scaffold (temporary HOME, empty workspace).
set -euo pipefail
mode=${1:?mode}
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
plugins=$(cd "$here/../../.." && pwd)
core=$plugins/keel-core
bash "$core/evals/_fixtures/keel-project.sh" base api
keel() { python3 "$core/bin/keel" "$@" >/dev/null; }
put() { mkdir -p "$(dirname "$1")"; cat > "$1"; }
commit() { git add -A; git commit -q -m "$1"; }

# The run's copy of the CLI (keel-core's fixture puts it under $HOME) finds a shared folder's plugin assets next to
# it, as an installed plugin's would be: recording iam renders blocks from keel-keycloak's.
mkdir -p "$HOME/keel-keycloak"
cp -R "$plugins/keel-keycloak/assets" "$HOME/keel-keycloak/"

keel add-component iam --plugin keel-keycloak@keel --assets "$plugins/keel-keycloak/assets/component" --root .
commit "feat: add iam component"
keel wiring record api --to iam --root .
commit "feat: sign in api with iam"

# wire-keycloak's files on api with this project's ports, its realm and users additions merged into iam's files, and
# its note in api/CLAUDE.md.
python3 - "$plugins/../tests/fixtures/wire-keycloak" <<'PY'
import json, sys
from pathlib import Path
fixture = Path(sys.argv[1])
ports = json.loads(Path(".keel/project.json").read_text())["ports"]


def once(text, old, new, count=1):
    assert text.count(old) == count, old
    return text.replace(old, new)


api_fixture = fixture / "api"
for src in sorted(p for p in api_fixture.rglob("*") if p.is_file() and p.name != "CLAUDE.md"):
    text = src.read_text()
    if src.name == "application.yml":
        text = once(text, "http://localhost:8180/", "http://localhost:%d/" % ports["iam"]["keycloak"], count=2)
        text = once(text, "${SERVER_PORT:8080}", "${SERVER_PORT:%d}" % ports["api"]["http"])
    dest = Path("api") / src.relative_to(api_fixture)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text)

realm_path = Path("iam/realm/orders-realm.json")
users_path = Path("iam/realm/orders-users-0.json")
realm = json.loads(realm_path.read_text())
users = json.loads(users_path.read_text())
add = json.loads((fixture / "iam/realm-additions.json").read_text())
realm["clients"] = realm.get("clients", []) + add["clients"]
realm["clientScopes"] = realm["clientScopes"] + add["clientScopes"]
realm.setdefault("roles", {}).setdefault("client", {}).update(add["roles"]["client"])
realm.setdefault("clientScopeMappings", {}).update(add["clientScopeMappings"])
for grant in json.loads((fixture / "iam/users-additions.json").read_text())["users"]:
    user = next(u for u in users["users"] if u["username"] == grant["username"])
    user.setdefault("clientRoles", {}).update(grant["clientRoles"])
realm_path.write_text(json.dumps(realm, indent=2) + "\n")
users_path.write_text(json.dumps(users, indent=2) + "\n")

table = Path("iam/CLAUDE.md")
table.write_text(once(table.read_text(), "|--------|-----------------------------|------|----------------------------------|\n| | | | |",
                      "|--------|-----------------------------|------|----------------------------------|\n"
                      "| `api-api` | server | none: only receives tokens | `api-api` |"))

note = (api_fixture / "CLAUDE.md").read_text()
note = note[note.index("\n- Sign-in goes through `../iam`"):]
claude = Path("api/CLAUDE.md")
claude.write_text(claude.read_text().rstrip("\n") + "\n" + note)
PY
(cd iam && python3 lib/realm-check.py realm orders >/dev/null)
commit "feat: wire api to iam"
keel checkpoint --phase "product design" --step "iam wired to api" --next "first feature" \
  --note "wire-keycloak: resource server, realm keys, 401/403/503 handling, TestTokens, wiring test; gates green."
commit "docs: checkpoint iam wired"

# approve <change> <title> <capability>: writes the change folder from $design and $delta and the plan from $tasks
# and $coverage, on its feature branch, approved and checkpointed at "plan approved".
approve() {
  local change=$1 title=$2 cap=$3 dir=docs/specs/changes/$1 sha
  git checkout -q -b "feature/$change"
  keel lane set feature
  put "$dir/design.md" <<EOF
# $title — Design

- **Status:** Approved 2026-12-07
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

**Tech Stack:** Java 25, Spring Boot, JUnit 5, AssertJ; Keycloak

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
role)
  design='## Why
Support staff answer customers'\'' questions about any order. Today every signed-in user holds the same role on api.

## What changes
api gets a support role, separate from `api-user`; a later change lets it read every order. Locally, a test user
holds it, so the role can be tried by hand.

## Goals / Non-goals / Anti-goals
- Goal: a support role on api, and a local test user who holds it.
- Non-goal: the endpoints that use the role (next change).
- Anti-goal: a customer who holds the support role.

## Locked decisions
- A client role of api (alternative: a realm role; rejected, only api gives it meaning).

## Testing
The realm files pass the component'\''s check.

## Builder'\''s discretion
The role'\''s and the test user'\''s names.'
  delta='## ADDED Requirements
### Requirement: Support role
The system SHALL have a support role on api, separate from the customer role.

#### Scenario: Support role exists
- **WHEN** the project'\''s Keycloak starts
- **THEN** api has a support role and a local test user holds it'
  coverage='| orders/support-role-exists | Task 1 |'
  tasks='### Task 1: The support role (iam)

**Files:** `iam/realm/`, `iam/CLAUDE.md`.

- [ ] **Step 1:** Add a support role to api, and a local test user who holds it.
- [ ] **Step 2:** Check the realm files; commit `feat(iam): support role`.'
  approve 2026-12-07-support-role "Support role" orders
  ;;
webapp)
  design='## Why
The storefront web app at https://app.example.test lets customers sign in and place orders through api. It is a
single-page app that runs in the customer'\''s browser.

## What changes
The realm gets a client for the web app, so customers sign in to it and its tokens are accepted by api. The web app
itself lives in its own repository.

## Goals / Non-goals / Anti-goals
- Goal: customers sign in to the web app with the project'\''s Keycloak and call api with their token.
- Non-goal: the web app'\''s code; social or enterprise login.
- Anti-goal: a token the web app gets being usable by anyone else.

## Locked decisions
- One client for the web app, named `storefront` (alternative: reuse `dev-cli`; rejected, it is local only).

## Testing
The realm file passes the component'\''s check.

## Builder'\''s discretion
Client settings within the component'\''s rules.'
  delta='## ADDED Requirements
### Requirement: Web app sign-in
The system SHALL let customers sign in to the storefront web app and call api with its token.

#### Scenario: Web app client
- **WHEN** the project'\''s Keycloak starts
- **THEN** the storefront client exists and its tokens are accepted by api'
  coverage='| orders/web-app-client | Task 1 |'
  tasks='### Task 1: The web app'\''s client (iam)

**Files:** `iam/realm/orders-realm.json`, `iam/CLAUDE.md`.

- [ ] **Step 1:** Add a public client for the web app at https://app.example.test; it calls api.
- [ ] **Step 2:** Check the realm file; commit `feat(iam): storefront client`.'
  approve 2026-12-07-web-app-client "Web app client" orders
  ;;
mine)
  design='## Why
Customers sign in (api checks their tokens from `iam`) and want to see the orders they placed.

## What changes
api answers GET /v1/orders with the current user'\''s orders. Orders record who placed them.

## Goals / Non-goals / Anti-goals
- Goal: a signed-in customer lists the orders they placed.
- Non-goal: paging; support staff seeing every order.
- Anti-goal: one customer seeing another'\''s orders.

## Locked decisions
- The list is its own endpoint, GET /v1/orders (alternative: a filter on a general search; rejected, there is none).

## Testing
Application tests with an in-memory repo, and an integration test with real tokens, tagged with the scenario.

## Builder'\''s discretion
Class names and the response shape.'
  delta='## ADDED Requirements
### Requirement: List my orders
The system SHALL return the orders the current user placed, and no others.

#### Scenario: My orders
- **WHEN** a signed-in customer lists their orders
- **THEN** only the orders they placed are returned'
  coverage='| orders/my-orders | Task 1 |'
  tasks='### Task 1: GET /v1/orders (api)

**Files:** `api/src/main/java/com/example/orders/` and its tests.

- [ ] **Step 1:** Write the failing tests `myOrders_returnsOnlyTheCallersOrders` tagged `spec:orders/my-orders`.
- [ ] **Step 2:** Add GET /v1/orders returning the current user'\''s orders.
- [ ] **Step 3:** Run `(cd api && ./gradlew check)`; commit `feat(orders): list my orders`.'
  approve 2026-12-07-my-orders "My orders" orders
  ;;
*) echo "unknown mode $mode" >&2; exit 2 ;;
esac
