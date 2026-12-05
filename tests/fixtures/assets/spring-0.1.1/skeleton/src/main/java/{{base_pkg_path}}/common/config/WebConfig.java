package {{base_pkg}}.common.config;

import {{base_pkg}}.common.web.CorrelationFilter;
import io.micrometer.tracing.Tracer;
import org.springframework.boot.web.servlet.FilterRegistrationBean;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.Ordered;

/** Web infrastructure beans. */
@Configuration
public class WebConfig {

  /**
   * Runs the correlation filter just after Boot's HTTP observation filter (which opens the span),
   * so it can read the active trace id, and before any security filter.
   */
  @Bean
  public FilterRegistrationBean<CorrelationFilter> correlationFilter(Tracer tracer) {
    FilterRegistrationBean<CorrelationFilter> registration =
        new FilterRegistrationBean<>(new CorrelationFilter(tracer));
    registration.setOrder(Ordered.HIGHEST_PRECEDENCE + 2);
    return registration;
  }
}
