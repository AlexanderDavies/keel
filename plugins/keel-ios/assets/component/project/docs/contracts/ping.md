# Ping

- **Version:** 1.0 <!-- bump on every change; additive = minor, breaking = major (new API version) -->
- **Specified by:** — (the walking skeleton: every Keel server has `GET /v1/ping`)
- **Feature:** home
- **Status:** active
- **Supersedes:** —

## Purpose

The app's Home screen calls it to show whether the server is reachable, and the walking skeleton uses it to prove the
envelope, the `traceId` and the app's decode path end to end. It changes nothing and returns the same answer to every
caller.

## Transport

`GET /v1/ping` · auth: none (public on every Keel server) · idempotency: safe (no side effects; the app retries it)

## Request

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| — | | | No body, no query parameters |

Every app request carries `X-App-Version`; ping needs no other header.

## Response (`data` inside the standard envelope)

| Field | Type | Always present | Notes |
|-------|------|----------------|-------|
| `status` | string | yes | `"ok"`. Clients show any other value as-is and must not fail on it |

## Errors

| Status | Code | When |
|--------|------|------|
| 405 | `METHOD_NOT_ALLOWED` | Any method but `GET` |
| 5xx | — | The server is failing or unreachable behind a proxy; the app retries, then shows its error state |

## Cleartext justification

Not applicable: no user data in the request or the response.

## Fixtures

- `fixtures/home-ping-response-ok.json`

## Changelog

| Date | Version | Change | Compatible? |
|------|---------|--------|-------------|
| | 1.0 | Initial version | — |
