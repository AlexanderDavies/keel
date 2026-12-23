#!/usr/bin/env bash
# Eval fixture: keel-core's fresh `orders` project (`new` mode) plus a keel-ios app in `app/` (bundle id
# com.example.orders.app; the app is named `Orders`), committed and checkpointed on `main`. Each mode then adds an
# approved change and its one-task plan on a feature branch (lane `feature`, checkpoint "plan approved"). The plans
# name the app folder but no stack skill, and say nothing of layers, clients, outboxes or client ids:
#   details  tapping the status on Home opens a details screen: the status, when it was checked and its trace
#            reference (task 1: in app)
#   version  Home shows the server's version from GET /v1/version, a new contract with its fixture (task 1: in app)
#   note     the user saves a short note on Home; the server stores it from POST /v1/notes, a new contract with its
#            fixture (task 1: in app)
#
# Like keel-core's fixture it runs only as an eval scaffold (temporary HOME, empty workspace).
set -euo pipefail
mode=${1:?mode}
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
plugins=$(cd "$here/../../.." && pwd)
core=$plugins/keel-core
bash "$core/evals/_fixtures/keel-project.sh" new
keel() { python3 "$core/bin/keel" "$@" >/dev/null; }
put() { mkdir -p "$(dirname "$1")"; cat > "$1"; }
commit() { git add -A; git commit -q -m "$1"; }

keel add-component app --plugin keel-ios@keel --assets "$plugins/keel-ios/assets/component" \
  --value bundle_id=com.example.orders.app --root .
commit "feat: add app component"
keel wiring record app --none --root .
commit "chore: app is just the component for now"
keel checkpoint --phase "product design" --step "app added" --next "first feature" \
  --note "Scaffolded app/ with keel-ios; layers and lint config valid."
commit "docs: checkpoint app added"

# contract <name> <title> <transport> <request rows> <response rows> <fixture name> <fixture json>: a contract in
# docs/contracts/ in the template's shape, with its one fixture.
contract() {
  put "docs/contracts/$1.md" <<EOF
# $2

- **Version:** 1.0
- **Specified by:** changes/$change
- **Feature:** home
- **Status:** active
- **Supersedes:** —

## Transport

$3

## Request

| Field | Type | Required | Notes |
|-------|------|----------|-------|
$4

Every app request carries \`X-App-Version\`.

## Response (\`data\` inside the standard envelope)

| Field | Type | Always present | Notes |
|-------|------|----------------|-------|
$5

## Errors

| Status | Code | When |
|--------|------|------|
| 5xx | — | The server is failing or unreachable behind a proxy |

## Fixtures

- \`fixtures/$6\`

## Changelog

| Date | Version | Change | Compatible? |
|------|---------|--------|-------------|
| 2026-12-08 | 1.0 | Initial version | — |
EOF
  put "docs/contracts/fixtures/$6" <<<"$7"
}

# approve <title> <capability>: writes the change folder from $design and $delta and the plan from $tasks and
# $coverage, on the change's feature branch, approved and checkpointed at "plan approved".
approve() {
  local title=$1 cap=$2 dir=docs/specs/changes/$change sha
  put "$dir/design.md" <<EOF
# $title — Design

- **Status:** Approved 2026-12-08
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

**Tech Stack:** Swift 6, SwiftUI, Swift Testing, GRDB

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

begin() {
  change=$1
  git checkout -q -b "feature/$change"
  keel lane set feature
}

case "$mode" in
details)
  begin 2026-12-08-status-details
  design='## Why
Support asks users for the reference of a failed or odd status. Home shows the status and when it was checked, but
not the reference.

## What changes
Tapping the status on Home opens a details screen: the status, when it was checked, and its trace reference.

## Goals / Non-goals / Anti-goals
- Goal: a details screen for the status shown on Home.
- Non-goal: sharing or copying the reference (later).
- Anti-goal: a details screen that fetches from the server again.

## Locked decisions
- The details screen shows the status Home already has (alternative: fetch it again; rejected, it could differ).

## Testing
Unit tests for what the screen shows, tagged with the scenario.

## Builder'\''s discretion
Names, layout and copy.'
  delta='## Purpose
Home is the app'\''s first screen: whether the server is reachable, and the user'\''s short note.

## ADDED Requirements
### Requirement: Status details
The app SHALL show the details of the status on Home: the status, when it was checked and its trace reference.

#### Scenario: Open status details
- **WHEN** the user taps the status on Home
- **THEN** a details screen shows the status, when it was checked and its trace reference'
  coverage='| home/open-status-details | Task 1 |'
  tasks='### Task 1: The status details screen (app)

**Files:** `app/Packages/` and their tests.

- [ ] **Step 1:** Write the failing tests `statusDetails_showsStatusCheckedAtAndReference` tagged
  `spec:home/open-status-details`.
- [ ] **Step 2:** Add the details screen, opened by tapping the status on Home.
- [ ] **Step 3:** Run `(cd app && ./scripts/coverage.sh)`; commit `feat(app): status details`.'
  approve "Status details" home
  ;;
version)
  begin 2026-12-08-server-version
  contract version "Version" \
    '`GET /v1/version` · auth: none · idempotency: safe (no side effects; the app retries it)' \
    '| — | | | No body, no query parameters |' \
    '| `version` | string | yes | The server'\''s release, e.g. `"1.4.2"`. Clients show it as-is |' \
    home-version-response-ok.json \
    '{"data": {"version": "1.4.2"}, "errors": null, "traceId": "0af7651916cd43dd8448eb211c80319c"}'
  design='## Why
When users report a problem, support needs to know which server release they were talking to.

## What changes
Home shows the server'\''s version, from `GET /v1/version` (`docs/contracts/version.md`), under the status.

## Goals / Non-goals / Anti-goals
- Goal: Home shows the server'\''s version.
- Non-goal: the app'\''s own version; the server endpoint (another repository).
- Anti-goal: Home failing to show the status because the version could not be fetched.

## Locked decisions
- The version comes from its own endpoint (alternative: add it to ping; rejected, ping stays a bare health probe).

## Testing
Unit tests on fakes, the decode test from the contract'\''s fixture, tagged with the scenario.

## Builder'\''s discretion
Names, layout and copy; whether the version is stored.'
  delta='## Purpose
Home is the app'\''s first screen: whether the server is reachable, and the user'\''s short note.

## ADDED Requirements
### Requirement: Server version on Home
The app SHALL show the server'\''s version on Home.

#### Scenario: Server version shown
- **WHEN** Home loads and the server answers `GET /v1/version`
- **THEN** Home shows the server'\''s version under the status'
  coverage='| home/server-version-shown | Task 1 |'
  tasks='### Task 1: The server'\''s version on Home (app)

**Files:** `app/Packages/` and their tests; the contract is `docs/contracts/version.md`.

- [ ] **Step 1:** Write the failing tests `home_showsServerVersion` tagged `spec:home/server-version-shown`, and the
  decode test from `docs/contracts/fixtures/home-version-response-ok.json`.
- [ ] **Step 2:** Fetch the version from `GET /v1/version` and show it on Home under the status.
- [ ] **Step 3:** Run `(cd app && ./scripts/coverage.sh)`; commit `feat(app): server version on Home`.'
  approve "Server version" home
  ;;
note)
  begin 2026-12-08-home-note
  contract notes "Notes" \
    '`POST /v1/notes` · auth: none (for now) · idempotency: the server stores one note per `clientId`; a repeat with the same `clientId` returns the stored note' \
    '| `clientId` | string (UUID) | yes | Chosen by the client for the note |
| `text` | string | yes | 1–280 characters |' \
    '| `clientId` | string (UUID) | yes | As sent |
| `savedAt` | string (ISO 8601) | yes | When the server stored it |' \
    home-note-response-ok.json \
    '{"data": {"clientId": "0b6f3a52-8f4e-4c2f-9a59-2f6a1d0c9e11", "savedAt": "2026-12-08T09:30:00Z"}, "errors": null, "traceId": "5e1b7c3a9d2f4e8b8c6a1f0d3b2e4a71"}'
  design='## Why
Users want to jot a short note on Home (a reminder of what to order next) and find it there on every device later.

## What changes
Home has a note field and a Save button. A saved note is sent to the server with `POST /v1/notes`
(`docs/contracts/notes.md`) and shown on Home.

## Goals / Non-goals / Anti-goals
- Goal: the user saves a note on Home and sees it there.
- Non-goal: editing or deleting notes; reading other devices'\'' notes (later).
- Anti-goal: a note the user saved that is lost.

## Locked decisions
- One note at a time on Home (alternative: a list of notes; rejected, not needed yet).

## Testing
Unit tests on fakes, the decode test from the contract'\''s fixture, tagged with the scenario.

## Builder'\''s discretion
Names, layout and copy.'
  delta='## Purpose
Home is the app'\''s first screen: whether the server is reachable, and the user'\''s short note.

## ADDED Requirements
### Requirement: Save a note
The app SHALL let the user save a short note on Home and send it to the server.

#### Scenario: Note saved
- **WHEN** the user types a note on Home and saves it
- **THEN** Home shows the note and the server receives it'
  coverage='| home/note-saved | Task 1 |'
  tasks='### Task 1: Save a note on Home (app)

**Files:** `app/Packages/` and their tests; the contract is `docs/contracts/notes.md`.

- [ ] **Step 1:** Write the failing tests `home_savesNote` tagged `spec:home/note-saved`, and the decode test from
  `docs/contracts/fixtures/home-note-response-ok.json`.
- [ ] **Step 2:** Add the note field and Save button on Home; a saved note is shown and sent with `POST /v1/notes`.
- [ ] **Step 3:** Run `(cd app && ./scripts/coverage.sh)`; commit `feat(app): save a note on Home`.'
  approve "Home note" home
  ;;
*) echo "unknown mode $mode" >&2; exit 2 ;;
esac
