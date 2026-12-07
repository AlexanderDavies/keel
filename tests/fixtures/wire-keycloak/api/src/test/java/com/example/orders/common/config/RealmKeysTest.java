package com.example.orders.common.config;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.nimbusds.jose.util.Resource;
import java.io.IOException;
import java.net.URI;
import java.net.URL;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import org.junit.jupiter.api.Test;

class RealmKeysTest {

  private static final Instant T0 = Instant.parse("2026-12-07T10:00:00Z");
  private static final Duration TOLERANCE = Duration.ofMillis(RealmKeys.OUTAGE_TOLERANCE_MS);

  private final MutableClock clock = new MutableClock(T0);
  private boolean keycloakUp = true;
  private String body = "{\"keys\":[]}";
  private final RealmKeys keys =
      new RealmKeys(
          url -> {
            if (!keycloakUp) {
              throw new IOException("Connection refused");
            }
            return new Resource(body, "application/json");
          },
          clock);

  @Test
  void neverFetched_keysAreNotUsable() {
    assertThat(keys.usable()).isFalse();
  }

  @Test
  void failedFetchOnly_keysAreNotUsable() {
    keycloakUp = false;
    assertThatThrownBy(() -> keys.retrieveResource(jwks())).isInstanceOf(IOException.class);
    assertThat(keys.usable()).isFalse();
  }

  @Test
  void okResponseWithoutKeys_doesNotCountAsFetched() throws IOException {
    body = "<html>Sign in to the proxy</html>";
    keys.retrieveResource(jwks());
    assertThat(keys.usable()).isFalse();
  }

  @Test
  void refetchWithoutKeys_doesNotExtendTheWindow() throws IOException {
    keys.retrieveResource(jwks());
    body = "<html>Sign in to the proxy</html>";
    clock.now = T0.plus(Duration.ofMinutes(30));
    keys.retrieveResource(jwks());
    clock.now = T0.plus(TOLERANCE).plusMillis(1);
    assertThat(keys.usable()).isFalse();
  }

  @Test
  void fetched_keysStayUsableForTheOutageToleranceThenNot() throws IOException {
    keys.retrieveResource(jwks());
    assertThat(keys.usable()).isTrue();
    clock.now = T0.plus(TOLERANCE);
    assertThat(keys.usable()).isTrue();
    clock.now = T0.plus(TOLERANCE).plusMillis(1);
    assertThat(keys.usable()).isFalse();
  }

  @Test
  void failedRefetch_doesNotExtendTheWindow() throws IOException {
    keys.retrieveResource(jwks());
    keycloakUp = false;
    clock.now = T0.plus(Duration.ofMinutes(30));
    assertThatThrownBy(() -> keys.retrieveResource(jwks())).isInstanceOf(IOException.class);
    clock.now = T0.plus(TOLERANCE).plusMillis(1);
    assertThat(keys.usable()).isFalse();
  }

  @Test
  void successfulRefetch_extendsTheWindow() throws IOException {
    keys.retrieveResource(jwks());
    clock.now = T0.plus(Duration.ofMinutes(30));
    keys.retrieveResource(jwks());
    clock.now = T0.plus(TOLERANCE).plusMillis(1);
    assertThat(keys.usable()).isTrue();
  }

  private static URL jwks() throws IOException {
    return URI.create("http://localhost:1/realms/orders/protocol/openid-connect/certs").toURL();
  }

  /** A clock the test moves by hand. */
  private static final class MutableClock extends Clock {
    private Instant now;

    MutableClock(Instant now) {
      this.now = now;
    }

    @Override
    public ZoneId getZone() {
      return ZoneOffset.UTC;
    }

    @Override
    public Clock withZone(ZoneId zone) {
      return this;
    }

    @Override
    public Instant instant() {
      return now;
    }
  }
}
