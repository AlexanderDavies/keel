package {{base_pkg}}.common.config;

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

/** Observability wiring: {@code @Observed} support and OTLP log export. */
@Configuration
public class ObservabilityConfig {

  /** Makes {@code @Observed} produce a timer metric and a span around the annotated method. */
  @Bean
  public ObservedAspect observedAspect(ObservationRegistry registry) {
    return new ObservedAspect(registry);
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
