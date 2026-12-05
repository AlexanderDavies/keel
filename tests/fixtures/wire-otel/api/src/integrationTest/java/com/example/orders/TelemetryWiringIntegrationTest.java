package com.example.orders;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.fail;

import com.jayway.jsonpath.JsonPath;
import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BooleanSupplier;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.grafana.LgtmStackContainer;

/**
 * Proves the wiring to obs: one request's trace reaches Tempo under this service's {@code
 * service.name}, and its {@code http.server.request.duration} histogram reaches Prometheus with the
 * {@code le="0.5"} bucket the obs latency alerts query. Export is batched, so the signals are
 * polled for at most 30 s.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class TelemetryWiringIntegrationTest {

  private static final String SERVICE = "api";
  private static final Duration TIMEOUT = Duration.ofSeconds(30);
  private static final Duration POLL = Duration.ofMillis(500);
  private static final Duration REQUEST_TIMEOUT = Duration.ofSeconds(5);
  private static final String COUNT =
      "http_server_request_duration_seconds_count{service_name=\"" + SERVICE + "\"}";
  private static final String BUCKET =
      "http_server_request_duration_seconds_bucket{service_name=\"" + SERVICE + "\", le=\"0.5\"}";

  static final LgtmStackContainer LGTM = new LgtmStackContainer("grafana/otel-lgtm:0.42.0");

  static {
    LGTM.start();
  }

  /**
   * application.yml reads {@code OTEL_EXPORTER_OTLP_ENDPOINT} through a placeholder, so a test
   * property of that name points every signal at the container (and outranks the OS environment). A
   * 1 s metric step keeps the wait well under the bound.
   */
  @DynamicPropertySource
  static void otlp(DynamicPropertyRegistry registry) {
    registry.add("OTEL_EXPORTER_OTLP_ENDPOINT", LGTM::getOtlpHttpUrl);
    registry.add("management.otlp.metrics.export.step", () -> "1s");
  }

  private final HttpClient http = HttpClient.newHttpClient();

  /** When the bounded wait ends ({@link System#nanoTime()}); no request outlives it. */
  private long deadline;

  /** The Tempo trace, kept once found. */
  private String trace;

  @LocalServerPort int port;

  @Test
  void ping_reachesTempoAndPrometheusAsThisService() {
    HttpResponse<String> ping =
        send("http://localhost:" + port + "/v1/ping", Duration.ofSeconds(5));
    assertThat(ping).as("GET /v1/ping answered").isNotNull();
    assertThat(ping.statusCode()).isEqualTo(200);
    String traceId = ping.headers().firstValue("X-Trace-Id").orElseThrow();

    Map<String, BooleanSupplier> wanted = new LinkedHashMap<>();
    wanted.put(
        "Tempo trace " + traceId + " with service.name=" + SERVICE, () -> tempoHasTrace(traceId));
    wanted.put("Prometheus sample for " + COUNT, () -> prometheusHasSample(COUNT));
    wanted.put("Prometheus sample for " + BUCKET, () -> prometheusHasSample(BUCKET));
    awaitAll(wanted);

    assertThat(JsonPath.<List<String>>read(trace, resource("deployment.environment.name")))
        .containsOnly("local");
    assertThat(JsonPath.<List<String>>read(trace, resource("service.version")))
        .isNotEmpty()
        .allMatch(version -> !version.isBlank() && !version.contains("@"));
  }

  private static String resource(String key) {
    return "$..resource.attributes[?(@.key == '" + key + "')].value.stringValue";
  }

  /**
   * Polls until every check passes; on timeout, fails naming each one still missing. Each request's
   * timeout is cut to the time left, so the whole wait stays within the bound.
   */
  private void awaitAll(Map<String, BooleanSupplier> wanted) {
    deadline = System.nanoTime() + TIMEOUT.toNanos();
    Map<String, BooleanSupplier> missing = new LinkedHashMap<>(wanted);
    while (true) {
      missing.values().removeIf(BooleanSupplier::getAsBoolean);
      if (missing.isEmpty()) {
        return;
      }
      Duration left = Duration.ofNanos(deadline - System.nanoTime());
      if (left.isNegative() || left.isZero()) {
        fail("Missing after " + TIMEOUT.toSeconds() + " s: " + String.join("; ", missing.keySet()));
      }
      sleep(left.compareTo(POLL) < 0 ? left : POLL);
    }
  }

  private boolean tempoHasTrace(String traceId) {
    HttpResponse<String> found = sendWithinDeadline(LGTM.getTempoUrl() + "/api/traces/" + traceId);
    if (found == null || found.statusCode() != 200) {
      return false;
    }
    List<String> services = JsonPath.read(found.body(), resource("service.name"));
    if (!services.contains(SERVICE)) {
      return false;
    }
    trace = found.body();
    return true;
  }

  private boolean prometheusHasSample(String query) {
    HttpResponse<String> result =
        sendWithinDeadline(
            LGTM.getPrometheusHttpUrl()
                + "/api/v1/query?query="
                + URLEncoder.encode(query, StandardCharsets.UTF_8));
    if (result == null || result.statusCode() != 200) {
      return false;
    }
    List<Object> samples = JsonPath.read(result.body(), "$.data.result");
    return !samples.isEmpty();
  }

  /** GETs {@code url} with at most 5 s, and never past the deadline; null when out of time. */
  private HttpResponse<String> sendWithinDeadline(String url) {
    Duration left = Duration.ofNanos(deadline - System.nanoTime());
    if (left.isNegative() || left.isZero()) {
      return null;
    }
    return send(url, left.compareTo(REQUEST_TIMEOUT) < 0 ? left : REQUEST_TIMEOUT);
  }

  /** GETs {@code url}; returns null while the backend is not answering yet. */
  private HttpResponse<String> send(String url, Duration timeout) {
    try {
      return http.send(
          HttpRequest.newBuilder(URI.create(url)).timeout(timeout).build(),
          HttpResponse.BodyHandlers.ofString());
    } catch (IOException e) {
      return null;
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
      throw new IllegalStateException(e);
    }
  }

  private static void sleep(Duration duration) {
    try {
      Thread.sleep(duration);
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
      throw new IllegalStateException(e);
    }
  }
}
