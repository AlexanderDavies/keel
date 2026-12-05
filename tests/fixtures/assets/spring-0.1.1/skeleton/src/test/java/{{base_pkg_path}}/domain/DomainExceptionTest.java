package {{base_pkg}}.domain;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;

class DomainExceptionTest {

  @Test
  void carriesTheViolatedRuleAsItsMessage() {
    assertThat(new DomainException("order is empty")).hasMessage("order is empty");
  }
}
