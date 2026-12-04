package {{base_pkg}}.adapter.input.rest;

import {{base_pkg}}.common.web.WrappedResponse;
import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/** Walking-skeleton endpoint proving the envelope and correlation wiring. */
@RestController
public class PingController {

  /** Returns {@code {"status":"ok"}} in the standard envelope. */
  @GetMapping("/v1/ping")
  public WrappedResponse<Map<String, String>> ping() {
    return WrappedResponse.ok(Map.of("status", "ok"));
  }
}
