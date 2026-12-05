package {{base_pkg}}.common.web;

import static org.assertj.core.api.Assertions.assertThat;

import io.micrometer.tracing.Tracer;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockFilterChain;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

class CorrelationFilterTest {

  private MockHttpServletResponse filter(MockHttpServletRequest request) throws Exception {
    MockHttpServletResponse response = new MockHttpServletResponse();
    new CorrelationFilter(Tracer.NOOP).doFilter(request, response, new MockFilterChain());
    return response;
  }

  @Test
  void noActiveSpan_safeInboundId_isEchoed() throws Exception {
    MockHttpServletRequest request = new MockHttpServletRequest();
    request.addHeader("X-Trace-Id", "abc-123");
    assertThat(filter(request).getHeader("X-Trace-Id")).isEqualTo("abc-123");
  }

  @Test
  void noActiveSpan_unsafeInboundId_isReplaced() throws Exception {
    MockHttpServletRequest request = new MockHttpServletRequest();
    request.addHeader("X-Trace-Id", "<script>");
    assertThat(filter(request).getHeader("X-Trace-Id")).isNotEqualTo("<script>").hasSize(36);
  }
}
