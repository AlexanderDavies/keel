# <Contract name>

- **Version:** 1.0 <!-- bump on every change; additive = minor, breaking = major (new API version) -->
- **Specified by:** docs/specs/capabilities/<capability>/spec.md (change: docs/specs/changes/<change>/)
- **Feature:** <feature>
- **Status:** draft | active | deprecated (removed in <version>) | superseded by <file>
- **Supersedes:** <file or —>

## Purpose

<One paragraph: who calls it, why, and what it guarantees.>

## Transport

`<METHOD> /v1/<path>` · auth: bearer (Keycloak, audience `<server>-api`; an iOS app calls it as a public client with PKCE) · idempotency: `Idempotency-Key` header
<or: WebSocket frame type `<type>` · or: Kafka topic `<app>.<domain>.<event>`, key `<field>`>

## Request

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| | | | |

Identity is **not** a request field — the server takes it from the token `sub`.

## Response (`data` inside the standard envelope)

| Field | Type | Always present | Notes |
|-------|------|----------------|-------|
| | | | |

## Errors

| Status | Code | When |
|--------|------|------|
| 400 | `VALIDATION_ERROR` | |
| 401 | `UNAUTHORIZED` | Missing/invalid token |
| | | |

## Cleartext justification

<Each field visible to the server or in transit, and why it must be cleartext. Delete if not applicable.>

## Fixtures

- `fixtures/<feature>-<shape>-success.json`
- `fixtures/<feature>-<shape>-<error-case>.json`

## Changelog

| Date | Version | Change | Compatible? |
|------|---------|--------|-------------|
| | 1.0 | Initial version | — |
