package com.example.orders;

import dasniko.testcontainers.keycloak.KeycloakContainer;
import jakarta.ws.rs.core.Response;
import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.keycloak.admin.client.CreatedResponseUtil;
import org.keycloak.admin.client.Keycloak;
import org.keycloak.admin.client.resource.RealmResource;
import org.keycloak.representations.idm.ClientRepresentation;
import org.keycloak.representations.idm.CredentialRepresentation;
import org.keycloak.representations.idm.RoleRepresentation;
import org.keycloak.representations.idm.UserRepresentation;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.testcontainers.utility.MountableFile;

/**
 * Real tokens for integration tests, from Keycloak containers on the {@code ../iam} image that
 * import the project's realm and users files. Never a mocked decoder or a hand-made token.
 */
final class TestTokens {

  static final String IMAGE = "quay.io/keycloak/keycloak:26.8.2";
  static final String REALM = "orders";
  static final String AUDIENCE = "api-api";
  static final String ROLE = "api-user";

  /** The password of the users file's {@code dev-user} and of every user {@link #user} makes. */
  static final String PASSWORD = "dev-local-only";

  /** A test-only client with the password grant and the {@code api-api} scope. */
  static final String TEST_CLIENT = "test-cli";

  private static final Pattern ACCESS_TOKEN = Pattern.compile("\"access_token\":\"([^\"]+)\"");
  private static final Duration WAIT = Duration.ofSeconds(30);
  private static final HttpClient HTTP = HttpClient.newBuilder().connectTimeout(WAIT).build();
  private static final Map<KeycloakContainer, Keycloak> ADMINS = new ConcurrentHashMap<>();
  private static KeycloakContainer shared;

  private TestTokens() {}

  /** A new Keycloak container importing {@code ../iam/realm}; the caller starts it. */
  static KeycloakContainer keycloak() {
    return new KeycloakContainer(IMAGE)
        .withCopyFileToContainer(
            MountableFile.forHostPath("../iam/realm/orders-realm.json"),
            "/opt/keycloak/data/import/orders-realm.json")
        .withCopyFileToContainer(
            MountableFile.forHostPath("../iam/realm/orders-users-0.json"),
            "/opt/keycloak/data/import/orders-users-0.json");
  }

  /** The Keycloak the ordinary integration tests share: started once, never stopped by a test. */
  static synchronized KeycloakContainer shared() {
    if (shared == null) {
      KeycloakContainer keycloak = keycloak();
      keycloak.start();
      client(keycloak, TEST_CLIENT, true, Map.of());
      shared = keycloak;
    }
    return shared;
  }

  /** Points the app at {@code keycloak}; call it from a {@code @DynamicPropertySource}. */
  static void register(DynamicPropertyRegistry registry, KeycloakContainer keycloak) {
    registry.add("spring.security.oauth2.resourceserver.jwt.issuer-uri", () -> issuer(keycloak));
    registry.add(
        "spring.security.oauth2.resourceserver.jwt.jwk-set-uri",
        () -> issuer(keycloak) + "/protocol/openid-connect/certs");
  }

  /** The realm's issuer, as the tokens' {@code iss}. */
  static String issuer(KeycloakContainer keycloak) {
    return keycloak.getAuthServerUrl() + "/realms/" + REALM;
  }

  /**
   * A token for {@code username} (the users file's {@code dev-user}, or one {@link #user} made).
   */
  static String tokenFor(String username) {
    return token(shared(), TEST_CLIENT, username);
  }

  /** The {@code sub} of {@code username}: the acting user the server sees. */
  static String subOf(String username) {
    return realm(shared()).users().searchByUsername(username, true).get(0).getId();
  }

  /**
   * Creates a client with the password grant, for tests only (the realm file never has one), with
   * {@code fullScopeAllowed: false}: it gets the {@link #AUDIENCE} scope's audience and role only
   * when {@code withAudience}.
   */
  static void client(
      KeycloakContainer keycloak,
      String clientId,
      boolean withAudience,
      Map<String, String> attributes) {
    ClientRepresentation client = new ClientRepresentation();
    client.setClientId(clientId);
    client.setPublicClient(true);
    client.setStandardFlowEnabled(false);
    client.setDirectAccessGrantsEnabled(true);
    client.setFullScopeAllowed(false);
    client.setDefaultClientScopes(
        withAudience ? List.of("basic", "roles", AUDIENCE) : List.of("basic", "roles"));
    client.setAttributes(attributes);
    try (Response response = realm(keycloak).clients().create(client)) {
      CreatedResponseUtil.getCreatedId(response);
    }
  }

  /**
   * Creates a user with {@link #PASSWORD}, holding the realm's default roles (so {@link #ROLE}, as
   * a user who signs up does) and these client roles of {@link #AUDIENCE}.
   */
  static String user(KeycloakContainer keycloak, String username, String... roles) {
    CredentialRepresentation password = new CredentialRepresentation();
    password.setType(CredentialRepresentation.PASSWORD);
    password.setValue(PASSWORD);
    password.setTemporary(false);
    UserRepresentation user = new UserRepresentation();
    user.setUsername(username);
    user.setEnabled(true);
    user.setEmail(username + "@example.test");
    user.setEmailVerified(true);
    user.setFirstName("Test");
    user.setLastName("User");
    user.setCredentials(List.of(password));
    RealmResource realm = realm(keycloak);
    String id;
    try (Response response = realm.users().create(user)) {
      id = CreatedResponseUtil.getCreatedId(response);
    }
    String server = realm.clients().findByClientId(AUDIENCE).get(0).getId();
    for (String name : roles) {
      RoleRepresentation role = realm.clients().get(server).roles().get(name).toRepresentation();
      realm.users().get(id).roles().clientLevel(server).add(List.of(role));
    }
    return id;
  }

  /** A password-grant access token from {@code keycloak}. */
  static String token(KeycloakContainer keycloak, String clientId, String username) {
    return token(issuer(keycloak), clientId, username);
  }

  /**
   * A password-grant access token from the realm at {@code issuer}, which becomes its {@code iss}.
   */
  static String token(String issuer, String clientId, String username) {
    String form =
        "grant_type=password&client_id="
            + encode(clientId)
            + "&username="
            + encode(username)
            + "&password="
            + encode(PASSWORD);
    HttpRequest request =
        HttpRequest.newBuilder(URI.create(issuer + "/protocol/openid-connect/token"))
            .header("Content-Type", "application/x-www-form-urlencoded")
            .POST(HttpRequest.BodyPublishers.ofString(form))
            .timeout(WAIT)
            .build();
    try {
      HttpResponse<String> response = HTTP.send(request, HttpResponse.BodyHandlers.ofString());
      Matcher token = ACCESS_TOKEN.matcher(response.body());
      if (response.statusCode() != 200 || !token.find()) {
        throw new IllegalStateException(
            "No token for " + username + " via " + clientId + ": HTTP " + response.statusCode());
      }
      return token.group(1);
    } catch (IOException e) {
      throw new IllegalStateException("Keycloak unreachable", e);
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
      throw new IllegalStateException("Interrupted", e);
    }
  }

  /** The realm through the admin API (one admin client per container). */
  static RealmResource realm(KeycloakContainer keycloak) {
    return ADMINS.computeIfAbsent(keycloak, KeycloakContainer::getKeycloakAdminClient).realm(REALM);
  }

  private static String encode(String value) {
    return URLEncoder.encode(value, StandardCharsets.UTF_8);
  }
}
