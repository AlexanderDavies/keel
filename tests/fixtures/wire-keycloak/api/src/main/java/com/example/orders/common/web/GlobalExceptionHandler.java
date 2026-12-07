package com.example.orders.common.web;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.web.ErrorResponse;
import org.springframework.web.HttpMediaTypeNotSupportedException;
import org.springframework.web.HttpRequestMethodNotSupportedException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.MissingServletRequestParameterException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.springframework.web.servlet.resource.NoResourceFoundException;

/** Maps exceptions to the {@link WrappedResponse} envelope with stable codes and safe messages. */
@RestControllerAdvice
@Order(Ordered.HIGHEST_PRECEDENCE)
public class GlobalExceptionHandler {

  private static final Logger log = LoggerFactory.getLogger(GlobalExceptionHandler.class);

  /** Unknown route. */
  @ExceptionHandler(NoResourceFoundException.class)
  public ResponseEntity<WrappedResponse<Void>> notFound(NoResourceFoundException ex) {
    return error(HttpStatus.NOT_FOUND, HttpHeaders.EMPTY, "NOT_FOUND", "Resource not found");
  }

  /**
   * A signed-in caller without the role a method requires ({@code @PreAuthorize}): 403, before the
   * catch-all below turns it into a 500.
   */
  @ExceptionHandler(AccessDeniedException.class)
  public ResponseEntity<WrappedResponse<Void>> forbidden(AccessDeniedException ex) {
    return error(HttpStatus.FORBIDDEN, HttpHeaders.EMPTY, "FORBIDDEN", "Not allowed");
  }

  /**
   * A client mistake Spring MVC already classified (wrong method, unsupported content type, …):
   * keep its status and headers (e.g. {@code Allow}) and name the status as the code.
   */
  @ExceptionHandler({
    HttpRequestMethodNotSupportedException.class,
    HttpMediaTypeNotSupportedException.class
  })
  public ResponseEntity<WrappedResponse<Void>> clientError(Exception ex) {
    ErrorResponse spring = (ErrorResponse) ex;
    HttpStatusCode status = spring.getStatusCode();
    HttpStatus known = HttpStatus.resolve(status.value());
    String code = known == null ? "CLIENT_ERROR" : known.name();
    String message = known == null ? "Request rejected" : known.getReasonPhrase();
    return error(status, spring.getHeaders(), code, message);
  }

  /** A body that can't be read as JSON: never echo the parser's detail. */
  @ExceptionHandler(HttpMessageNotReadableException.class)
  public ResponseEntity<WrappedResponse<Void>> malformedBody(HttpMessageNotReadableException ex) {
    return error(
        HttpStatus.BAD_REQUEST,
        HttpHeaders.EMPTY,
        "MALFORMED_REQUEST",
        "Request body is missing or malformed");
  }

  /** A {@code @Valid} body that fails validation: one error per field. */
  @ExceptionHandler(MethodArgumentNotValidException.class)
  public ResponseEntity<WrappedResponse<Void>> invalidBody(MethodArgumentNotValidException ex) {
    ApiError[] errors =
        ex.getBindingResult().getFieldErrors().stream()
            .map(e -> new ApiError("VALIDATION_ERROR", e.getDefaultMessage(), e.getField()))
            .toArray(ApiError[]::new);
    if (errors.length == 0) {
      errors = new ApiError[] {new ApiError("VALIDATION_ERROR", "Request is invalid", null)};
    }
    return ResponseEntity.badRequest().body(WrappedResponse.error(errors));
  }

  /** A path or query parameter of the wrong type: name it, never echo the value. */
  @ExceptionHandler(MethodArgumentTypeMismatchException.class)
  public ResponseEntity<WrappedResponse<Void>> typeMismatch(
      MethodArgumentTypeMismatchException ex) {
    return ResponseEntity.badRequest()
        .body(
            WrappedResponse.error(
                new ApiError("VALIDATION_ERROR", "Has the wrong type", ex.getName())));
  }

  /**
   * Anything else. Spring's own client errors (missing parameter, 406, {@code
   * ResponseStatusException}, …) keep their status; everything unexpected is a 500 with a generic
   * message, never the cause.
   */
  @ExceptionHandler(Exception.class)
  public ResponseEntity<WrappedResponse<Void>> unexpected(Exception ex) {
    if (ex instanceof MissingServletRequestParameterException missing) {
      return ResponseEntity.badRequest()
          .body(
              WrappedResponse.error(
                  new ApiError("VALIDATION_ERROR", "Is required", missing.getParameterName())));
    }
    if (ex instanceof ErrorResponse spring && spring.getStatusCode().is4xxClientError()) {
      return clientError(ex);
    }
    log.error("Unhandled exception", ex);
    return error(
        HttpStatus.INTERNAL_SERVER_ERROR,
        HttpHeaders.EMPTY,
        "INTERNAL_ERROR",
        "Something went wrong");
  }

  private static ResponseEntity<WrappedResponse<Void>> error(
      HttpStatusCode status, HttpHeaders headers, String code, String message) {
    return ResponseEntity.status(status)
        .headers(headers)
        .body(WrappedResponse.error(new ApiError(code, message, null)));
  }
}
