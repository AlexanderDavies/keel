package {{base_pkg}}.common.web;

import io.micrometer.tracing.Span;
import io.micrometer.tracing.Tracer;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.util.UUID;
import java.util.regex.Pattern;
import org.slf4j.MDC;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * Makes the correlation id the OpenTelemetry trace id: the active span's trace id goes into the
 * {@code X-Trace-Id} response header (Micrometer's MDC bridge already exposes it as {@code traceId}
 * to logs and the envelope), so a client-reported id opens the exact trace. Only when no span is
 * active, or tracing is off and the span is a no-op, does it fall back to a safe inbound {@code
 * X-Trace-Id} or a generated UUID.
 */
public class CorrelationFilter extends OncePerRequestFilter {

  /** Header carrying the correlation id on requests and responses. */
  public static final String TRACE_ID_HEADER = "X-Trace-Id";

  /** MDC key for the correlation id (matches Micrometer's tracing MDC bridge). */
  public static final String TRACE_ID_KEY = "traceId";

  private static final Pattern SAFE_TRACE_ID = Pattern.compile("[A-Za-z0-9_-]{1,64}");

  private final Tracer tracer;

  /** Creates the filter; {@code tracer} supplies the active span. */
  public CorrelationFilter(Tracer tracer) {
    this.tracer = tracer;
  }

  @Override
  protected void doFilterInternal(
      HttpServletRequest request, HttpServletResponse response, FilterChain chain)
      throws ServletException, IOException {
    Span span = tracer.currentSpan();
    if (span != null && !span.context().traceId().isEmpty()) {
      response.setHeader(TRACE_ID_HEADER, span.context().traceId());
      chain.doFilter(request, response);
      return;
    }
    String inbound = request.getHeader(TRACE_ID_HEADER);
    String traceId =
        inbound != null && SAFE_TRACE_ID.matcher(inbound).matches()
            ? inbound
            : UUID.randomUUID().toString();
    try {
      MDC.put(TRACE_ID_KEY, traceId);
      response.setHeader(TRACE_ID_HEADER, traceId);
      chain.doFilter(request, response);
    } finally {
      MDC.remove(TRACE_ID_KEY);
    }
  }
}
