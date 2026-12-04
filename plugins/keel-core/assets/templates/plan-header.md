# <Change title> Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** <One sentence describing what this builds>

**Architecture:** <2–3 sentences about the approach>

**Tech Stack:** <Key technologies / libraries>

**Spec:** `docs/specs/changes/<change>/design.md` (+ its deltas in `specs/`)

**Change:** `docs/specs/changes/<change>/`

## Pinned inputs

<!-- TEMPLATE: Fill after the spec is approved and committed: `git rev-parse HEAD`. Every task starts with
`keel-specs pins docs/plans/<this file>`. If a pin fails, stop: amend the spec (Amendments row,
Version bump), then refresh these rows. -->

| Input | Version | Commit |
|-------|---------|--------|
| `docs/specs/changes/<change>/design.md` | 1.0 | `<sha>` |
| `docs/specs/changes/<change>/specs/<capability>/spec.md` | 1.0 | `<sha>` |
| `docs/specs/capabilities/<capability>/spec.md` | — | `<sha>` (or `new` for a capability this change creates) |
| `docs/contracts/<contract>.md` | 1.0 | `<sha>` |

## Scenario coverage

<!-- TEMPLATE: Every ADDED/MODIFIED scenario in the change's deltas, exactly once. -->

| Capability / Scenario | Task | Test | Tag |
|-----------------------|------|------|-----|
| `<capability>` / <Scenario name> | Task N | `<test name>` | `spec:<capability>/<scenario-slug>` |

## Global Constraints

<!-- The spec's project-wide requirements, one line each, values copied verbatim. -->

## Review Focus

<!-- The five input classes / failure modes the spec implies but no task's tests exercise, most likely first;
each line names the test added to the owning task. -->

## Living-plan log

<!-- Appended during execution. -->

| Date | Type | Note |
|------|------|------|
| | deviation / API fact / deferred | |

---

<!-- Tasks follow, in Superpowers writing-plans format: Files, Interfaces, then RED → GREEN steps with exact
commands and Expected output, and commit points. Tests that prove a scenario carry its spec: tag. -->
