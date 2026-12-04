package {{base_pkg}}.common.web;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.core.MethodParameter;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpInputMessage;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.mock.http.MockHttpInputMessage;
import org.springframework.validation.BeanPropertyBindingResult;
import org.springframework.web.HttpMediaTypeNotAcceptableException;
import org.springframework.web.HttpMediaTypeNotSupportedException;
import org.springframework.web.HttpRequestMethodNotSupportedException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.MissingServletRequestParameterException;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.springframework.web.server.ResponseStatusException;

class GlobalExceptionHandlerTest {

  @Test
  void unexpectedException_returnsGenericInternalError() {
    var response =
        new GlobalExceptionHandler().unexpected(new IllegalStateException("secret detail"));
    assertThat(response.getStatusCode()).isEqualTo(HttpStatus.INTERNAL_SERVER_ERROR);
    assertThat(response.getBody().errors())
        .extracting(ApiError::code)
        .containsExactly("INTERNAL_ERROR");
    assertThat(response.getBody().errors().get(0).message()).doesNotContain("secret detail");
  }

  @Test
  void wrongMethod_returnsMethodNotAllowedWithAllowHeader() {
    var response =
        new GlobalExceptionHandler()
            .clientError(new HttpRequestMethodNotSupportedException("POST", List.of("GET")));
    assertThat(response.getStatusCode()).isEqualTo(HttpStatus.METHOD_NOT_ALLOWED);
    assertThat(response.getHeaders().getFirst(HttpHeaders.ALLOW)).contains("GET");
    assertThat(response.getBody().errors())
        .extracting(ApiError::code)
        .containsExactly("METHOD_NOT_ALLOWED");
  }

  @Test
  void unsupportedContentType_returnsUnsupportedMediaType() {
    var response =
        new GlobalExceptionHandler()
            .clientError(
                new HttpMediaTypeNotSupportedException(
                    MediaType.TEXT_PLAIN, List.of(MediaType.APPLICATION_JSON)));
    assertThat(response.getStatusCode()).isEqualTo(HttpStatus.UNSUPPORTED_MEDIA_TYPE);
    assertThat(response.getBody().errors())
        .extracting(ApiError::code)
        .containsExactly("UNSUPPORTED_MEDIA_TYPE");
  }

  @Test
  void malformedBody_returnsBadRequestWithoutParserDetail() {
    HttpInputMessage body = new MockHttpInputMessage(new byte[0]);
    var response =
        new GlobalExceptionHandler()
            .malformedBody(new HttpMessageNotReadableException("secret parser detail", body));
    assertThat(response.getStatusCode()).isEqualTo(HttpStatus.BAD_REQUEST);
    assertThat(response.getBody().errors())
        .extracting(ApiError::code)
        .containsExactly("MALFORMED_REQUEST");
    assertThat(response.getBody().errors().get(0).message()).doesNotContain("secret");
  }

  record Order(String product, int quantity) {}

  @SuppressWarnings("unused")
  void create(Order order) {}

  private static MethodParameter firstParameter() throws NoSuchMethodException {
    return new MethodParameter(
        GlobalExceptionHandlerTest.class.getDeclaredMethod("create", Order.class), 0);
  }

  @Test
  void invalidBody_returnsOneValidationErrorPerField() throws Exception {
    var result = new BeanPropertyBindingResult(new Order("", 0), "order");
    result.rejectValue("product", "NotBlank", "must not be blank");
    result.rejectValue("quantity", "Min", "must be at least 1");
    var response =
        new GlobalExceptionHandler()
            .invalidBody(new MethodArgumentNotValidException(firstParameter(), result));
    assertThat(response.getStatusCode()).isEqualTo(HttpStatus.BAD_REQUEST);
    assertThat(response.getBody().errors())
        .containsExactly(
            new ApiError("VALIDATION_ERROR", "must not be blank", "product"),
            new ApiError("VALIDATION_ERROR", "must be at least 1", "quantity"));
  }

  @Test
  void missingParameter_returnsValidationErrorNamingIt() {
    var response =
        new GlobalExceptionHandler()
            .unexpected(new MissingServletRequestParameterException("page", "int"));
    assertThat(response.getStatusCode()).isEqualTo(HttpStatus.BAD_REQUEST);
    assertThat(response.getBody().errors())
        .extracting(ApiError::code, ApiError::field)
        .containsExactly(org.assertj.core.groups.Tuple.tuple("VALIDATION_ERROR", "page"));
  }

  @Test
  void wrongParameterType_returnsValidationErrorNamingIt() throws Exception {
    var response =
        new GlobalExceptionHandler()
            .typeMismatch(
                new MethodArgumentTypeMismatchException(
                    "abc", Integer.class, "page", firstParameter(), null));
    assertThat(response.getStatusCode()).isEqualTo(HttpStatus.BAD_REQUEST);
    assertThat(response.getBody().errors())
        .extracting(ApiError::code, ApiError::field)
        .containsExactly(org.assertj.core.groups.Tuple.tuple("VALIDATION_ERROR", "page"));
  }

  @Test
  void otherSpringClientErrors_keepTheirStatus() {
    var handler = new GlobalExceptionHandler();
    assertThat(
            handler.unexpected(new ResponseStatusException(HttpStatus.NOT_FOUND)).getStatusCode())
        .isEqualTo(HttpStatus.NOT_FOUND);
    var notAcceptable = handler.unexpected(new HttpMediaTypeNotAcceptableException("text/csv"));
    assertThat(notAcceptable.getStatusCode()).isEqualTo(HttpStatus.NOT_ACCEPTABLE);
    assertThat(notAcceptable.getBody().errors())
        .extracting(ApiError::code)
        .containsExactly("NOT_ACCEPTABLE");
  }
}
