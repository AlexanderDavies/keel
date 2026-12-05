package com.example.orders.common.config;

import ch.qos.logback.classic.Logger;
import ch.qos.logback.classic.LoggerContext;
import io.micrometer.observation.ObservationRegistry;
import io.micrometer.observation.aop.ObservedAspect;
import io.opentelemetry.api.OpenTelemetry;
import io.opentelemetry.instrumentation.logback.appender.v1_0.OpenTelemetryAppender;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.InitializingBean;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.server.observation.OpenTelemetryServerRequestObservationConvention;

/**
 * Observability wiring: {@code @Observed} support, OTLP log export and semantic-convention HTTP
 * server telemetry.
 */
@Configuration
public class ObservabilityConfig {

  /** Makes {@code @Observed} produce a timer metric and a span around the annotated method. */
  @Bean
  public ObservedAspect observedAspect(ObservationRegistry registry) {
    return new ObservedAspect(registry);
  }

  /**
   * Names HTTP server telemetry by the OpenTelemetry semantic conventions: the metric becomes
   * {@code http.server.request.duration}, which obs's dashboards and alerts query.
   */
  @Bean
  public OpenTelemetryServerRequestObservationConvention serverRequestObservationConvention() {
    return new OpenTelemetryServerRequestObservationConvention();
  }

  /**
   * Attaches the OpenTelemetry Logback appender to the root logger so logs ship over OTLP with the
   * active trace id, leaving Boot's structured console logging in place.
   */
  @Bean
  public InitializingBean openTelemetryLogbackAppender(OpenTelemetry openTelemetry) {
    return () -> {
      LoggerContext context = (LoggerContext) LoggerFactory.getILoggerFactory();
      OpenTelemetryAppender appender = new OpenTelemetryAppender();
      appender.setOpenTelemetry(openTelemetry);
      appender.setContext(context);
      appender.start();
      context.getLogger(Logger.ROOT_LOGGER_NAME).addAppender(appender);
    };
  }
}
