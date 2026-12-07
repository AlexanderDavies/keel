package com.example.orders.common.config;

import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.util.Resource;
import com.nimbusds.jose.util.ResourceRetriever;
import java.io.IOException;
import java.net.URL;
import java.text.ParseException;
import java.time.Clock;
import java.time.Instant;

/**
 * Fetches the realm's published keys and remembers when a fetch last succeeded: a response that
 * parses as a key set, not any 200 (a proxy's page holds no keys). The key source keeps those keys
 * through an outage for {@link #OUTAGE_TOLERANCE_MS}; while it does, the server holds usable keys
 * and a refused refetch (the rate limit) means an unknown, likely forged kid. Never fetched, or
 * fetched longer ago than that: the keys are gone and it is an outage.
 */
public final class RealmKeys implements ResourceRetriever {

  /** How long fetched keys are kept when Keycloak can't be reached: 1 h. */
  public static final long OUTAGE_TOLERANCE_MS = 3_600_000;

  private final ResourceRetriever retriever;
  private final Clock clock;
  private volatile Instant lastFetched;

  /** Fetches through {@code retriever}; {@code clock} times the fetches. */
  public RealmKeys(ResourceRetriever retriever, Clock clock) {
    this.retriever = retriever;
    this.clock = clock;
  }

  @Override
  public Resource retrieveResource(URL url) throws IOException {
    Resource keys = retriever.retrieveResource(url);
    try {
      JWKSet.parse(keys.getContent());
      lastFetched = clock.instant();
    } catch (ParseException notKeys) {
      // Not a success: the key source fails to parse it too, and treats it as keys unavailable.
    }
    return keys;
  }

  /** Whether keys were fetched within the outage tolerance, so the key source still holds them. */
  public boolean usable() {
    Instant fetched = lastFetched;
    return fetched != null && !clock.instant().isAfter(fetched.plusMillis(OUTAGE_TOLERANCE_MS));
  }
}
