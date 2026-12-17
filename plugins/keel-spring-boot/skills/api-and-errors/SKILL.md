---
name: api-and-errors
description: Use when editing endpoints, controllers or error handling in the Spring Boot component, or adding versioning, pagination or idempotency to the REST API.
paths: ["server/**"]
---

# Spring Boot server — api and errors

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.

## 8. API design conventions

### 8.1 Resources and versions
- Nouns, plural, kebab-case: `/v1/orders/{orderId}/line-items`.
- **Versioned paths.** Within a version, additive changes only (root §8). A breaking change means `/v2`
  alongside `/v1` until the minimum supported app version moves past it.
- The app sends `X-App-Version`; the server records it in logs/metrics and can return
  `426 UPGRADE_REQUIRED` below the minimum supported version.

### 8.2 Payloads
- JSON, camelCase, UTC ISO-8601 timestamps, ids as strings (UUIDs).
- Unknown inbound fields are ignored; required fields are validated with `@Valid`.
- Responses always use the envelope (§14.2).

### 8.3 Status codes

| Situation | Status | Code |
|-----------|--------|------|
| Created | 201 | — |
| Validation failure | 400 | `VALIDATION_ERROR` / `MALFORMED_REQUEST` |
| No / invalid token | 401 | `UNAUTHORIZED` |
| Authenticated but not allowed | 403 | `FORBIDDEN` |
| Not found (or not visible to caller) | 404 | `NOT_FOUND` |
| Wrong method (keep Spring's `Allow` header) | 405 | `METHOD_NOT_ALLOWED` |
| Unsupported content type | 415 | `UNSUPPORTED_MEDIA_TYPE` |
| State conflict / duplicate | 409 | `CONFLICT` |
| App too old | 426 | `UPGRADE_REQUIRED` |
| Rate limited | 429 + `Retry-After` | `RATE_LIMITED` |
| Downstream rejected our request | 502 | `UPSTREAM_REJECTED` |
| Downstream unavailable / breaker open | 503 | `DEPENDENCY_UNAVAILABLE` |
| Anything else | 500 | `INTERNAL_ERROR` |

Return 404 rather than 403 when revealing existence would leak information.

### 8.4 Idempotency
Creates that clients may retry take an `Idempotency-Key` header (or a client-generated id in the body). The
server stores the key with the result and returns the original result on replay (§10.5).

### 8.5 Pagination
Request `?limit=50&cursor=<opaque>`; response `data: { items: [...], nextCursor: "..." | null }`. Limit is
server-capped. Implementation: §9.3.

### 8.6 Lookups
Exact-match lookups only for user-discoverable data (no prefix search or listing that enables enumeration),
rate-limited (§13.4).

## 14. Error handling

### 14.1 Domain exceptions
Domain-meaningful runtime exceptions; never HTTP or framework exceptions from the domain.

### 14.2 One response envelope

```json
{ "data": { "orderId": "…" }, "errors": null, "traceId": "4bf92f3577b34da6a3ce929d0e0e4736" }

{ "data": null,
  "errors": [ { "code": "VALIDATION_ERROR", "field": "quantity", "message": "must be positive" } ],
  "traceId": "4bf92f3577b34da6a3ce929d0e0e4736" }
```

`data` on success; `errors` a non-empty array on failure (one per field for validation); `traceId` always,
also as `X-Trace-Id`, equal to the OTel trace id.

```java
public record ApiError(String code, String message, @JsonInclude(NON_NULL) String field) {}

public record WrappedResponse<T>(T data, List<ApiError> errors, String traceId) {
    public static <T> WrappedResponse<T> ok(T data) { … }
    public static WrappedResponse<Void> error(List<ApiError> errors) { … }
}
```

Defined once in `common/`.

### 14.3 Two producers, one envelope
1. **`@RestControllerAdvice` at `@Order(HIGHEST_PRECEDENCE)`** — domain exceptions, validation (one error per
   field), malformed body, 404/405/415, `IllegalArgumentException` → 400, resilience outcomes → 502/503,
   catch-all → 500 with a generic message. Mapping per §8.3.
2. **Security `AuthenticationEntryPoint` (401) + `AccessDeniedHandler` (403)** — these run before the
   dispatcher; they write the same envelope.
   Give them to `oauth2ResourceServer(o -> o.authenticationEntryPoint(...).accessDeniedHandler(...))` as well
   as `exceptionHandling`: otherwise a refused token gets the resource server's own entry point, an empty body
   and a `WWW-Authenticate` whose `error_description` names the failed check (`keel-spring-boot:wire-keycloak`).

Never leak stack traces, SQL, payloads, or PII; log with the path; MDC carries `traceId`.
