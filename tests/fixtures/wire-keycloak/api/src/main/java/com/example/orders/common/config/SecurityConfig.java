package com.example.orders.common.config;

import com.example.orders.common.web.ApiError;
import com.example.orders.common.web.WrappedResponse;
import com.nimbusds.jose.jwk.source.JWKSource;
import com.nimbusds.jose.jwk.source.JWKSourceBuilder;
import com.nimbusds.jose.jwk.source.RateLimitReachedException;
import com.nimbusds.jose.proc.SecurityContext;
import com.nimbusds.jose.util.DefaultResourceRetriever;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.net.MalformedURLException;
import java.net.URI;
import java.time.Clock;
import java.time.Duration;
import java.util.Collection;
import java.util.List;
import java.util.Map;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.boot.security.oauth2.server.resource.autoconfigure.OAuth2ResourceServerProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.authentication.AuthenticationServiceException;
import org.springframework.security.config.ObjectPostProcessor;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.oauth2.core.DelegatingOAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2TokenValidator;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtClaimNames;
import org.springframework.security.oauth2.jwt.JwtClaimValidator;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtTimestampValidator;
import org.springframework.security.oauth2.jwt.JwtValidators;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import org.springframework.security.oauth2.server.resource.InvalidBearerTokenException;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationConverter;
import org.springframework.security.oauth2.server.resource.web.BearerTokenAuthenticationEntryPoint;
import org.springframework.security.oauth2.server.resource.web.access.BearerTokenAccessDeniedHandler;
import org.springframework.security.oauth2.server.resource.web.authentication.BearerTokenAuthenticationFilter;
import org.springframework.security.web.AuthenticationEntryPoint;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.access.AccessDeniedHandler;
import org.springframework.security.web.authentication.AuthenticationFailureHandler;
import tools.jackson.databind.json.JsonMapper;

/**
 * Sign-in through {@code ../iam} (Keycloak): every request but the ping and the health checks needs
 * a token whose signature, {@code iss}, {@code aud} and {@code exp} are checked locally. The keys
 * are cached and kept through a Keycloak outage; keys that can't be had are a 503, never a 401.
 */
@Configuration
@EnableMethodSecurity
@EnableConfigurationProperties(SecurityConfig.SecuritySettings.class)
public class SecurityConfig {

  private final JsonMapper json;

  /** Creates the configuration; {@code json} writes the error envelope. */
  public SecurityConfig(JsonMapper json) {
    this.json = json;
  }

  /** {@code app.security}: the clock skew allowed on {@code exp} and {@code nbf}. */
  @ConfigurationProperties("app.security")
  public record SecuritySettings(Duration clockSkew) {}

  /** Secure by default: only the ping and the health checks are open. */
  @Bean
  public SecurityFilterChain securityFilterChain(
      HttpSecurity http, OAuth2ResourceServerProperties properties, RealmKeys keys)
      throws Exception {
    BearerTokenAuthenticationEntryPoint bearer = new BearerTokenAuthenticationEntryPoint();
    AuthenticationEntryPoint unauthorized =
        (request, response, ex) -> {
          bearer.commence(request, response, ex);
          write(response, "UNAUTHORIZED", "A valid token is required");
        };
    BearerTokenAccessDeniedHandler denied = new BearerTokenAccessDeniedHandler();
    AccessDeniedHandler forbidden =
        (request, response, ex) -> {
          denied.handle(request, response, ex);
          write(response, "FORBIDDEN", "Not allowed");
        };
    // A token was sent and failed. Keys that couldn't be fetched are Keycloak's problem: 503, so
    // the caller keeps its token. While usable keys are held, a rate-limited refetch (an unknown
    // kid, most likely forged) is a 401, or anyone could make the server look down; with none
    // (never fetched, or past the outage tolerance) it is still the outage. Never say which check
    // failed.
    AuthenticationFailureHandler failure =
        (request, response, ex) -> {
          if (ex instanceof AuthenticationServiceException && !(rateLimited(ex) && keys.usable())) {
            response.setStatus(HttpStatus.SERVICE_UNAVAILABLE.value());
            response.setHeader(HttpHeaders.RETRY_AFTER, "30");
            write(response, "DEPENDENCY_UNAVAILABLE", "Sign-in is unavailable; retry shortly");
            return;
          }
          unauthorized.commence(
              request, response, new InvalidBearerTokenException("Invalid token"));
        };
    http.authorizeHttpRequests(
            authorize ->
                authorize
                    .requestMatchers("/v1/ping", "/actuator/health", "/actuator/health/**")
                    .permitAll()
                    .anyRequest()
                    .authenticated())
        // Bearer tokens only: no session, no cookie, so nothing for CSRF to protect.
        .csrf(csrf -> csrf.disable())
        .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
        .exceptionHandling(
            e -> e.authenticationEntryPoint(unauthorized).accessDeniedHandler(forbidden))
        .oauth2ResourceServer(
            oauth2 ->
                oauth2
                    .jwt(jwt -> jwt.jwtAuthenticationConverter(roles(audience(properties))))
                    // RFC 9728's /.well-known/oauth-protected-resource, which Spring serves open:
                    // name the realm, and claim plain bearer tokens (its default says
                    // certificate-bound, which Keycloak does not issue here).
                    .protectedResourceMetadata(
                        metadata ->
                            metadata.protectedResourceMetadataCustomizer(
                                m ->
                                    m.authorizationServer(properties.getJwt().getIssuerUri())
                                        .tlsClientCertificateBoundAccessTokens(false)))
                    .authenticationEntryPoint(unauthorized)
                    .accessDeniedHandler(forbidden)
                    .withObjectPostProcessor(
                        new ObjectPostProcessor<BearerTokenAuthenticationFilter>() {
                          @Override
                          public <O extends BearerTokenAuthenticationFilter> O postProcess(
                              O filter) {
                            filter.setAuthenticationFailureHandler(failure);
                            return filter;
                          }
                        }));
    return http.build();
  }

  /** Fetches the realm's keys with 1 s connect and 2 s read timeouts, timing each success. */
  @Bean
  public RealmKeys realmKeys() {
    return new RealmKeys(new DefaultResourceRetriever(1000, 2000, 512 * 1024), Clock.systemUTC());
  }

  /**
   * The decoder, on its own key source: keys cached 5 min (refreshed ahead, the builder's default),
   * an unknown kid refetched at most every 30 s, cached keys kept through a 1 h outage. Nothing is
   * fetched at startup. Boot's own {@code issuer-uri} and {@code audiences} handling doesn't apply
   * to it, so both are checked here.
   */
  @Bean
  public JwtDecoder jwtDecoder(
      OAuth2ResourceServerProperties properties, SecuritySettings settings, RealmKeys keys)
      throws MalformedURLException {
    OAuth2ResourceServerProperties.Jwt jwt = properties.getJwt();
    JWKSource<SecurityContext> source =
        JWKSourceBuilder.create(URI.create(jwt.getJwkSetUri()).toURL(), keys)
            .cache(300_000, 5_000)
            .rateLimited(30_000)
            .outageTolerant(RealmKeys.OUTAGE_TOLERANCE_MS)
            .build();
    NimbusJwtDecoder decoder = NimbusJwtDecoder.withJwkSource(source).build();
    String audience = audience(properties);
    // The default allows 60 s of clock skew; the timestamp validator narrows it to the setting.
    OAuth2TokenValidator<Jwt> validator =
        new DelegatingOAuth2TokenValidator<>(
            JwtValidators.createDefaultWithIssuer(jwt.getIssuerUri()),
            new JwtTimestampValidator(settings.clockSkew()),
            new JwtClaimValidator<List<String>>(
                JwtClaimNames.AUD, aud -> aud != null && aud.contains(audience)));
    decoder.setJwtValidator(validator);
    return decoder;
  }

  /**
   * The acting user is {@code sub}; {@code resource_access.<server>-api.roles} become {@code
   * ROLE_<role>} (the server's client id is its audience). No other client's roles count.
   */
  private static JwtAuthenticationConverter roles(String clientId) {
    JwtAuthenticationConverter converter = new JwtAuthenticationConverter();
    converter.setPrincipalClaimName(JwtClaimNames.SUB);
    converter.setJwtGrantedAuthoritiesConverter(jwt -> authorities(jwt, clientId));
    return converter;
  }

  private static Collection<GrantedAuthority> authorities(Jwt jwt, String clientId) {
    Map<String, Object> access = jwt.getClaimAsMap("resource_access");
    Object client = access == null ? null : access.get(clientId);
    Object roles = client instanceof Map<?, ?> map ? map.get("roles") : null;
    if (!(roles instanceof Collection<?> names)) {
      return List.of();
    }
    return names.stream()
        .map(name -> (GrantedAuthority) new SimpleGrantedAuthority("ROLE_" + name))
        .toList();
  }

  private static String audience(OAuth2ResourceServerProperties properties) {
    List<String> audiences = properties.getJwt().getAudiences();
    if (audiences == null || audiences.size() != 1) {
      throw new IllegalStateException(
          "spring.security.oauth2.resourceserver.jwt.audiences must name this server's audience");
    }
    return audiences.get(0);
  }

  private static boolean rateLimited(Throwable ex) {
    for (Throwable cause = ex; cause != null; cause = cause.getCause()) {
      if (cause instanceof RateLimitReachedException) {
        return true;
      }
    }
    return false;
  }

  private void write(HttpServletResponse response, String code, String message) throws IOException {
    response.setContentType(MediaType.APPLICATION_JSON_VALUE);
    json.writeValue(
        response.getOutputStream(), WrappedResponse.error(new ApiError(code, message, null)));
  }
}
