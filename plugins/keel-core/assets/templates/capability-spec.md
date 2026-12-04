# orders Specification

- **Last changed by:** changes/archive/YYYY-MM-DD-<change>
- **Contracts:** docs/contracts/<file>.md

<!-- TEMPLATE: This file is CURRENT behaviour. It is created and updated only by
`keel-specs archive <change>` — never edited by hand mid-change. Budgets: Purpose ≤ 1 paragraph;
each requirement 1–3 sentences; each scenario ≤ 4 bullets. The Order example is illustrative. -->

## Purpose
Customers can place orders; the system stores each valid order exactly once.

## Requirements
### Requirement: Place order
The system SHALL create an order from a valid request and SHALL treat a repeated `Idempotency-Key` as the
same order.

#### Scenario: Valid order is stored
- **WHEN** a valid order is submitted
- **THEN** the order is stored with status pending

#### Scenario: Invalid order is rejected
- **WHEN** an order with zero quantity is submitted
- **THEN** the request is rejected with `VALIDATION_ERROR`
