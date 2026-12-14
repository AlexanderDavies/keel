package com.example.orders;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.fail;

import com.example.orders.common.web.WrappedResponse;
import dasniko.testcontainers.keycloak.KeycloakContainer;
import jakarta.ws.rs.core.Response;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.function.BooleanSupplier;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.junit.jupiter.api.MethodOrderer;
import org.junit.jupiter.api.Order;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.TestMethodOrder;
import org.keycloak.admin.client.resource.RealmResource;
import org.keycloak.common.util.MultivaluedHashMap;
import org.keycloak.representations.idm.ComponentRepresentation;
import org.keycloak.representations.idm.RoleRepresentation;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.context.annotation.Import;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.client.RestTestClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Proves the wiring to {@code ../iam} against a real Keycloak importing the project's realm: real
 * tokens are accepted (a user's default roles carry the server's role), every bad one is a 401, a
 * token whose audience comes from another role of the server a 403, and a Keycloak outage is
 * survived with cached keys (and is a 503, never a 401, when no key was ever fetched). The methods
 * run in order: the last ones stop Keycloak.
 */
@SpringBootTest(
    webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
    properties = {
      "OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:1",
      "OTLP_HTTP_URL=http://localhost:1",
      "app.security.clock-skew=1s"
    })
@Import(KeycloakWiringIntegrationTest.Probe.class)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class KeycloakWiringIntegrationTest {

  private static final KeycloakContainer KEYCLOAK = TestTokens.keycloak();
  private static final Duration WAIT = Duration.ofSeconds(30);
  private static final String PROBE = "/v1/wiring-probe";
  private static final Pattern KID = Pattern.compile("\"kid\"\\s*:\\s*\"([^\"]+)\"");
  private static final HttpClient HTTP = HttpClient.newBuilder().connectTimeout(WAIT).build();

  /** A valid token, taken while Keycloak runs, for the outage tests. */
  private static final String VALID;

  /** Where Keycloak was, for the fresh context started once it has stopped. */
  private static final String ISSUER;

  static {
    KEYCLOAK.start();
    // fullScopeAllowed: false on all three: only the server's scope brings its audience and role.
    TestTokens.client(KEYCLOAK, "wiring-probe", true, Map.of());
    TestTokens.client(KEYCLOAK, "wiring-other", false, Map.of());
    TestTokens.client(KEYCLOAK, "wiring-short", true, Map.of("access.token.lifespan", "2"));
    // No role granted: api-user comes through default-roles-orders, as for a user who signs up.
    TestTokens.user(KEYCLOAK, "wiring-user");
    // Keycloak adds a server's audience only for a user holding one of its roles, so the user
    // without api-user (its default roles removed) holds a test-only role of api-api, in its scope.
    otherRole("api-other");
    withoutDefaultRoles(TestTokens.user(KEYCLOAK, "wiring-no-role", "api-other"));
    ISSUER = TestTokens.issuer(KEYCLOAK);
    VALID = token("wiring-probe", "wiring-user");
  }

  @DynamicPropertySource
  static void keycloak(DynamicPropertyRegistry registry) {
    TestTokens.register(registry, KEYCLOAK);
  }

  @LocalServerPort int port;

  /** A protected test endpoint that also requires the server's role. */
  @RestController
  static class Probe {
    @GetMapping(PROBE)
    @PreAuthorize("hasRole('api-user')")
    public WrappedResponse<String> whoAmI(@AuthenticationPrincipal Jwt jwt) {
      return WrappedResponse.ok(jwt.getSubject());
    }
  }

  @Test
  @Order(1)
  void validToken_returnsTheCallersSub() {
    String sub =
        TestTokens.realm(KEYCLOAK).users().searchByUsername("wiring-user", true).get(0).getId();
    client(port)
        .get()
        .uri(PROBE)
        .headers(h -> h.setBearerAuth(token("wiring-probe", "wiring-user")))
        .exchange()
        .expectStatus()
        .isOk()
        .expectBody()
        .jsonPath("$.data")
        .isEqualTo(sub);
  }

  @Test
  @Order(2)
  void noToken_returns401Envelope() {
    client(port)
        .get()
        .uri(PROBE)
        .exchange()
        .expectStatus()
        .isUnauthorized()
        .expectHeader()
        .value("WWW-Authenticate", v -> assertThat(v).startsWith("Bearer").doesNotContain("error"))
        .expectBody()
        .jsonPath("$.errors[0].code")
        .isEqualTo("UNAUTHORIZED")
        .jsonPath("$.traceId")
        .exists();
  }

  @Test
  @Order(2)
  void protectedResourceMetadata_isPublicNamesTheRealmAndClaimsNoCertificateBinding() {
    // RFC 9728's page, which Spring publishes for a resource server: open by the standard, and it
    // must not claim certificate-bound tokens (Keycloak issues plain bearer tokens here).
    client(port)
        .get()
        .uri("/.well-known/oauth-protected-resource")
        .exchange()
        .expectStatus()
        .isOk()
        .expectBody()
        .jsonPath("$.tls_client_certificate_bound_access_tokens")
        .isEqualTo(false)
        .jsonPath("$.authorization_servers")
        .isEqualTo(List.of(ISSUER));
  }

  @Test
  @Order(3)
  void tokenForAnotherAudience_returns401() {
    // The user holds the role, but wiring-other lacks the server's scope and has no full scope.
    String otherAudience = token("wiring-other", "wiring-user");
    assertThat(payload(otherAudience)).doesNotContain(TestTokens.AUDIENCE);
    assertThat(status(port, otherAudience)).isEqualTo(401);
  }

  @Test
  @Order(4)
  void badSignature_returns401Envelope() {
    String[] parts = token("wiring-probe", "wiring-user").split("\\.");
    char flipped = parts[2].charAt(10) == 'A' ? 'B' : 'A';
    String badSignature =
        parts[0]
            + "."
            + parts[1]
            + "."
            + parts[2].substring(0, 10)
            + flipped
            + parts[2].substring(11);
    client(port)
        .get()
        .uri(PROBE)
        .headers(h -> h.setBearerAuth(badSignature))
        .exchange()
        .expectStatus()
        .isUnauthorized()
        .expectHeader()
        .value("WWW-Authenticate", v -> assertThat(v).contains("invalid_token"))
        .expectBody()
        .jsonPath("$.errors[0].code")
        .isEqualTo("UNAUTHORIZED");
  }

  @Test
  @Order(5)
  void tokenFromAnotherIssuer_returns401() {
    // The same realm and keys reached through another host name: without KC_HOSTNAME the test
    // container stamps that host into iss, so the signature is valid and only iss is wrong.
    String issuer = TestTokens.issuer(KEYCLOAK);
    String other = issuer.replace("://localhost:", "://127.0.0.1:");
    assertThat(other).as("Keycloak reached as localhost").isNotEqualTo(issuer);
    String otherIssuer = TestTokens.token(other, "wiring-probe", "wiring-user");
    assertThat(payload(otherIssuer)).contains("\"iss\":\"" + other + "\"");
    assertThat(status(port, otherIssuer)).isEqualTo(401);
  }

  @Test
  @Order(6)
  void expiredToken_returns401() throws InterruptedException {
    // A 2 s lifespan on this client and a 1 s clock skew in this context.
    String shortLived = token("wiring-short", "wiring-user");
    assertThat(status(port, shortLived)).isEqualTo(200);
    within30s("401 for the expired token", () -> status(port, shortLived) == 401);
  }

  @Test
  @Order(7)
  void validTokenWithoutTheRole_returns403Envelope() {
    client(port)
        .get()
        .uri(PROBE)
        .headers(h -> h.setBearerAuth(token("wiring-probe", "wiring-no-role")))
        .exchange()
        .expectStatus()
        .isForbidden()
        .expectBody()
        .jsonPath("$.errors[0].code")
        .isEqualTo("FORBIDDEN");
  }

  @Test
  @Order(8)
  void newRealmKey_tokenSignedWithIt_returns200() throws InterruptedException {
    final String before = kid(token("wiring-probe", "wiring-user"));
    RealmResource realm = TestTokens.realm(KEYCLOAK);
    ComponentRepresentation key = new ComponentRepresentation();
    key.setName("rotated");
    key.setProviderId("rsa-generated");
    key.setProviderType("org.keycloak.keys.KeyProvider");
    key.setParentId(realm.toRepresentation().getId());
    MultivaluedHashMap<String, String> config = new MultivaluedHashMap<>();
    config.putSingle("priority", "500");
    key.setConfig(config);
    try (Response response = realm.components().add(key)) {
      assertThat(response.getStatus()).isEqualTo(201);
    }
    String rotated = token("wiring-probe", "wiring-user");
    assertThat(kid(rotated)).isNotEqualTo(before);
    // An unknown kid is refetched at once, or after the rate limit's 30 s window.
    within30s("200 for a token signed with the new key", () -> status(port, rotated) == 200);
  }

  @Test
  @Order(9)
  void burstOfForgedKids_returns401_never503() {
    String[] valid = token("wiring-probe", "wiring-user").split("\\.");
    for (int i = 0; i < 10; i++) {
      String header =
          "{\"alg\":\"RS256\",\"typ\":\"JWT\",\"kid\":\"forged-" + UUID.randomUUID() + "\"}";
      String forged =
          Base64.getUrlEncoder()
                  .withoutPadding()
                  .encodeToString(header.getBytes(StandardCharsets.UTF_8))
              + "."
              + valid[1]
              + "."
              + valid[2];
      assertThat(status(port, forged)).as("forged kid %d", i).isEqualTo(401);
    }
  }

  @Test
  @Order(10)
  void keycloakStopped_keysCached_returns200() {
    if (KEYCLOAK.isRunning()) {
      assertThat(status(port, VALID)).as("keys cached before the outage").isEqualTo(200);
    }
    stopKeycloak();
    assertThat(status(port, VALID)).isEqualTo(200);
  }

  @Test
  @Order(11)
  void freshContext_keycloakStopped_startsAndEveryRequestIs503() {
    stopKeycloak();
    try (ConfigurableApplicationContext fresh =
        new SpringApplicationBuilder(OrdersApplication.class)
            .run(
                "--server.port=0",
                "--OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:1",
                "--OTLP_HTTP_URL=http://localhost:1",
                "--spring.security.oauth2.resourceserver.jwt.issuer-uri=" + ISSUER,
                "--spring.security.oauth2.resourceserver.jwt.jwk-set-uri="
                    + ISSUER
                    + "/protocol/openid-connect/certs")) {
      int freshPort = Integer.parseInt(fresh.getEnvironment().getProperty("local.server.port"));
      // More requests than the rate limit lets through in its 30 s window: with no keys ever
      // loaded, each is an outage (503), never a bad token (401).
      for (int i = 0; i < 4; i++) {
        client(freshPort)
            .get()
            .uri(PROBE)
            .headers(h -> h.setBearerAuth(VALID))
            .exchange()
            .expectStatus()
            .isEqualTo(503)
            .expectHeader()
            .valueEquals("Retry-After", "30")
            .expectBody()
            .jsonPath("$.errors[0].code")
            .isEqualTo("DEPENDENCY_UNAVAILABLE")
            .jsonPath("$.traceId")
            .exists();
      }
      client(freshPort).get().uri("/actuator/health/readiness").exchange().expectStatus().isOk();
    }
  }

  @Test
  @Order(12)
  void keycloakStopped_readinessStaysUp() {
    stopKeycloak();
    client(port)
        .get()
        .uri("/actuator/health/readiness")
        .exchange()
        .expectStatus()
        .isOk()
        .expectBody()
        .jsonPath("$.status")
        .isEqualTo("UP");
  }

  /** Idempotent: the outage tests stop Keycloak whatever order they run in. */
  private static void stopKeycloak() {
    if (KEYCLOAK.isRunning()) {
      KEYCLOAK.stop();
    }
    assertThat(KEYCLOAK.isRunning()).as("Keycloak stopped").isFalse();
  }

  private static void withoutDefaultRoles(String userId) {
    RealmResource realm = TestTokens.realm(KEYCLOAK);
    RoleRepresentation defaults =
        realm.roles().get("default-roles-" + TestTokens.REALM).toRepresentation();
    realm.users().get(userId).roles().realmLevel().remove(List.of(defaults));
  }

  private static void otherRole(String name) {
    RealmResource realm = TestTokens.realm(KEYCLOAK);
    String server = realm.clients().findByClientId(TestTokens.AUDIENCE).get(0).getId();
    RoleRepresentation role = new RoleRepresentation();
    role.setName(name);
    realm.clients().get(server).roles().create(role);
    String scope =
        realm.clientScopes().findAll().stream()
            .filter(s -> s.getName().equals(TestTokens.AUDIENCE))
            .findFirst()
            .orElseThrow()
            .getId();
    realm
        .clientScopes()
        .get(scope)
        .getScopeMappings()
        .clientLevel(server)
        .add(List.of(realm.clients().get(server).roles().get(name).toRepresentation()));
  }

  private static String token(String clientId, String username) {
    return TestTokens.token(KEYCLOAK, clientId, username);
  }

  private static RestTestClient client(int port) {
    return RestTestClient.bindToServer().baseUrl("http://localhost:" + port).build();
  }

  private static int status(int port, String token) {
    HttpRequest request =
        HttpRequest.newBuilder(URI.create("http://localhost:" + port + PROBE))
            .header("Authorization", "Bearer " + token)
            .timeout(WAIT)
            .build();
    try {
      return HTTP.send(request, HttpResponse.BodyHandlers.discarding()).statusCode();
    } catch (java.io.IOException e) {
      throw new IllegalStateException(e);
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
      throw new IllegalStateException(e);
    }
  }

  private static String payload(String token) {
    return new String(Base64.getUrlDecoder().decode(token.split("\\.")[1]), StandardCharsets.UTF_8);
  }

  private static String kid(String token) {
    String header =
        new String(Base64.getUrlDecoder().decode(token.split("\\.")[0]), StandardCharsets.UTF_8);
    Matcher kid = KID.matcher(header);
    assertThat(kid.find()).as("kid in %s", header).isTrue();
    return kid.group(1);
  }

  private static void within30s(String missing, BooleanSupplier condition)
      throws InterruptedException {
    long deadline = System.nanoTime() + WAIT.toNanos();
    while (!condition.getAsBoolean()) {
      if (System.nanoTime() > deadline) {
        fail("Missing after 30 s: " + missing);
      }
      Thread.sleep(250);
    }
  }
}
