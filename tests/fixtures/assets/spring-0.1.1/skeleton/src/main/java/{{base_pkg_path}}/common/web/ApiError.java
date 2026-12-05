package {{base_pkg}}.common.web;

import com.fasterxml.jackson.annotation.JsonInclude;

/**
 * One problem in a failed response: a stable SCREAMING_SNAKE {@code code}, a safe {@code message}
 * (never a stack trace, SQL, payload or PII) and an optional {@code field}, omitted when null.
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record ApiError(String code, String message, String field) {}
