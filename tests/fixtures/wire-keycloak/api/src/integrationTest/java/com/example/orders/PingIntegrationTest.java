package com.example.orders;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.client.RestTestClient;

/**
 * OTLP points at a closed port, so every test also proves that telemetry fails open. Both variables
 * are set: a test property outranks one exported in the shell. Tokens are real, from the shared
 * Keycloak test container (only {@code /v1/ping} and the health checks are open).
 */
@SpringBootTest(
    webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
    properties = {
      "OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:1",
      "OTLP_HTTP_URL=http://localhost:1"
    })
class PingIntegrationTest {

  private static final String TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736";

  @DynamicPropertySource
  static void keycloak(DynamicPropertyRegistry registry) {
    TestTokens.register(registry, TestTokens.shared());
  }

  @LocalServerPort int port;

  private RestTestClient client() {
    return RestTestClient.bindToServer().baseUrl("http://localhost:" + port).build();
  }

  @Test
  void collectorDown_ping_returnsOkEnvelopeWithOtelTraceId() {
    client()
        .get()
        .uri("/v1/ping")
        .exchange()
        .expectStatus()
        .isOk()
        .expectHeader()
        .value("X-Trace-Id", id -> assertThat(id).matches("[0-9a-f]{32}"))
        .expectBody()
        .jsonPath("$.data.status")
        .isEqualTo("ok")
        .jsonPath("$.traceId")
        .value(id -> assertThat(id.toString()).matches("[0-9a-f]{32}"));
  }

  @Test
  void inboundTraceparent_ping_continuesTheTrace() {
    client()
        .get()
        .uri("/v1/ping")
        .header("traceparent", "00-" + TRACE_ID + "-00f067aa0ba902b7-01")
        .exchange()
        .expectHeader()
        .valueEquals("X-Trace-Id", TRACE_ID)
        .expectBody()
        .jsonPath("$.traceId")
        .isEqualTo(TRACE_ID);
  }

  @Test
  void unknownRoute_returnsNotFoundEnvelope() {
    client()
        .get()
        .uri("/v1/nope")
        .headers(h -> h.setBearerAuth(TestTokens.tokenFor("dev-user")))
        .exchange()
        .expectStatus()
        .isNotFound()
        .expectBody()
        .jsonPath("$.errors[0].code")
        .isEqualTo("NOT_FOUND")
        .jsonPath("$.traceId")
        .exists();
  }

  @Test
  void wrongMethod_returnsMethodNotAllowedEnvelope() {
    client()
        .post()
        .uri("/v1/ping")
        .exchange()
        .expectStatus()
        .isEqualTo(405)
        .expectHeader()
        .value("Allow", allow -> assertThat(allow).contains("GET"))
        .expectBody()
        .jsonPath("$.errors[0].code")
        .isEqualTo("METHOD_NOT_ALLOWED")
        .jsonPath("$.traceId")
        .exists();
  }
}
