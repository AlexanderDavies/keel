<!-- TEMPLATE: Copy to docs/specs/changes/YYYY-MM-DD-<change>/specs/<capability>/spec.md — one file per
capability the change touches. Keep only the sections you need. Rules:
- ADDED: full requirement + scenarios. MODIFIED: the COMPLETE replacement requirement (same name).
- Every requirement states behaviour with SHALL and has ≥ 1 scenario (include a failure scenario where
  failure is possible). Scenarios ≤ 4 bullets; WHEN and THEN required, GIVEN / AND optional.
- Tests proving a scenario carry the tag spec:<capability>/<scenario-slug> (slug = kebab-case name).
The Order example below is illustrative — replace it. -->

## ADDED Requirements
### Requirement: Cancel order
The system SHALL let a customer cancel an order while it is pending.

#### Scenario: Pending order is cancelled
- **WHEN** the customer cancels a pending order
- **THEN** the order status becomes cancelled

#### Scenario: Shipped order cannot be cancelled
- **WHEN** the customer cancels a shipped order
- **THEN** the request is rejected with `CONFLICT`
- **AND** the order is unchanged

## MODIFIED Requirements
### Requirement: Place order
The system SHALL create an order from a valid request and SHALL treat a repeated `Idempotency-Key` as the
same order.

#### Scenario: Valid order is stored
- **WHEN** a valid order is submitted
- **THEN** the order is stored with status pending

#### Scenario: Invalid order is rejected
- **WHEN** an order with zero quantity is submitted
- **THEN** the request is rejected with `VALIDATION_ERROR`

#### Scenario: Replayed request returns the same order
- **WHEN** the same request is sent twice with one `Idempotency-Key`
- **THEN** exactly one order exists and both responses carry its id

<!-- Other forms (shown in a code block so they are not parsed as part of this template):

```markdown
## REMOVED Requirements
### Requirement: Export orders as CSV
**Reason:** replaced by the reporting service
**Migration:** clients call GET /v1/reports/orders instead

## RENAMED Requirements
- FROM: `### Requirement: Track order`
- TO: `### Requirement: Show order status`
```

A NEW capability's delta has a Purpose and only ADDED requirements:

```markdown
## Purpose
<One paragraph: what this capability guarantees and its boundaries.>

## ADDED Requirements
### Requirement: …
```
-->
