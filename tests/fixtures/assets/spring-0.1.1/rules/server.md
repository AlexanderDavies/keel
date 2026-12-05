---
paths: ["server/**"]
---

<!-- keel:begin server-rules -->
# Server rules digest

- The domain package is pure Java (no Spring, Jakarta, Jackson, JDBC); ArchUnit enforces it.
- Collaborators are constructor-injected configured beans; never build clients inline.
- Aggregate writes go through a commit helper: persist in a transaction, publish after commit.
- Every outbound call has timeouts; HTTP dependencies use declarative @Retry + @CircuitBreaker (transient failures only).
- Every REST response is a WrappedResponse {data, errors[], traceId}.
- When the product has login, the acting user is the validated JWT sub, never a payload field.
- No secrets, tokens, PII or user content in logs, metrics, traces or errors.
- TDD with @SpringBootTest on Testcontainers + WireMock containers; tag scenario tests spec:<capability>/<scenario-slug>.
- Run ./gradlew check before reporting done.

Full rules: the keel-spring-boot skills (listed in server/CLAUDE.md).
<!-- keel:end server-rules -->
