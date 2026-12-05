package {{base_pkg}}.common.web;

import java.util.List;
import org.slf4j.MDC;

/**
 * The single REST response envelope: {@code data} on success, a non-empty {@code errors} array on
 * failure, and the request's {@code traceId} on every body.
 */
public record WrappedResponse<T>(T data, List<ApiError> errors, String traceId) {

  /** Success envelope. */
  public static <T> WrappedResponse<T> ok(T data) {
    return new WrappedResponse<>(data, null, MDC.get(CorrelationFilter.TRACE_ID_KEY));
  }

  /** Failure envelope. */
  public static WrappedResponse<Void> error(ApiError... errors) {
    return new WrappedResponse<>(null, List.of(errors), MDC.get(CorrelationFilter.TRACE_ID_KEY));
  }
}
