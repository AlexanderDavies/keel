---
name: security-and-config
description: Use when editing authentication, token validation, secrets, configuration properties, feature flags or profiles in the Spring Boot component.
paths: ["server/**"]
---

# Spring Boot server — security and config

> § numbers refer to sections of the Keel server guide; the plugin README maps each section to its skill.

## 16. Security

### 16.1 OIDC resource server
> General rules (clients, audiences, outages, logging): `keel-keycloak:tokens-and-clients`; the realm file:
> `keel-keycloak:realm`. `keel-spring-boot:wire-keycloak` sets all of this up and proves it.

- `spring-boot-starter-oauth2-resource-server`. Validate signature (JWKS), `iss`, `aud`, `exp` locally on every
  request — no per-request introspection. Clock skew 60 s at most (Spring's default).
- **Audience `<server>-api`**: the server is the client `<server>-api` (no flows; it only receives tokens) and
  requires `aud` to contain it; callers get it through the client scope `<server>-api`.
- Set **both** `spring.security.oauth2.resourceserver.jwt.issuer-uri` (`${KEYCLOAK_ISSUER_URI:…}`) and `jwk-set-uri`
  (`${KEYCLOAK_JWK_SET_URI:…/protocol/openid-connect/certs}`): no discovery call at start, `iss` checked against the
  first, keys fetched from the second. That holds only for Boot's own decoder: with your own key source
  (`NimbusJwtDecoder.withJwkSource(...)`, §10.4) Boot's `issuer-uri` and `audiences` no longer apply and the default
  validator checks only timestamps, so set `JwtValidators.createDefaultWithIssuer(issuer)` plus a `JwtClaimValidator`
  for `aud` ∋ `<server>-api` on the decoder, and map an `AuthenticationServiceException` caused by the key source's
  rate limit to 401 only while the server holds usable keys (last successful fetch within the outage tolerance);
  otherwise, and for any other key-fetch failure, 503.
- Roles: `resource_access.<server>-api.roles` → authorities. Every endpoint needs a token except `/v1/ping` and the
  actuator health endpoints; 401 for a bad or missing token or one without the audience, 403 for a token for this
  server without the role an endpoint requires. Every user holds `<server>-user` through the realm's default roles.
- **Revocation gap:** short access-token TTLs (~5 min) + refresh tokens; denylist only if truly required.
- Decoder resilience per §10.4.

### 16.2 Trust the token, not the payload
The acting user is `jwt.getSubject()`. Inbound shapes have no `from`/`owner`/`userId` fields; queries are
scoped by `sub`; `sub` is the key in every table and Kafka key. Never key on `email` or `preferred_username`; never
log the token or the `Authorization` header.

### 16.3 IdP admin API and service calls
A confidential service-account client with the narrowest role (e.g. `view-users`), secret from config; exact
matches only; rate-limited. A call to another server on the service's own behalf uses its own confidential client and
client credentials (token cached until shortly before `exp`), never the user's token.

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
