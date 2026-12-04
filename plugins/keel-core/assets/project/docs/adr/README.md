# Architecture Decision Records

Specs are the decision log for anything a feature owns. Use an ADR only for decisions that **span features or
components** or outlive any one spec (e.g. "local JWKS validation instead of introspection", "Avro + Schema
Registry for Kafka", "modular SwiftPM packages for layering").

File: `NNNN-<kebab-title>.md`, numbered in order, never renumbered. A reversed decision gets a new ADR that
supersedes the old one; the old one is marked, not deleted.

## Template

```markdown
# NNNN — <Title>

- **Status:** proposed | accepted | superseded by NNNN
- **Date:** YYYY-MM-DD
- **Related spec(s):** docs/specs/changes/…

## Context
<The forces at play and the constraint that forces a choice.>

## Options considered
1. <Option> — <pros / cons>
2. <Option> — <pros / cons>

## Decision
<What we chose, stated as a rule.>

## Consequences
<What gets easier, what gets harder, what we must now do, and when to revisit.>
```

## Index

| ADR | Title | Status |
|-----|-------|--------|
| | | |
