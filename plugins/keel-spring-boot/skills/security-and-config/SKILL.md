---
name: security-and-config
description: Use when editing authentication, token validation, secrets, configuration properties, feature flags or profiles in the Spring Boot component.
paths: ["server/**"]
---

# Spring Boot server — security and config

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.

## 16. Security

### 16.1 OIDC resource server
- Validate signature (JWKS), `iss`, `aud`, `exp` locally on every request — no per-request introspection.
- **Revocation gap:** short access-token TTLs (~5 min) + refresh tokens; denylist only if truly required.
- The API is a bearer-only client; the mobile client's audience mapper adds it to `aud`.
- Decoder resilience per §10.4.

### 16.2 Trust the token, not the payload
The acting user is `jwt.getSubject()`. Inbound shapes have no `from`/`owner`/`userId` fields; queries are
scoped by `sub`; `sub` is the key in every table and Kafka key.

### 16.3 IdP admin API
A confidential service-account client with the narrowest role (e.g. `view-users`), secret from config; exact
matches only; rate-limited.

### 16.4 Input & output hygiene
`@Valid` shape checks; business rules in the domain; structural checks on opaque values (exact byte lengths,
pinned in the spec); sanitise anything copied into logs or MDC; errors never echo input.

### 16.5 Secrets & supply chain
Secrets from the platform secret manager; `.env.example` holds safe local defaults only. The project's CI
should check dependencies for known vulnerabilities (e.g. OWASP Dependency-Check / Dependabot) and look for committed
secrets (Keel's CI template does not add these checks); base images are pinned
and rebuilt regularly.

## 17. Configuration & feature flags

### 17.1 Typed properties

```java
@ConfigurationProperties("app.payments")
@Validated
public record PaymentsClientProperties(
    @NotNull URI baseUrl,
    @NotNull Duration connectTimeout,
    @NotNull Duration readTimeout) {}
```

No scattered `@Value`. Startup fails on invalid config.

### 17.2 Feature flags
Config booleans for rolling out processors/handlers/endpoints, added only when a rollout needs them and removed
once it's done. Never in the domain.

### 17.3 Profiles
`default` (production-like), `local` (against `dev.sh`), `integration-test`, `component-test`. None point at
shared cloud resources. All enable virtual threads.
